# Satellite Capture Pipeline (NOAA APT)

End-to-end write-up of my ground station: how it is built, how a pass is predicted,
how the signal is captured and decoded, and what came out of it.

This is written so that someone with **no prior context** can sit down at the same
hardware and repeat the capture. Every value I actually used is given explicitly.

**What this pipeline does:** receives the analogue APT (Automatic Picture
Transmission) downlink from a NOAA polar-orbiting weather satellite as it flies
overhead, and decodes it into a visible-light / infrared image of the earth below
the satellite's track.

---

## 1. Hardware

| Item | What I use | Notes |
|---|---|---|
| SDR receiver | **RTL2832U + R820T2 Dongle (1PPM TCXO)** | USB Software-Defined Radio. Uses R820T2 tuner (better sensitivity, lower noise floor than R820T) and RTL2832U demodulator. Includes a 1PPM TCXO for ultra-low thermal drift and aluminum case for heat dissipation. Tunable from 100 kHz to 1.7 GHz. |
| Antenna | **Stock Telescopic Monopole / Dipole Antenna** | Default antenna bundled with the RTL-SDR receiver package. |
| Feedline | Integrated / Included coax cable | Feeds signal from the antenna base directly to the USB SDR dongle. |
| Host machine | Laptop running Linux / Windows / Android | SatDump, SDR#, or Gpredict run here[cite: 1]. |

### Antenna setup (this matters more than anything else)

Although a dedicated V-dipole or QFH antenna is ideal for circular polarisation, the stock telescopic antenna bundled with the RTL2832U kit[cite: 1] can be adapted for 137 MHz NOAA reception:

- **Element Length (V-Dipole Configuration):** If deploying as a V-dipole pair, extend each telescopic leg to **~53–54 cm** (quarter wavelength at 137 MHz, $\lambda/4 \approx 54.7\text{ cm}$).
- **Leg Angle:** Set to **~120°** to direct the main receiving lobe upward toward the zenith sky track.
- **Orientation:** Position horizontally along the **East–West** line so the broadside radiation pattern covers the North–South polar transit arc of NOAA satellites.
- **Monopole Configuration Alternative:** If using a single vertical telescopic element on a magnetic base, fully extend it to **~54 cm** ($\lambda/4$) and place it on a large metal ground plane (e.g., a metal plate or car roof).
- **Height / Siting:** Get the antenna outdoors with a clear line-of-sight to the horizon. Buildings, trees, and concrete walls severely attenuate 137 MHz signals.
- **RF Interference Mitigation:** Keep away from laptops, switching power supplies, LED transformers, and Wi-Fi routers to maintain a low noise floor[cite: 1]. Use USB extension cables to separate the dongle from host computer RF hash.

---

## 2. Software

| Tool | Role in the pipeline |
|---|---|
| **Gpredict** | Pass prediction. Tracks satellites from TLE orbital data and tells me *when* a given satellite will be above my horizon, for *how long*, and *how high* it will get. |
| **SatDump / SDR#** | Capture **and** decode. Drives the RTL-SDR[cite: 1], records/demodulates the 137 MHz signal live, and runs the NOAA APT decoding pipeline to produce the finished image products. |
| `rtl_test` (rtl-sdr tools) | One-line sanity check that the operating system can actually see and talk to the dongle before a pass starts[cite: 1]. |

### One-time software prerequisites (Linux)

These only need doing once per machine, but if they are missed, nothing else works.

1. **Install the tools.** Gpredict from distro repositories; SatDump as an AppImage/package.
2. **Confirm the dongle is visible:**
   ```bash
   lsusb | grep -i realtek     # should show Realtek RTL2832U device
   rtl_test -t                 # should report R820T tuner type, then start sampling
   ```
3. **Block the DVB-T TV driver from grabbing the dongle.** The kernel ships a
   digital-TV driver that claims the same USB ID and will make SDR software fail
   with a "usb_claim_interface error" / device-busy message:
   ```bash
   echo 'blacklist dvb_usb_rtl28xxu' | sudo tee /etc/modprobe.d/blacklist-rtl.conf
   sudo rmmod dvb_usb_rtl28xxu    # unload it for the current session
   ```
   Reboot (or unplug/replug) afterwards.
4. **Non-root USB access.** If `rtl_test` only works under `sudo`, install the
   rtl-sdr udev rules and make sure your user is in the `plugdev` group, then
   replug the dongle.

### Reference frequencies

APT is transmitted on a fixed frequency per satellite. Getting this wrong is the
single most common reason for a capture producing nothing:

| Satellite | APT downlink |
|---|---|
| NOAA-15 | **137.6200 MHz** |
| NOAA-18 | **137.9125 MHz** |
| NOAA-19 | **137.1000 MHz** |

---

## 3. Step-by-step process

### Step 1 — Refresh the orbital data in Gpredict

TLEs (two-line element sets) describe the orbit, and they decay in accuracy within
days. Stale TLEs give predictions that are minutes and degrees off.

1. Open Gpredict.
2. **Edit → Update TLE → From network.** Wait for it to finish.

### Step 2 — Tell Gpredict where I am

Predictions are meaningless without an observer location.

1. **Edit → Preferences → Ground Stations → Add/Edit.**
2. Enter latitude, longitude and altitude for my actual location (decimal degrees;
   north and east positive). Save.
3. Make sure the module in use is set to that ground station
   (module menu → **Configure**), and that NOAA-15, NOAA-18 and NOAA-19 are all in
   the module's satellite list.

### Step 3 — Find a usable pass

1. In the module, open the **Future passes** list (module menu → *Future passes*,
   or right-click a satellite → *Future passes*).
2. For each candidate pass, read off:
   - **AOS** (Acquisition of Signal) — when the satellite rises above the horizon.
   - **LOS** (Loss of Signal) — when it sets.
   - **Max elevation** — how high above the horizon it gets, in degrees.
   - **Duration** — typically 10–15 minutes for a good NOAA pass.
3. **Choose on max elevation.** This is the quality lever:
   - **> 60°** — excellent, nearly overhead, best chance of a clean full image.
   - **30–60°** — good, usable.
   - **10–30°** — marginal; expect noise bars and a partial image.
   - **< 10°** — don't bother. The signal spends the whole pass skimming through
     the thickest slice of atmosphere and through any terrain/buildings on the
     horizon, and the slant range is far longer.
4. Note the pass **direction** (northbound vs southbound) and write down AOS, LOS
   and max elevation. Be ready **5 minutes before AOS** — everything below must
   already be configured by then.

### Step 4 — Configure SatDump's Recorder tab

Launch the UI (`satdump-ui`, or the AppImage) and open the **Recorder** tab. Work
down the left-hand side:

1. **Device selection.** In the source dropdown pick the RTL-SDR — it appears as
   **"Generic RTL2832U"** or similar (V4 units may report `RTL2832U OEM`). If the
   list is empty, hit the refresh icon; if it is still empty, the dongle is not
   plugged in, is claimed by the DVB driver, or lacks USB permissions (see §2).
2. **Sample rate.** `2.4 MSPS` is the standard safe choice for an RTL-SDR
   (`1.024 MSPS` also works fine and is lighter on a slow laptop). APT is very
   narrowband, so a high rate buys nothing — but a rate the USB bus can't sustain
   causes dropped samples and corrupted lines.
3. **Frequency.** Type the APT frequency for the satellite being captured — e.g.
   `137.1000` MHz for NOAA-19. **Check the units on the field before hitting
   start**; entering a value into the wrong unit (Hz vs MHz) tunes the radio
   somewhere else entirely and the waterfall stays flat and empty.
4. **Gain / AGC.**
   - Turn **AGC off** and set the gain manually. AGC on an RTL-SDR chases the
     noise floor and pumps the level up and down mid-pass, which shows up as
     banding in the decoded image.
   - Start around **30–40 dB** of manual gain. Then watch the FFT: raise it until
     the noise floor lifts clearly off the bottom of the display, but back off if
     the display starts looking flat-topped/saturated. Too much gain overloads the
     front end; too little buries the satellite in the noise floor.
   - Leave **bias tee OFF** — the V-dipole is passive and needs no DC power. Only
     enable it if a powered LNA is inline.
5. **Start the device.** Click **Start** on the source. The waterfall/FFT should
   come alive with noise. This confirms the radio is running; the satellite is not
   up yet.
6. **Set up the decoding pipeline.** In the Recorder's processing panel:
   - Pipeline: **`NOAA APT`**.
   - **Satellite number**: set to the satellite actually being received —
     `15`, `18` or `19`. SatDump uses this to pick the right calibration and
     geometry for the products, so a wrong number yields an image that decodes but
     is labelled/calibrated/projected wrong.
   - Set the **output directory** to somewhere I can find again.
   - (Optional but recommended the first few times: also tick **record baseband**.
     It produces a large file, but it means a botched decode can be re-run offline
     from the raw IQ instead of losing the pass forever.)

### Step 5 — Run the capture during the pass

1. At **AOS**, click **Start** on the processing/pipeline (the source is already
   running from step 4.5). Starting a minute early is free; starting late loses
   the top of the image.
2. Watch the FFT. Within a minute or two of AOS a distinct carrier should appear
   near the centre and **slowly drift across the display** — that drift is
   Doppler shift (≈ ±3 kHz at 137 MHz as the satellite approaches then recedes).
   SatDump's APT demodulator is wide enough to track it, so **no manual Doppler
   correction is needed**; do not chase the signal by retuning.
3. Hands off from here:
   - Don't move or re-aim the antenna — the V-dipole is fixed and omnidirectional
     enough; touching it adds noise and changes the match.
   - Don't change gain mid-pass unless the signal is visibly clipping.
   - Don't put the laptop to sleep, and keep it plugged in.
4. The live APT image builds downward, line by line, in real time. Expect the
   strongest, cleanest lines around **maximum elevation** (mid-pass) and noisier
   lines at the start and end, when the satellite is low.
5. At **LOS**, **Stop** the processing first, then **Stop** the source device.
   SatDump finalises and writes the products on stop — killing the app instead can
   leave the output incomplete.

### Step 6 — Review the decoded output

1. SatDump writes a timestamped folder in the output directory, named for the
   satellite and pass (e.g. `NOAA-19_APT_<timestamp>/`). It contains the decoded
   image products plus a `dataset.json` describing the pass.
2. Open the products in SatDump's **Viewer** tab (or just look at the PNGs). For
   NOAA APT you typically get:
   - the **raw APT** frame (both channels side by side, with telemetry wedges down
     the edges),
   - the separated **channel A** and **channel B** images (visible and infrared,
     depending on whether the pass was day or night),
   - **composites** such as MCIR / thermal, when calibration is applied.
3. In the Viewer, optionally apply a **projection** (e.g. equirectangular) and a
   **map overlay** to turn the raw curved swath into something geographically
   readable. This is the quickest way to confirm the image really is your part of
   the world and not noise that happens to look like cloud.
4. **Judge the quality honestly** — this is the assessment recorded in §4:
   - **Clean** — continuous image, coastlines/cloud structure clearly visible,
     little or no horizontal noise banding.
   - **Noisy** — recognisable image, but streaked with static bars; usually a
     low-elevation pass, too little/too much gain, or local interference.
   - **Partial** — only part of the pass decoded (started late, stopped early, or
     the signal dropped out), so the image is short or breaks up.
5. Save the image and note the pass details (satellite, date/time, frequency, max
   elevation, quality) — those are the record that this pipeline worked.

---

## 4. My actual result

<!-- FILL IN: replace each ___ with the real value from my capture -->

| Field | Value |
|---|---|
| Satellite | `___` |
| Date / time (with timezone) | `___` |
| Frequency | `___` MHz |
| Max elevation | `___` degrees |
| Quality | `___` (clean / noisy / partial) |
| Decoded image file | `___` |

Summary sentence: I captured **`___`** on **`___`** at **`___` MHz**, with a
maximum elevation of **`___` degrees**. The decoded image quality was **`___`**.

> **Not yet filled in.** These five values come from my own capture session and
> are deliberately left blank rather than guessed. Everything above this section
> is the reusable procedure; this section is the evidence that I ran it.

---

## 5. Problems I hit and how I fixed them

<!-- FILL IN: describe the actual problem(s) and fix(es), or replace this whole section with "None - the capture ran without issues." -->

| Problem | Symptom | Fix |
|---|---|---|
| `___` | `___` | `___` |

### Reference: common failure modes for this pipeline

Kept here for the next capture, whether or not I hit them this time.

- **RTL-SDR not detected / device list empty in SatDump.** The kernel DVB-T
  driver has claimed the dongle, or USB permissions are missing. Blacklist
  `dvb_usb_rtl28xxu`, `rmmod` it, fix the udev rules, replug, and re-check with
  `rtl_test -t` (see §2).
- **Wrong frequency entered.** Flat, empty waterfall for the whole pass, no
  carrier ever appears. Re-check the value *and the unit* of the frequency field
  against the table in §2 (137.6200 / 137.9125 / 137.1000 MHz).
- **Wrong satellite number in the pipeline.** Image decodes, but products are
  labelled/calibrated/projected for the wrong spacecraft. Set the NOAA satellite
  number to match the frequency being received.
- **Very noisy image on a high-elevation pass.** Almost always local: gain set by
  AGC instead of manually, USB 3 / laptop interference, or the antenna indoors or
  next to a wall. Disable AGC, set gain manually, move the antenna outside and
  away from the computer, add a ferrite.
- **Image only covers part of the pass.** Processing started after AOS or stopped
  before LOS. Be configured and running 5 minutes before AOS next time.
- **Streaks / skewed or torn lines.** Dropped samples — sample rate too high for
  the machine or USB bus. Drop to 1.024 MSPS and close other heavy applications.
- **Prediction didn't match reality (satellite appeared minutes off).** Stale
  TLEs. Update from network in Gpredict before every session.

---

## 6. Quick repeat checklist

For the next pass, once everything above is set up:

- [ ] Gpredict: **Edit → Update TLE → From network**
- [ ] Gpredict: pick a pass with **max elevation > 30°**; write down AOS / LOS / max elevation
- [ ] Antenna outside, legs ~53–54 cm, 120° V, legs aligned **East–West**, sky clear
- [ ] `rtl_test -t` passes
- [ ] SatDump Recorder: device = Generic RTL2832U, 2.4 MSPS, correct APT frequency, **AGC off**, manual gain ~30–40 dB, bias tee off
- [ ] Pipeline = **NOAA APT**, correct **satellite number**, output directory set
- [ ] Source **started** 5 minutes before AOS
- [ ] Processing **started at AOS**, hands off during the pass
- [ ] Processing **stopped at LOS**, then source stopped
- [ ] Output reviewed in the Viewer, quality assessed, image + pass details saved and committed

---

## 7. Where this fits later

This reception pipeline is one of the four pieces that the program's capstone
integrates (alongside a telemetry dashboard, an AI anomaly assistant, and
mission-planning work), and it is also the thing that later gets **automated to
run unattended**. That is the reason this document specifies exact values rather
than "set the gain appropriately" — an automation script, or future me, needs the
numbers, not the intent.
