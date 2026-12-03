import numpy as np, sys

fs = 1_024_000
path, t = sys.argv[1], float(sys.argv[2])
raw = np.fromfile(path, dtype=np.int16, count=2 * fs, offset=int(t * fs) * 4)
x = raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)
seg = 4096
blocks = x[: len(x) // seg * seg].reshape(-1, seg) * np.hanning(seg)
spec = np.mean(np.abs(np.fft.fftshift(np.fft.fft(blocks, axis=1), axes=1)) ** 2, axis=0)
f = np.fft.fftshift(np.fft.fftfreq(seg, 1 / fs))
db = 10 * np.log10(spec + 1e-12)

for lo in range(-200_000, 200_000, 20_000):
    m = (f >= lo) & (f < lo + 20_000)
    print(f"{lo/1e3:+5.0f} to {(lo+20_000)/1e3:+5.0f} kHz  {db[m].mean():6.1f} dB")
print("largest I or Q value:", np.abs(raw).max())
