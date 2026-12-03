# Session 14 & 15: CELESTA Telemetry Health Dashboard & Audited Pipeline Integration

This directory contains the Streamlit-based Telemetry Health Dashboard and decoding pipeline developed for the **CELESTA** CubeSat (NORAD 53111, Callsign: `ROBUSTA-1U FX6FRB`). The system converts raw decoded telemetry frames into a real-time operational health view with severity alerts and time-series visualization.

---

## 📌 Data Source Grounding
* **Archive Source:** [http://data.camras.nl/satnogs/](http://data.camras.nl/satnogs/)
* **Raw Recording File:** `iq_6357042.raw` (SatNOGS Observation #6357042)
* **Sample Rate:** 48,000 Hz 16-bit complex I/Q

### ⚠️ Telemetry Layout Source & Status
* **Reset Count (`0x20-0x21`), Uptime (`0x30-0x33`), Callsign (`0x77-0x87`):** Values verified against raw bytes; layout structure assumed, no ICD cited.
* **Battery Voltage (`0x2B` x 20 mV):** **UNVERIFIED / ASSUMED LAYOUT**. Values verified against raw bytes (`0xCA` $\rightarrow 4.04\text{ V}$); layout structure assumed based on sample code, no official CELESTA ICD cited.
* **OBC Temperature (`0x3A`):** **UNVERIFIED / SUSPECT**. The raw byte is `0x00` ($0.0^\circ\text{C}$), which sits among adjacent zero bytes. A reading of exactly $0.0^\circ\text{C}$ in orbit is most likely an unpopulated/unused sensor byte location rather than an active sensor reading or physical thermal anomaly.

---

## 📁 Repository Structure

* **`parse_log.py`**: Python script that parses raw hexdump/decoder log files (`hexdump_baseline.txt`), extracts physical telemetry metrics from full hex lines without dropping end-of-line bytes, and outputs structured data to `telemetry.csv`.
* **`telemetry.csv`**: Structured CSV file containing parsed metrics (`timestamp`, `callsign`, `vbat_v`, `obc_temp_c`, `uptime_s`, `reset_count`).
* **`status.py`**: Evaluation logic mapping telemetry values against operational limits (`OK`, `MARGINAL`, `OUT_OF_RANGE`, `NO_DATA`).
* **`limits.json`**: Operational limits with explicit source labels (`placeholder`).
* **`app.py`**: Streamlit web application providing data freshness indicators, severity-sorted health status tables, and time-series trend charts.
* **`test_status.py`**: Automated test suite for limit checking, boundary evaluation, NaN/corrupt input handling, and parser accuracy assertions.
* **`generate_test_data.py`**: Helper script to generate fault-injection datasets in `test_data/`.

---
## 🎯 Operating Thresholds (`limits.json`)

All operational boundaries are tagged strictly as **`placeholder`** pending official manufacturer documentation or long-term operational baselines:
* **Battery Voltage (`vbat_v`):** $3.70\text{ V} - 4.20\text{ V}$ (Nominal) | $3.20\text{ V} - 4.35\text{ V}$ (Outer Band)
* **OBC Temp (`obc_temp_c`):** $-10.0^\circ\text{C} - +45.0^\circ\text{C}$ (Nominal) | $-25.0^\circ\text{C} - +60.0^\circ\text{C}$ (Outer Band)
* **Uptime (`uptime_s`):** $0 - 31,536,000\text{ s}$ (Nominal)
* **Reset Count (`reset_count`):** $0 - 50$ (Nominal) | $0 - 200$ (Outer Band)

---

## 🚀 How to Run the Dashboard

1. **Make sure dependencies are installed using `requirements.txt`:**

  ```bash
  pip install -r requirements.txt
  ```

2. **Parse the raw telemetry log into CSV:**
  ```bash
  python3 telemetry-dashboard/parse_log.py
  ```

3. **Generate Fault-Injection Datasets**
  ```bash
  python3 telemetry-dashboard/generate_test_data.py
  ```

4. **Run Automated Tests:**
  ```bash
  pytest telemetry-dashboard/test_status.py -v   # 14 tests, including real-app tests via Streamlit AppTest
  ```
   
5. **Run dashboard**
  ```bash
  cd telemetry-dashboard/
  python3.11 -m streamlit run app.py
  ```

## 🔍 Accuracy Audit & Verification Report

* **Hand Decoding Audit (Frame at `hexdump_baseline.txt`):**
  * **Bytes `0x0020 - 0x0021` (`reset_count`):** Bytes `06 00` $\rightarrow 6$ (**VERIFIED** against raw bytes).
  * **Byte `0x002B` ($V_{bat}$):** Raw byte `0xCA` ($202_{10}$) $\rightarrow 202 \times 20\text{ mV} = 4040\text{ mV} = 4.04\text{ V}$ (**VERIFIED** against raw bytes; layout assumed).
  * **Bytes `0x0030 - 0x0033` (`uptime_s`):** Bytes `08 37 10 00` $\rightarrow 1,062,664\text{ s}$ ($\approx 12.3\text{ days}$) (**VERIFIED** against raw bytes).
  * **Byte `0x003A` (`obc_temp_c`):** Raw byte `0x00` $\rightarrow 0.0^\circ\text{C}$ (**UNVERIFIED - Likely zero-padding byte offset**).
  * **Bytes `0x0077 - 0x0087` (`callsign`):** `ROBUSTA-1U FX6FRB` (**VERIFIED** against raw bytes).

---

## 🐛 Bugs Found & Fixed

| Bug ID | Description | Root Cause | Fix Applied |
| :--- | :--- | :--- | :--- |
| **BUG-01** | Duplicate telemetry rows | Re-running decoder with frequency offsets produced duplicate frames | Added hash-set deduplication in `parse_log.py` |
| **BUG-02** | EOL Hex-Byte Dropping | Regex `r"^[0-9a-fA-F]{2}\s+"` required trailing whitespace, dropping the 16th byte on each hexdump line and causing field offsets to shift | Updated `parse_log.py` to split by line `:` and tokenize all 2-character hex pairs directly |
| **BUG-03** | Dashboard crash on corrupted CSV cells | Input CSV contained missing or non-numeric corrupted strings | Implemented `status.py` NaN/string validation returning `NO_DATA` |
| **BUG-04** | Test path & field key mismatches | `test_status.py` hardcoded relative paths and legacy keys (`vbat` vs `vbat_v`) | Updated `test_status.py` with `__file__`-relative resolution and updated metric keys |
| **BUG-05** | App crash on `unknown` timestamps | `pd.to_datetime()` crashed when parsing unformatted timestamp strings | Updated `app.py` with `errors='coerce'` and explicit `NaT` handling for data |freshness |

## 🧪 Fault-Injection Testing Results

When testing the health monitoring dashboard against the fault-injection datasets in `test_data/`, the application processes each scenario gracefully without crashing and renders the following status indicators on screen:

| Dataset File | Last Frame Time | Freshness State Displayed | Overall System Status Banner | Observed Dashboard Behavior & Notes |
| :--- | :--- | :--- | :--- | :--- |
| `telemetry.csv` | `UNKNOWN` | Timestamp unknown - freshness cannot be assessed | ⚠️ **NOMINAL - FRESHNESS UNKNOWN** | All parameters sit within nominal bands; timestamp missing/unformatted. |
| `corrupt_cells.csv` | `UNKNOWN` | Timestamp unknown - freshness cannot be assessed | ⚪ **NO DATA** | Contains non-numeric/corrupted metric values; status engine correctly reports `NO_DATA`. |
| `fault_marginal.csv` | `UNKNOWN` | Timestamp unknown - freshness cannot be assessed | ⚠️ **MARGINAL** | Battery voltage falls in the outer warning band ($3.50\text{ V}$). |
| `fault_out_of_range.csv` | `UNKNOWN` | Timestamp unknown - freshness cannot be assessed | 🚨 **OUT OF RANGE** | Battery voltage drops below the critical outer threshold ($2.50\text{ V}$). |
| `missing_column.csv` | `UNKNOWN` | Timestamp unknown - freshness cannot be assessed | ⚪ **NO DATA** | Missing required telemetry column; status evaluation engine correctly reports `NO_DATA`. |
| `single_row.csv` | `UNKNOWN` | Timestamp unknown - freshness cannot be assessed | ⚠️ **NOMINAL - FRESHNESS UNKNOWN** | Evaluates a single-frame beacon correctly with nominal parameters without requiring time-series history. |
| `fresh_timestamp.csv` | `2026-10-07 10:14:04` (fixed) | `STALE 🟠` | 🟢 **NOMINAL** | This committed file has a fixed past time, so it correctly shows STALE. FRESH is proven by `test_app_freshness_built_at_test_time`, which writes a file stamped 30 s ago (FRESH) and one stamped 30 min ago (STALE) at test time. |
| `empty.csv` | `N/A` | `N/A` | ⚠️ **CRITICAL ERROR** | Triggers "File is empty or invalid" warning banner via `st.stop()` without throwing unhandled exceptions. |

## ⚠️ Known Limitations

* **Data Scope:** Telemetry dataset contains frames from a single ground station pass (Observation #6357042).
* **Source Level:** All operational limits are placeholder estimates and require validation against the official CELESTA operator manual.
* **Green does not mean verified:** an OK status means 'inside the placeholder range'. In particular `obc_temp_c = 0.0` shows OK, but that byte is UNVERIFIED / SUSPECT (see Telemetry Layout Source above).
* **Health-monitoring data mismatch:** this dashboard's `limits.json` uses single-cell names and scales (`vbat_v`, 3.7-4.2 V). The simulated Session 17 data uses `batt_v` (two-cell, 7.4-8.15 V), so it cannot be loaded here without new limits.

## 📝 Self-Check Answers

### 1. Why does a health dashboard need a nominal range for each field, rather than just displaying the raw decoded number?
A raw number alone lacks operational context. Defining nominal ranges allows the system to flag values as **OK**, **MARGINAL**, or **OUT-OF-RANGE** automatically, enabling satellite operators to detect critical anomalies instantly during brief ground station passes without manual calculation.

### 2. What does the freshness indicator protect against that the summary table alone does not?
The freshness indicator protects against **stale data misinterpretation**. If ground contact is lost or telemetry fails to update, a summary table alone would continue displaying "OK" status from old data. The freshness indicator alerts operators exactly when the last frame was received.

### 3. If your dashboard is not run continuously, what does "trend over time" actually mean for the data you have right now, versus what it would mean for a spacecraft being tracked over weeks?
* **Current Data (Single Pass):** Displays short-term delta trends across consecutive frames during a 5-10 minute pass (e.g., transient battery voltage drop during radio transmission).
* **Multi-Week Tracking:** Displays long-term orbital trends, such as battery capacity degradation over hundreds of eclipse cycles or seasonal equilibrium shifts.


### 4. Why is hand decoding required over visual verification?
Visual charts can hide order-of-magnitude scaling errors (e.g., mV treated as V still draws a smooth line). Independent arithmetic from raw bytes is the only way to prove accuracy.
### 5. Why chart fails to show 1000x scaling error?
Scaling error maintains identical relative proportions and trend shapes, rendering the visual curve identical despite physically impossible values.
### 6. Why explicit NO DATA matters?
Zero battery voltage implies satellite total blackout, whereas NO DATA signifies telecommand/telemetry link unavailability. Confusing them misleads operator action.
### 7. Value of Fault Injection:
Fault injection proves that the system alerts operators reliably during emergencies and guarantees the dashboard never displays a "false green" state on corrupted inputs.
### 8. Placeholder Upgrade Requirements:
Upgrading remaining placeholders requires long-term observed baseline data from SatNOGS DB or manufacturer component datasheets.
