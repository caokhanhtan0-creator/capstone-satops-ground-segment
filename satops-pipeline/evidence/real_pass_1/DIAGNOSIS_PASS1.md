# Pass #1 RF & Decoder Diagnosis (`METEOR-M2_4_20261119T065204Z`)

## 1. Pass Metadata
- **Pass ID:** `METEOR-M2_4_20261119T065204Z` (`METEOR-M2 4`, NORAD `59051`)
- **Window (UTC):** `actual_start_utc = 2026-11-19T06:51:04Z`, `AOS = 06:52:04Z`, `TCA = 06:59:24Z` (`t = 500 s` from capture start), `LOS = 07:06:45Z`, `actual_stop_utc = 07:07:46Z` (`Max El = 37.88°`)
- **Recorded IQ:** `4,097,912,832 bytes` (`cs16`, `1.024 MS/s`, `137.900 MHz`, requested gain `35 dB`)
- **Automated Outcome:** `FAILED` (`no_signal_lock_or_flat_image`, `0` CADU frames)

## 2. Checks Executed & Raw Outputs

### 2.1 Decoder Completeness & Manual Re-decode (§3.1 & §3.3 Mode Check)
- **Original `decode.log`:** Started `07:07:46Z`, logged `Progress 46.000000%, SNR : 0.000000dB` at `07:07:50Z`, and finished (`Demodulation finished` / `Done! Goodbye`) at `07:07:54Z` (`8 s` elapsed on GPU-enabled host #1; `meteor_m2-x_lrpt.cadu = 0 bytes`).
- **Manual 72k re-decode (`satdump meteor_m2-x_lrpt baseband ...` on host #2):**
```text
real    0m18,831s
[15:18:40 - 19/11/2026] (I) Progress 11.100000%, SNR : 0.000000dB, Peak SNR: 0.000000dB
[15:18:40 - 19/11/2026] (I) Progress inf%, Viterbi : NOSYNC BER : 0.428467, Deframer : NOSYNC
[15:18:50 - 19/11/2026] (I) Progress 67.400000%, SNR : 0.000000dB, Peak SNR: 0.000000dB
[15:18:50 - 19/11/2026] (I) Progress inf%, Viterbi : NOSYNC BER : 0.419922, Deframer : NOSYNC
[15:18:55 - 19/11/2026] (I) Demodulation finished
meteor_m2-x_lrpt.cadu: 0 bytes
[15:19:00 - 19/11/2026] (I) Progress 20.200000%, SNR : 0.000000dB, Peak SNR: 0.000000dB
[15:19:00 - 19/11/2026] (I) Progress inf%, Viterbi : NOSYNC BER : 0.402832, Deframer : NOSYNC
[15:19:10 - 19/11/2026] (I) Progress 69.500000%, SNR : 0.000000dB, Peak SNR: 0.000000dB
[15:19:15 - 19/11/2026] (I) Demodulation finished
meteor_m2-x_lrpt_80k.cadu: 0 bytes
```

### 2.2 Spectrum & Clipping Analysis (`spectrum_check.py`, §3.2)
- **Pass #1** (`t = 380 s`, `500 s` **[TCA]**, `620 s`): All twenty 20 kHz sub-bands across `-200` to `+200 kHz` were flat between `99.1 dB` and `101.9 dB` with no `120–150 kHz` LRPT plateau near `0 kHz` (`-40` to `+40 kHz` measured `99.1–100.5 dB`). Peak `int16` sample magnitudes were `15974` (`t=380s`), `19353` (`t=500s`), and `15718` (`t=620s`) out of `32767` full scale.
- **120 s Off-Pass Noise Reference (`t = 60 s`, recorded 2026-11-19 15:25Z)**: All twenty 20 kHz sub-bands were flat between `82.8 dB` and `85.2 dB`, with `largest I or Q value: 2714`.

### 2.3 Satellite Status, Config & Antenna (§3.3)
- **SatNOGS Network (2026-11-19 UTC)**: Confirmed `METEOR-M2 4` actively transmitted LRPT on `137.9000 MHz` throughout 2026-11-19, including a good reception at regional station `4330 - I LOVE BALI` (`06:44:32–06:56:57Z`) on the exact ascending pass immediately prior to Hanoi (`06:52:04–07:06:45Z`). Both `METEOR-M2 3` (`57166`) and `METEOR-M2 4` (`59051`) are verified at `137900000` Hz in `config.json`.
- **Antenna & SDR Hardware**: Single vertical telescopic monopole whip on a magnetic base (stock kit) connected to a remarked V3 RTL-SDR dongle (`0bda:2832`) whose tuner enumerates in `librtlsdr` as Fitipower FC0013, hardware-capped at `19.7 dB` gain (no LNA, no 137 MHz SAW filter).

## 3. Epistemic Conclusion
- **Observed:**
1. SatDump processed the entire 4.10 GB file to `Demodulation finished` in both automated (`8 s`) and manual (`18.8 s`) runs; SatDump v1.2.2 prints progress at ~10 s intervals and omits a final `100%` line when finishing mid-interval.
2. Both `72k` (`meteor_m2-x_lrpt`) and `80k` (`meteor_m2-x_lrpt_80k`) pipelines yielded `0 bytes` `.cadu`, `SNR = 0.00 dB`, and `BER ≈ 0.40–0.43`.
3. Spectrum power across `±200 kHz` during Pass #1 (`99.1–101.9 dB`) showed no LRPT spectral hump compared to the off-pass noise reference (`82.8–85.2 dB`), and max sample amplitude (`19353` vs `32767` full scale) confirmed zero ADC clipping.
4. `METEOR-M2 4` was actively transmitting on `137.900 MHz` on 2026-11-19 (confirmed by SatNOGS station `4330 - I LOVE BALI` on the same orbit).
- **Inferred:**
1. **No software/pipeline bug caused the zero-frame result**; the pipeline captured the full pass and honestly classified a non-locked RF link as `FAILED`.
2. **Insufficient RF link margin prevented QPSK Viterbi lock:** The combination of a linearly polarized vertical telescopic monopole (polarization mismatch and poor overhead pattern at `37.88°` elevation), an FC0013 tuner hardware-capped at `19.7 dB` gain without an LNA/SAW filter, and ~17 dB elevated urban RF noise floor kept $E_b/N_0$ below the ~7–8 dB Viterbi lock threshold.
- **Assumed:**
1. Replacing the stock vertical monopole with a properly tuned horizontal V-dipole or circularly polarized QFH/turnstile antenna outdoors, paired with a genuine R820T2/R828D SDR (~49.6 dB max gain) and 137 MHz LNA/SAW filter, will raise $E_b/N_0$ above the LRPT demodulation threshold without changing pipeline software.