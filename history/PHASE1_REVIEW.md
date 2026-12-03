# Phase 1 Review - Foundation Checkpoint

## 1. Concept Self-Check

### Q1: What is the practical difference between a LEO, MEO, and GEO orbit, and which one do NOAA weather satellites use?
* **Answer:** 
  * **LEO (Low Earth Orbit):** Altitudes ranging from ~160 km to 2,000 km. Fast orbital periods (~90–120 minutes), lower propagation delay, and limited ground station coverage per pass.
  * **MEO (Medium Earth Orbit):** Altitudes from ~2,000 km to just below 35,786 km. Primarily used for navigation satellite constellations like GPS, Galileo, and GLONASS.
  * **GEO (Geostationary Orbit):** Altitude at ~35,786 km matching Earth's rotational period, keeping the satellite fixed relative to a surface point.
  * **NOAA Satellites:** NOAA polar-orbiting weather satellites (e.g., NOAA-15, NOAA-18, NOAA-19) operate in **LEO** (specifically Sun-synchronous orbits) to capture high-resolution imagery globally.

### Q2: Why does a satellite's radio signal shift frequency slightly during a pass, and what effect does this have on reception?
* **Answer:** 
  * The frequency shift occurs due to the **Doppler Effect**, caused by the high relative velocity of the LEO satellite toward and away from the ground station.
  * As the satellite approaches, the observed frequency is higher than the nominal transmitter frequency; as it moves away, the frequency decreases.
  * **Effect on Reception:** If Doppler shift is not compensated for during capture, the receiver will drift out of the signal bandwidth, resulting in loss of lock, corrupted data packets, or heavily degraded image lines in SatDump.

### Q3: Why does a pass with a higher maximum elevation generally give a cleaner signal than a low, grazing pass?
* **Answer:** 
  * A pass with higher maximum elevation (closer to zenith) offers a shorter Line-of-Sight (LOS) distance between the satellite and ground station, resulting in less free-space path loss.
  * It also travels through less atmospheric mass and encounters fewer terrestrial obstructions (trees, buildings, ground clutter) and local RF noise compared to low-elevation grazing passes.

### Q4: What does a TLE (Two-Line Element Set) actually describe, and why does it need to be reasonably recent to give an accurate pass prediction?
* **Answer:** 
  * A TLE encodes the Keplerian orbital elements of a space object at a specific epoch, along with drag coefficients and historical motion parameters.
  * **Need for Fresh TLEs:** Atmospheric drag, solar radiation pressure, and gravitational perturbations cause orbital drift over time. Using an outdated TLE leads to significant positional errors, resulting in incorrect pass start/end predictions and misaligned antenna pointing/Doppler tracking.

### Q5: What is the difference between GMAT's role and SatDump's role in the pipeline?
* **Answer:** 
  * **GMAT (General Mission Analysis Tool):** Used for mission design, trajectory propagation, ground station contact window prediction, and orbital mechanics modeling.
  * **SatDump:** Used for RF signal processing, raw IQ data capture, demodulation, and automated protocol decoding (e.g., NOAA APT image decoding).

---

## 2. Tool Fluency Check

* **Claude Code:** Verified. Operational in terminal via `claude` CLI, responsive to repo structure queries and Git command automation.
* **GMAT:** Verified. Successfully loaded and executed the Session 4 NOAA-19 ground station scenario script without errors.
* **SatDump:** Verified. `satdump-ui` launched correctly and identified the connected SDR dongle (`Generic RTL2832U`) in the Recorder tab.
* **SatNOGS:** Verified. Authenticated on `network.satnogs.org`, dashboard and observation browser fully accessible.

---

## 3. Repo Audit

The following deliverables from Foundation Phase (Sessions 3–8) have been confirmed present in the `satops-internship` repository:

1. **GMAT Scenario & Automation (Session 4):** Present (GMAT script and automation wrapper for NOAA-19 ground station tracking).
2. **RTL-SDR Receive Chain Notes (Session 5):** Present (RF chain validation and hardware setup notes).
3. **Decoded Satellite Image & Pass Details (Session 7):** Present (Decoded APT image file and pass metadata record).
4. **Pipeline Documentation & README (Session 8):** Present (`PIPELINE.md` fully documented and linked from updated `README.md`).

---
*Status: Phase 1 (Foundation) successfully completed.*
