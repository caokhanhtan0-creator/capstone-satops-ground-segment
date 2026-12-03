"""Compare the spectrum at one time in a pass recording with a reference taken
from the SAME file (default: 10 s after capture start, i.e. inside the pre-AOS
margin, when the satellite is still below the horizon).

Why: comparing a pass recorded on one PC with a noise file recorded on another
PC, at another time or gain, mixes up station differences with signal. The
first minute of every capture is a free noise reference with the same dongle,
gain, antenna and location.

usage: python spectrum_compare.py FILE.cs16 TEST_SECONDS [REF_SECONDS] [--fs 1024000]

Prints, per 20 kHz band from -200 to +200 kHz, test dB, reference dB and the
difference, then a summary: mean difference inside +/-60 kHz (where an LRPT
signal would sit) minus the mean difference at the edges (|f| >= 140 kHz).
A real LRPT signal gives a clearly positive in-band excess (several dB);
noise only gives about 0 dB. The band containing 0 kHz is excluded (RTL-SDR
DC spike).
"""
import argparse
import numpy as np

SEG = 4096


def band_db(path, t_s, fs, seconds=1.0):
    n = int(fs * seconds)
    raw = np.fromfile(path, dtype=np.int16, count=2 * n, offset=int(t_s * fs) * 4)
    if raw.size < 2 * SEG:
        raise SystemExit(f"not enough samples at t={t_s}s in {path}")
    x = raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)
    blocks = x[: len(x) // SEG * SEG].reshape(-1, SEG) * np.hanning(SEG)
    spec = np.mean(np.abs(np.fft.fftshift(np.fft.fft(blocks, axis=1), axes=1)) ** 2, axis=0)
    f = np.fft.fftshift(np.fft.fftfreq(SEG, 1 / fs))
    out = []
    for lo in range(-200_000, 200_000, 20_000):
        m = (f >= lo) & (f < lo + 20_000)
        out.append((lo, 10 * np.log10(spec[m].mean() + 1e-12)))
    return out, int(np.abs(raw).max())


def compare(path, t_test, t_ref, fs):
    test, peak_t = band_db(path, t_test, fs)
    ref, peak_r = band_db(path, t_ref, fs)
    rows, inband, edge = [], [], []
    for (lo, a), (_, b) in zip(test, ref):
        d = a - b
        rows.append((lo, a, b, d))
        if lo <= 0 < lo + 20_000:
            continue  # DC spike band
        if -60_000 <= lo and lo + 20_000 <= 60_000:
            inband.append(d)
        elif lo + 20_000 <= -140_000 or lo >= 140_000:
            edge.append(d)
    excess = float(np.mean(inband) - np.mean(edge))
    return rows, excess, peak_t, peak_r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("test_s", type=float)
    ap.add_argument("ref_s", type=float, nargs="?", default=10.0)
    ap.add_argument("--fs", type=int, default=1_024_000)
    a = ap.parse_args()
    rows, excess, peak_t, peak_r = compare(a.file, a.test_s, a.ref_s, a.fs)
    print(f"file={a.file} test_t={a.test_s}s ref_t={a.ref_s}s fs={a.fs}")
    print("band (kHz)           test dB   ref dB   diff dB")
    for lo, t, r, d in rows:
        print(f"{lo/1e3:+5.0f} to {(lo+20_000)/1e3:+5.0f}   {t:8.1f} {r:8.1f} {d:+8.2f}")
    print(f"largest |I| or |Q|: test {peak_t}, ref {peak_r} (full scale 32767)")
    print(f"in-band excess over edges: {excess:+.2f} dB")


if __name__ == "__main__":
    main()
