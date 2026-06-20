"""Is the captured airband signal real voice, or just static? Evidence, not assumption."""
import sys
import numpy as np
from scipy.signal import firwin, lfilter, welch

FS = 2_000_000; LO_OFFSET = 250_000; DECIM = 40; INT_FS = FS // DECIM
path = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\mwsan\HackRF\plane-comms-tracker\atis.iq"

raw = np.fromfile(path, dtype=np.int8).astype(np.float32) / 127.0
iq = raw[0::2] + 1j * raw[1::2]
w = -2 * np.pi * LO_OFFSET / FS
iq = iq * np.exp(1j * w * np.arange(iq.size))
LPF = firwin(127, 7000, fs=FS)
base = lfilter(LPF, 1.0, iq)[::DECIM]
env = np.abs(base).astype(np.float64)

# 1) carrier vs modulation: a strong AM voice signal has a steady carrier (high mean)
#    AND a modulating component. Pure noise: std/mean ~0.52 (Rayleigh), no carrier.
print(f"envelope mean={env.mean():.4f} std={env.std():.4f}  std/mean={env.std()/env.mean():.3f}")

voice = env - lfilter([1.0, -1.0], [1.0, -0.9995], env) * 0  # keep AC: subtract slow mean
ac = env - np.convolve(env, np.ones(2000)/2000, mode='same')

# 2) audio-band spectrum: voice concentrates 300-3000 Hz; static is ~flat to 7 kHz
f, P = welch(ac, fs=INT_FS, nperseg=4096)
def band(lo, hi):
    m = (f >= lo) & (f < hi); return float(np.trapz(P[m], f[m]))
voiceband = band(300, 3000); highband = band(3000, 7000)
print(f"audio energy 300-3000Hz={voiceband:.2e}  3000-7000Hz={highband:.2e}  "
      f"voice/high ratio={voiceband/(highband+1e-12):.2f}  (voice>>1, static~0.7)")

# 3) syllabic variation: voice has loud/quiet syllables; static is uniform
win = INT_FS // 20  # 50 ms
rms = np.array([np.sqrt(np.mean(ac[i:i+win]**2)) for i in range(0, len(ac)-win, win)])
print(f"50ms-window audio RMS: mean={rms.mean():.4f} std={rms.std():.4f}  "
      f"std/mean={rms.std()/rms.mean():.3f}  (voice>0.4, static<0.15)")
print(f"peak/median window = {rms.max()/np.median(rms):.2f}  (voice has loud syllables >3)")

# 4) where is the spectral peak in the whole 2MHz capture (is the carrier real & on-freq?)
N = 1 << 18
S = np.abs(np.fft.fftshift(np.fft.fft((raw[0::2]+1j*raw[1::2])[:N]*np.hanning(N))))
fr = np.fft.fftshift(np.fft.fftfreq(N, 1/FS))
print(f"strongest bin in capture: {fr[np.argmax(S)]/1e3:+.1f} kHz "
      f"(channel should be at +{LO_OFFSET/1e3:.0f} kHz; DC spike at 0)")
