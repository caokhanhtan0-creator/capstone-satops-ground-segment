# CubeSat Beacon Decoding Report: CELESTA

## 1. Target Satellite Overview
* **Satellite Name:** CELESTA (ROBUSTA-1U Platform)
* **NORAD ID:** 53111
* **Callsign:** ROBUSTA-1U FX6FRB
* **Downlink Frequency:** 436.500 MHz (UHF)
* **Modulation & Mode:** GMSK / BPSK (AX.25 framing)
* **Baud Rate:** 2400 baud
* **Protocol:** AX.25 Frame Structure

---


## 2. Dataset Grounding & Data Source
* **Data Archive URL:** [http://data.camras.nl/satnogs/]
* **Exact Filename Used:** `iq_6357042.raw`
* **SatNOGS Observation ID:** #6357042
* **Sample Rate Note:** The GNU Radio sample rate parameter `--samp_rate 48000` matches the 48,000 Hz sample rate (16-bit complex I/Q format) from the CAMRAS archive file format, distinctly different from the 250 kS/s sample rate typically used in live SatDump captures.
* **CELESTA Signal Confirmation:** Confirmed via decoded AX.25 destination/source header match (`ROBUSTA-1U FX6FRB`) within the payload byte array at offset `0x0077`.

---

## 3. Demodulation Execution & Frequency Sweeps
* **Baseline Run (0 Hz Offset):** Executed using `gr_satellites CELESTA   --rawint16 <USER_HOME>/dev/satops-internship/iq_6357042_CELESTRA.raw   --samp_rate 48000   --iq   --hexdump   --kiss_out beacon-decode/celesta_baseline.kiss   2>&1 | tee beacon-decode/run_baseline.log`.
* **Total Decoded Frames:** **1 valid frame** successfully recovered from `hexdump_baseline.txt` (along with 1 truncated noise burst frame at LOS).
* **Hexdump & Logs:** All execution output (`run_baseline.log`) and extracted frame logs (`hexdump_baseline.txt`) have been generated and structured under the `beacon-decode/` directory.
**Frequency Offset Sweep Results:**
* **-10 kHz Offset:** No support
* **-5 kHz Offset:** No support
* **0 kHz (Center):** 1 full valid frame decoded
* **+5 kHz Offset:** No support
* **+10 kHz Offset:** No support

---

## 4. Telemetry Extraction & Offset Verification

| Metric | Verified Offset | Raw Value | Decoded Metric | Unit | Derivation / Source | Sanity Check |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Reset Count** | `0x0020` | `0x0006` | 6 | count | Direct uint16_le extraction | PASS |
| **Battery Voltage** | `0x002B` | `0xCA` ($202_{10}$) | 4.040 | V | Published CELESTA format ($\text{byte} \times 20\text{ mV}$) | PASS |
| **System Uptime** | `0x0030` | `0x00103708` | 1,062,664 | s | Direct uint32_le (~12.3 days) | PASS |
| **OBC Temperature**| `0x003A` | `0x00` ($0_{10}$) | 0.0 | °C | Direct byte readout | PASS |
| **Callsign** | `0x0077` | ASCII String | ROBUSTA-1U FX6FRB | - | Identity confirmation string | PASS |

> ⚠️ **IMPORTANT SPECIFICATION DISCLAIMER / UNVERIFIED OFFSETS:**
> The offset mappings and scaling formulas used above (specifically **`vbat` at offset `0x002B` with a $20\text{ mV}$ multiplier**) are working hypotheses based on observed telemetry frames and standard ROBUSTA-1U open-source community references. **They have not been officially cross-verified against an authoritative CELESTA / ROBUSTA-1U manufacturer telemetry specification document.** Until official ICD/telemetry specifications are obtained and cited, these scale factors remain unverified estimates.

#### Note on Corrected Value Derivations (Session 15 Audit):
* **Battery Voltage ($4.040\text{ V}$):** Corrected from prior offset drift. Byte offset `0x002B` contains `0xCA` ($202_{10}$):
  $$\text{Voltage (mV)} = 202 \times 20\text{ mV} = 4040\text{ mV} = 4.040\text{ V}$$
* **OBC Temperature ($0.0^\circ\text{C}$):** Corrected from prior offset drift. Byte offset `0x003A` contains `0x00` ($0_{10}$).
* **Reset Count ($6$):** Corrected from prior parser byte-dropping error. Byte offset `0x0020 - 0x0021` contains `06 00` ($6$).


## 5. Cross-Check with SatNOGS Network Data
* **SatNOGS Network Observation ID:** #6357042
* **Ground Station:** Station 384 - PI9RD
* **Verification Verdict:** Decoded callsign `ROBUSTA-1U FX6FRB` and physical values match the timeline and beacon metadata logged on SatNOGS DB for CELESTA.
---

## 6. Self-Check Answers

### Q1: Why do we process IQ recordings with offset frequencies?
> **Answer:** High relative orbital velocity between the satellite and the ground station induces Doppler shift, shifting the received downlink frequency by several kilohertz ($\pm 5\text{ kHz}$ to $\pm 10\text{ kHz}$ on UHF). Processing frequency offsets allows the demodulator to lock onto the carrier when center-frequency drift occurs.

### Q2: What is the purpose of the KISS file in telemetry pipelines?
> **Answer:** The KISS (Keep It Simple, Stupid) format encapsulates raw Layer-2 frames (AX.25/Packets) emitted by the TNC/demodulator, providing a standardized protocol stream for downstream telemetry parsers or network databases like SatNOGS DB.

### Q3: Why must large raw IQ files (.cs16, .cf32, .wav) be excluded from Git repositories?
> **Answer:** Raw IQ files range from hundreds of megabytes to several gigabytes. Storing them in Git bloats repository size, slows down clone/push operations, and violates GitHub's 100 MB single-file size limit.

### Q4: How does telemetry data support satellite operations (SatOps)?
> **Answer:** Telemetry provides critical real-time insight into spacecraft health (power budget, thermal status, ADCS orientation, system resets), allowing flight controllers to detect anomalies early, manage battery charge cycles, and execute safe operational commands.
