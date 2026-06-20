"""Measure channel-vs-noise SNR for a capture centered LO_OFFSET below the channel."""
import sys
import numpy as np

FS = 2_000_000
LO_OFFSET = 250_000
path = sys.argv[1]
label = sys.argv[2] if len(sys.argv) > 2 else path

raw = np.fromfile(path, dtype=np.int8).astype(np.float32)
raw = raw / 127.0
iq = raw[0::2] + 1j * raw[1::2]
N = 1 << 18
seg = iq[:N] * np.hanning(N)
S = np.abs(np.fft.fftshift(np.fft.fft(seg)))
f = np.fft.fftshift(np.fft.fftfreq(N, 1.0 / FS))


def bp(center, bw=15000.0):
    m = (f > center - bw) & (f < center + bw)
    return float(np.mean(S[m] ** 2))


ch = bp(LO_OFFSET)
noise = bp(-700000.0)
dc = bp(0.0)
snr = 10 * np.log10(ch / (noise + 1e-12))
print(f"{label}: |IQ|mean={np.mean(np.abs(iq)):.4f}")
print(f"  channel(+{LO_OFFSET/1e3:.0f}k)={ch:.2e}  noise(-700k)={noise:.2e}  DCspike={dc:.2e}")
print(f"  channel/noise SNR = {snr:.1f} dB   strongest bin {f[np.argmax(S)]/1e3:+.0f} kHz")
