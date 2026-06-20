"""Diagnose airband RX: where is the signal, which NCO sign demods it, how loud."""
import numpy as np
from scipy.signal import firwin, lfilter, lfilter_zi
import sounddevice as sd

FS = 2_000_000
LO_OFFSET = 250_000
DECIM = 40
cap = r"C:\Users\mwsan\HackRF\plane-comms-tracker\cap.iq"

raw = np.fromfile(cap, dtype=np.int8).astype(np.float32) / 127.0
iq = raw[0::2] + 1j * raw[1::2]
print(f"samples: {iq.size:,}  raw |IQ| mean={np.mean(np.abs(iq)):.4f}  "
      f"DC offset I={np.mean(raw[0::2]):+.4f} Q={np.mean(raw[1::2]):+.4f}")

# --- where is the energy? coarse spectrum ---
N = 1 << 18
seg = iq[:N] * np.hanning(N)
S = np.abs(np.fft.fftshift(np.fft.fft(seg)))
freqs = np.fft.fftshift(np.fft.fftfreq(N, 1 / FS))
# power in 10 kHz bins around DC and around +/-LO_OFFSET
def band_pow(center, bw=8000):
    m = (freqs > center - bw) & (freqs < center + bw)
    return float(np.mean(S[m] ** 2))
p_dc = band_pow(0)
p_plus = band_pow(+LO_OFFSET)
p_minus = band_pow(-LO_OFFSET)
peak_hz = freqs[np.argmax(S)]
print(f"spectral peak at {peak_hz/1e3:+.1f} kHz")
print(f"band power: DC={p_dc:.3e}  +{LO_OFFSET/1e3:.0f}kHz={p_plus:.3e}  "
      f"-{LO_OFFSET/1e3:.0f}kHz={p_minus:.3e}")
print(f"  channel(+offset)/DC ratio = {p_plus/ (p_dc+1e-12):.2f}")

# --- demod both signs, compare AM envelope strength ---
LPF = firwin(127, 7000, fs=FS)
def demod(sign):
    w = sign * 2 * np.pi * LO_OFFSET / FS
    n = np.arange(iq.size)
    sh = iq * np.exp(1j * w * n)
    zi = lfilter_zi(LPF, 1.0) * 0
    filt, _ = lfilter(LPF, 1.0, sh, zi=zi)
    base = filt[::DECIM]
    env = np.abs(base)
    ac = env - np.mean(env)          # remove carrier DC -> audio
    return float(np.mean(env)), float(np.sqrt(np.mean(ac**2)))

for sign, name in ((-1, "NEG (current)"), (+1, "POS")):
    env_mean, audio_rms = demod(sign)
    print(f"sign {name:14s}: envelope mean={env_mean:.4f}  audio RMS={audio_rms:.5f}")

# --- audio output device ---
print("\n--- audio output ---")
try:
    d = sd.query_devices(kind="output")
    print(f"default OUTPUT: {d['name']}  (max ch {d['max_output_channels']}, "
          f"default sr {d['default_samplerate']})")
except Exception as e:
    print("query default failed:", e)
print("all output-capable devices:")
for i, dev in enumerate(sd.query_devices()):
    if dev["max_output_channels"] > 0:
        mark = " <= DEFAULT" if i == sd.default.device[1] else ""
        print(f"  [{i}] {dev['name']}{mark}")
