"""Demod a captured airband IQ file to WAV + report envelope/audio stats for squelch calibration."""
import sys
import numpy as np
from scipy.signal import firwin, lfilter, lfilter_zi, resample_poly
from scipy.io import wavfile

FS = 2_000_000
LO_OFFSET = 250_000
DECIM = 40
INT_FS = FS // DECIM
AUDIO_FS = 48_000

path = sys.argv[1]
raw = np.fromfile(path, dtype=np.int8).astype(np.float32) / 127.0
iq = raw[0::2] + 1j * raw[1::2]

# NCO: negative sign brings the +LO_OFFSET channel down to DC
w = -2 * np.pi * LO_OFFSET / FS
n = np.arange(iq.size)
shifted = iq * np.exp(1j * w * n)

LPF = firwin(127, 7000, fs=FS)
filt = lfilter(LPF, 1.0, shifted)
base = filt[::DECIM]
env = np.abs(base).astype(np.float32)

# audio = carrier-removed envelope
dcb_b = np.array([1.0, -1.0]); dcb_a = np.array([1.0, -0.9995])
voice = lfilter(dcb_b, dcb_a, env)

# stats in 50ms windows -> distinguish carrier-present vs noise-only
win = INT_FS // 20
levels = np.array([env[i:i+win].mean() for i in range(0, len(env)-win, win)])
print(f"file: {path}  dur={iq.size/FS:.1f}s")
print(f"envelope: min={levels.min():.4f}  median={np.median(levels):.4f}  "
      f"p90={np.percentile(levels,90):.4f}  max={levels.max():.4f}")
print(f"audio(voice) RMS={np.sqrt(np.mean(voice**2)):.5f}  peak={np.max(np.abs(voice)):.4f}")
# how bimodal? gap between quiet and loud windows = squelch headroom
print(f"window levels: 10th={np.percentile(levels,10):.4f}  50th={np.median(levels):.4f}  "
      f"90th={np.percentile(levels,90):.4f}")

# normalize + write wav so a human can listen
audio = resample_poly(voice, AUDIO_FS, INT_FS)
pk = np.max(np.abs(audio)) + 1e-9
audio = (audio / pk * 0.8 * 32767).astype(np.int16)
wav = path.replace('.iq', '.wav')
wavfile.write(wav, AUDIO_FS, audio)
print(f"wrote {wav}")
