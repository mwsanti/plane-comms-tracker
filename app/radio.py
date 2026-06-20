"""HackRF airband AM receiver.

Pipeline:  hackrf_transfer.exe  -> stdout (8-bit signed interleaved IQ)
           -> reader thread: NCO mix to baseband, channel LPF, decimate,
              AM envelope detect, DC-block, squelch, resample -> 48 kHz mono
           -> queue -> sounddevice OutputStream callback -> PC speakers

Only ONE process can own the HackRF, so close SDR++/SDRTrunk before listening.
Tuning uses an LO offset (hardware tuned LO_OFFSET below the channel) to keep the
HackRF zero-IF DC spike out of the audio passband. The wanted channel sits at
+LO_OFFSET in baseband and is shifted down to 0 Hz by multiplying with
exp(-j 2pi LO_OFFSET n / Fs)  (negative -> brings +offset down to DC).

Live-adjustable: volume + squelch are read fresh each block, so dragging the
sliders changes audio immediately without restarting the radio.
"""
import math
import queue
import subprocess
import threading

import numpy as np
from scipy.signal import firwin, lfilter, lfilter_zi, resample_poly

from . import config

# --- fixed DSP constants ---
FS = 2_000_000          # HackRF minimum sample rate (safest on a busy USB bus)
LO_OFFSET = 250_000     # tune LO this far BELOW the channel to dodge the DC spike
DECIM = 40              # 2 MHz -> 50 kHz
INT_FS = FS // DECIM    # 50_000
AUDIO_FS = 48_000
BLOCK_BYTES = 262_144   # even; 2 bytes/IQ sample
LNA_GAIN = 40           # -l 0..40 step 8 (max LNA)
VGA_GAIN = 40           # -g 0..62 step 2
RF_AMP = 0              # -a; MUST be OFF — amp ON overloads (FM broadcast) and
                        #     clips the 8-bit ADC (measured |IQ|~1.09). Off gives
                        #     +30 dB SNR on strong airband; on gave ~0 dB.

_LPF_TAPS = firwin(127, 7_000, fs=FS)          # AM voice channel ~+/-5 kHz
# DC blocker for the post-envelope audio (removes the AM carrier term)
_DCB_B = np.array([1.0, -1.0])
_DCB_A = np.array([1.0, -0.9995])


def _squelch_thresholds(squelch_0_100: float):
    """Map a 0..100 squelch knob to (open, close) envelope thresholds.

    0 => fully open (pass everything). Calibrated to measured levels with the
    amp on (LNA40/VGA48): empty-channel noise envelope ~0.005-0.008, a strong
    continuous carrier (Dulles ATIS) ~0.026. So the usable open threshold band
    is ~0.008..0.04 — the old 0.004..0.064 map kept squelch shut on real signals.
    """
    s = max(0.0, min(100.0, float(squelch_0_100)))
    if s <= 0.0:
        return 0.0, 0.0
    # amp OFF levels: noise envelope ~0.004-0.008, a usable signal ~0.015-0.03.
    open_th = 0.004 + (s / 100.0) * 0.020   # ~0.004 .. 0.024
    return open_th, open_th * 0.6


class AirbandRadio:
    def __init__(self):
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._reader: threading.Thread | None = None
        self._stderr_thread: threading.Thread | None = None
        self._stream = None                      # sounddevice OutputStream
        self._stop = threading.Event()
        self._audio_q: queue.Queue = queue.Queue(maxsize=64)
        self._cb_leftover: np.ndarray | None = None

        # live state (plain attributes = atomic reads in CPython)
        self.listening = False
        self.freq_mhz = 0.0
        self.label = ""
        self.volume = 70          # 0..100
        self.squelch = 0          # 0 = monitor mode (always open); reception is
                                  # marginal here, so default to hearing everything
        self.error: str | None = None

    # ---------- public control surface ----------
    def status(self) -> dict:
        return {
            "listening": self.listening,
            "freq": self.freq_mhz,
            "label": self.label,
            "volume": self.volume,
            "squelch": self.squelch,
            "error": self.error,
        }

    def set_audio(self, volume=None, squelch=None) -> dict:
        if volume is not None:
            self.volume = int(max(0, min(100, volume)))
        if squelch is not None:
            self.squelch = int(max(0, min(100, squelch)))
        return self.status()

    def listen(self, freq_mhz: float, label: str = "") -> dict:
        lo, hi = config.AIRBAND_MIN_MHZ, config.AIRBAND_MAX_MHZ
        if not (lo <= freq_mhz <= hi):
            self.error = f"Frequency {freq_mhz} MHz outside airband {lo}-{hi} MHz"
            return self.status()
        with self._lock:
            self._stop_locked()
            self.error = None
            self.freq_mhz = round(float(freq_mhz), 3)
            self.label = label or "manual"
            self._stop.clear()
            self._cb_leftover = None
            _drain(self._audio_q)
            try:
                self._start_stream()
                self._start_hackrf()
            except Exception as e:  # noqa: BLE001
                self.error = f"{type(e).__name__}: {e}"
                self._stop_locked()
                return self.status()
            self.listening = True
        return self.status()

    def stop(self) -> dict:
        with self._lock:
            self._stop_locked()
        return self.status()

    # ---------- internals (call with lock held) ----------
    def _start_stream(self):
        import sounddevice as sd
        self._stream = sd.OutputStream(
            samplerate=AUDIO_FS, channels=1, dtype="float32",
            blocksize=2048, callback=self._audio_callback,
        )
        self._stream.start()

    def _hackrf_cmd(self):
        f_center = int(self.freq_mhz * 1e6) - LO_OFFSET
        return [
            config.HACKRF_TRANSFER, "-r", "-",
            "-f", str(f_center), "-s", str(FS),
            "-a", str(RF_AMP), "-l", str(LNA_GAIN), "-g", str(VGA_GAIN),
        ]

    def _start_hackrf(self):
        # One worker thread owns the hackrf_transfer subprocess and retries it
        # if the USB bus hiccups and returns no data (the "5 devices on the bus"
        # 0-byte streaming glitch).
        self._reader = threading.Thread(target=self._worker, daemon=True)
        self._reader.start()

    def _stop_locked(self):
        self._stop.set()
        if self._proc is not None:
            try:
                self._proc.terminate()
            except Exception:
                pass
            self._proc = None
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self.listening = False
        self.label = ""

    def _stderr_drain(self, proc):
        if proc.stderr is None:
            return
        for raw in iter(proc.stderr.readline, b""):
            if self._stop.is_set():
                break
            line = raw.decode("utf-8", "replace").strip().lower()
            if any(k in line for k in ("couldn't", "cannot open", "resource busy", "hackrf_open")):
                self.error = (
                    "HackRF open error (close SDR++/SDRTrunk; check USB): "
                    + raw.decode("utf-8", "replace").strip()
                )

    def _worker(self):
        """Spawn hackrf_transfer, demod its stream; retry on a 0-byte USB glitch."""
        attempts = 0
        MAX_ATTEMPTS = 4
        while not self._stop.is_set() and attempts < MAX_ATTEMPTS:
            try:
                proc = subprocess.Popen(
                    self._hackrf_cmd(),
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
                )
            except Exception as e:  # noqa: BLE001
                self.error = f"Failed to launch hackrf_transfer: {e}"
                return
            self._proc = proc
            threading.Thread(target=self._stderr_drain, args=(proc,), daemon=True).start()

            got_bytes = self._process_stream(proc)
            try:
                proc.terminate()
            except Exception:
                pass

            if self._stop.is_set():
                return
            if got_bytes:
                # Stream ended on its own (not user stop) -> restart fresh.
                attempts = 0
                continue
            attempts += 1
            self.error = (
                f"HackRF returned no data (USB bus contention), retry {attempts}/{MAX_ATTEMPTS}"
            )
        if not self._stop.is_set():
            self.error = (
                "HackRF stream failed after retries — move the HackRF to its own "
                "USB port/hub, use a good cable, and close other USB-heavy devices."
            )
            self.listening = False

    def _process_stream(self, proc) -> bool:
        """Read+demod one hackrf_transfer process to end. Returns True if any data flowed."""
        if proc.stdout is None:
            return False
        w = -2.0 * math.pi * LO_OFFSET / FS          # negative: +offset channel -> DC
        nco_phase = 0.0
        lpf_zi = (lfilter_zi(_LPF_TAPS, 1.0) * 0).astype(np.complex64)
        dcb_zi = lfilter_zi(_DCB_B, _DCB_A).astype(np.float32)
        sq_open = False
        hang = 0
        HANG_BLOCKS = 8
        got = False

        while not self._stop.is_set():
            buf = proc.stdout.read(BLOCK_BYTES)
            if not buf:
                break
            if not got:
                got = True
                self.error = None  # data is flowing; clear any stale retry message
            if len(buf) & 1:
                buf = buf[:-1]
            raw = np.frombuffer(buf, dtype=np.int8).astype(np.float32) / 127.0
            iq = (raw[0::2] + 1j * raw[1::2]).astype(np.complex64)

            n = np.arange(iq.size)
            mix = np.exp(1j * (nco_phase + w * n)).astype(np.complex64)
            nco_phase = (nco_phase + w * iq.size) % (2 * math.pi)
            shifted = iq * mix

            filt, lpf_zi = lfilter(_LPF_TAPS, 1.0, shifted, zi=lpf_zi)
            base = filt[::DECIM]
            env = np.abs(base).astype(np.float32)

            level = float(np.mean(env))
            open_th, close_th = _squelch_thresholds(self.squelch)
            if open_th <= 0.0:
                sq_open = True
            elif sq_open:
                if level < close_th:
                    hang -= 1
                    if hang <= 0:
                        sq_open = False
                else:
                    hang = HANG_BLOCKS
            else:
                if level > open_th:
                    sq_open = True
                    hang = HANG_BLOCKS

            voice, dcb_zi = lfilter(_DCB_B, _DCB_A, env, zi=dcb_zi)
            if not sq_open:
                out = np.zeros_like(voice)
            else:
                peak = float(np.max(np.abs(voice))) + 1e-9
                out = (voice / peak) * 0.6 * (self.volume / 100.0)

            audio = resample_poly(out, AUDIO_FS, INT_FS).astype(np.float32)
            try:
                self._audio_q.put_nowait(audio)
            except queue.Full:
                pass  # drop to stay real-time
        return got

    def _audio_callback(self, outdata, frames, time_info, status):
        buf = np.zeros(frames, dtype=np.float32)
        filled = 0
        while filled < frames:
            chunk = self._cb_leftover
            if chunk is None:
                try:
                    chunk = self._audio_q.get_nowait()
                except queue.Empty:
                    break
            take = min(frames - filled, chunk.size)
            buf[filled:filled + take] = chunk[:take]
            filled += take
            self._cb_leftover = chunk[take:] if take < chunk.size else None
        outdata[:, 0] = buf


def _drain(q: queue.Queue):
    try:
        while True:
            q.get_nowait()
    except queue.Empty:
        pass


# module-level singleton
radio = AirbandRadio()
