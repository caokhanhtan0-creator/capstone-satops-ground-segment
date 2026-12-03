# Session 17: Spacecraft Health Monitoring - Normal vs. Anomalous Telemetry

> **Disclaimer:** The datasets used in this report (`normal.csv`, `anomalous.csv`) are deterministically simulated data generated via `make_data.py` for training purposes and do not represent real operational spacecraft telemetry.

---

## 1. Characteristics of Normal Telemetry
- **5 Core Properties:** Orbital repetition (95 min period, 35 min eclipse), channel cross-correlation, slow seasonal trend, consistent noise amplitude, rigid counter/flag behavior.
- **Observed Ranges (`normal.csv`):**
  - `batt_v`: 7.57 V (eclipse trough) – 8.15 V (sunlight peak)
  - `solar_current_a`: 0.00 A (eclipse) – 0.94 A (sunlight peak)
  - `temp_panel_c`: -20.72°C – +46.17°C
  - `temp_battery_c`: +7.75°C – +18.52°C (lagging solar exposure wave)
  - `bus_current_a`: 0.317 A – 0.381 A (steady nominal baseline ~0.35 A with Gaussian noise)
  - `uptime_s`: Monotonically increasing from 0 s to 86,340 s (24-hour continuous stream)

---

## 2. Anomaly Signature Catalogue Summary
Anomalies in spacecraft telemetry generally manifest in a subset of distinct geometrical shapes. The catalogue below outlines their visual signatures, primary operational suspects, and the immediate first question an operator should investigate:

* **Spike / Glitch:**
  * **Visual Signature:** One or a few isolated telemetry samples jumping far outside their local moving average before instantly returning to normal baseline.
  * **Usual Suspects:** Single Event Upset (SEU), corrupted RF telemetry frame slipping past CRC, transient electrical noise, or a momentary sensor read error.
  * **First Question:** Does the spike appear across multiple telemetry channels simultaneously, and does it persist across more than one decoded frame?

* **Step Change:**
  * **Visual Signature:** Telemetry value abruptly shifts to a new static or dynamic baseline and remains at that offset.
  * **Usual Suspects:** Actuation of an onboard load, heater state change, operational mode transition, or a physical relay/connector state shift.
  * **First Question:** Was a command transmitted from the ground station or did an onboard mode transition execute at that exact timestamp?

* **Slow Drift:**
  * **Visual Signature:** A continuous, low-gradient movement away from the expected baseline, often remaining well inside hard limit bounds (`limits.json`).
  * **Usual Suspects:** Battery cell capacity degradation, thermal surface optical degradation, slow consumable leak, or attitude drift causing solar aspect angle change.
  * **First Question:** Does this drift correlate with an expected seasonal beta-angle shift or another subsystem channel moving in tandem?

* **Flatline / Stuck Value:**
  * **Visual Signature:** A channel that typically exhibits continuous Gaussian noise or orbital dynamics becomes completely constant.
  * **Usual Suspects:** Frozen sensor digital interface, flight software repeating a stale telemetry buffer, or a failed sensor outputting its last valid reading.
  * **Operational Warning:** Highly dangerous because the static value often resides comfortably inside nominal limits, avoiding automated limit alarms.

* **Change in Oscillation:**
  * **Visual Signature:** The amplitude of the orbital wave expands, shrinks, shifts phase relative to eclipse edges, or flattens out completely.
  * **Usual Suspects:** Solar panel array degradation, battery depth-of-discharge increase, or attitude control system detumbling failure altering sun exposure.
  * **First Question:** Is the battery terminal voltage recovering to full charge capability during the sunlit phase of the orbit?

* **Dropout / Unexpected Gap:**
  * **Visual Signature:** Complete absence of telemetry frames during a scheduled ground station pass window.
  * **Usual Suspects:** Transmitter power drop, uncommanded spacecraft reboot, severe pointing error, or local ground station receiver failure.
  * **First Question:** Did any other independent ground station or SatNOGS node receive the signal during the pass window?

* **Channel Disagreement:**
  * **Visual Signature:** Individually plausible channel values that logically contradict each other (e.g., solar panel current high while battery voltage drops during sunlight).
  * **Usual Suspects:** A single failed sensor in the monitoring chain or an actual failure within the power distribution bus.
  * **First Question:** Which of the two disagreeing channels is more likely compromised based on third-party telemetry correlation?

* **Counter or Flag Event:**
  * **Visual Signature:** `uptime_s` rolls back toward zero, `reset_count` increments, or `mode` shifts to `SAFE` without a ground command.
  * **Usual Suspects:** Watchdog timer reset, power-on reset due to bus brownout, software exception fault, or high-energy radiation event.
  * **Operational Importance:** Often the single most critical indicator on a dashboard, proving a major system event occurred even if analog signals recovered.

---

## 3. Ground Chain vs. Spacecraft Troubleshooting Workflow
Before classifying an anomaly as a spacecraft system fault, ground operators must systematically rule out errors in the ground decoding and receiving pipeline using a strict 4-step sequence:

1. **Step 1: Is the Data Real? (Data Integrity Verification)**
   * Verify raw frame synchronization markers, CRC/FCS checks, timestamp continuity, scale factors, and byte endianness. Check if independent ground stations decoded identical values during the same pass.
2. **Step 2: Is It the Sensor or the System? (Isolation Analysis)**
   * Inspect correlated adjacent channels. If only a single isolated channel shifted while surrounding physical indicators remain unaffected, suspect the sensor. If multiple independent channels shifted consistently, suspect a true spacecraft system fault.
3. **Step 3: What Changed? (Operational Context)**
   * Cross-reference the event timestamp against recent ground command logs, scheduled operational mode shifts, thermal eclipse entry/exit transitions, or ground station software updates.
4. **Step 4: How Urgent Is It? (Criticality Assessment)**
   * Categorize the fault severity: A stuck temperature sensor on an otherwise healthy bus can wait for subsequent pass analysis; a battery failing to charge during sunlit orbit demands immediate contingency procedures.

---

## 4. Anomaly Detection Mechanisms & Delay Problem
In operational practice, satellite anomalies are detected through several distinct mechanisms, each with specific strengths and blind spots:

* **Limit Alarms:**
  * *Mechanism:* Automated software checks flagging telemetry crossing fixed upper or lower boundaries (`limits.json`).
  * *Blind Spots:* Completely misses slow drifts inside boundaries, flatlines at healthy values, step changes staying within bounds, or changes in orbital wave amplitude.

* **Operator Review of Trends:**
  * *Mechanism:* Operations engineers visually inspecting time-series plots to spot subtle pattern breaks.
  * *Blind Spots:* Highly dependent on human vigilance, operator fatigue, and deep familiarity with nominal orbital dynamics.

* **Missing Expected Telemetry (Freshness Checks):**
  * *Mechanism:* Monitoring software flagging stale data or missing beacon packets during contact windows.
  * *Blind Spots:* Only provides notification that data is missing, offering no insight into root cause until telemetry dumps are executed.

* **Counters and Flags Monitoring:**
  * *Mechanism:* Dedicated monitoring of discrete channels (`reset_count`, `uptime_s`, `mode`).
  * *Blind Spots:* Only captures events designed to increment counters; misses analog degradation that does not trigger a system reset.

* **Cross-Checking Channels:**
  * *Mechanism:* Logical rules or operator checks verifying inter-channel consistency.
  * *Blind Spots:* Requires explicit logical configuration for every inter-channel relationship onboard.

* **The Delay Problem (Contact Window Latency):**
  * Due to limited pass durations in Low Earth Orbit (LEO), real-time contact is maintained for only minutes per orbit. Operators typically discover anomalies hours after they occur, inspecting the *aftermath*. This operational delay makes onboard stored (dump) telemetry and persistent event counters vital for reconstructing root cause timelines.

---

## 5. Blind Test Results & Verification (`anomalous.csv`)

### Part C: Blind Test Visual Observations (Recorded before opening `answer_key.csv`)

#### Pass 1 Disclosure (Seed 2026)
* **Status:** Initial blind pass performed during dataset baseline setup.
* **Disclosure:** Because `answer_key.csv` was already committed to the repository context, the observations for Seed 2026 cannot be independently verified as a strict blind test.

#### Pass 2: Re-run with a new seed (NOT blind)
**Status: not a blind test.** `make_data.py` injects the same event schedule (same times of day, channels and sizes) as Pass 1, which had already been seen in the old `answer_key.csv`. Changing the seed and the date only changes the noise. These readings therefore show that the plots can be read, not that anomalies can be found without prior knowledge. Pass 3 below is the only genuine blind result.

Steps taken:
1. Generated a fresh evaluation dataset using `make_data.py` with `seed = 25` and `timestamps = pd.date_range(start="2026-10-09 00:00:00", periods=num_samples, freq="1min")`.
2. Run `plot_data.py` to produce `plot_anomalous.png`.
3. Inspected `plot_anomalous.png` before opening the newly generated `answer_key.csv` (with the caveat above that the schedule was already known).
4. Recorded all observed patterns, timestamps, and channel anomalies into the table below.
5. Opened `answer_key.csv` to evaluate detection accuracy.

*The following observations were logged solely by visually inspecting `plot_anomalous.png`:*
| Observation ID | Estimated Timestamp (UTC) | Target Channel | Visual Pattern / Anomaly Shape | Observed Metric Value | Hypothesis / Suspected Cause |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **OBS-01** | 2026-10-09 02:00 | `bus_current_a` | Transient Spike / Single-frame glitch | Peak at ~1.54 A | Single-event transient or sensor noise |
| **OBS-02** | 2026-10-09 05:00 - 07:30 | `bus_current_a` | Persistent Step Change (2.5 hours) | Shifted from ~0.35 A up to ~0.50 A | Unplanned high-power subsystem activation |
| **OBS-03** | 2026-10-09 10:00 - 15:00 | `batt_v` | Slow Downward Drift | Cyclic trough dropped to ~7.36 V (data minimum 7.355 V) | Battery capacity degradation / thermal stress |
| **OBS-04** | 2026-10-09 15:50 - 18:10 | `temp_battery_c` | Flatline / Frozen Reading | Constant 14.2 °C | Thermal sensor telemetry frozen / telemetry bus lockup |
| **OBS-05** | 2026-10-09 19:10 | `uptime_s` | Sharp Counter Drop to Zero | Reset from >68,000 s down to 0 s | Unexpected OBC reboot / Watchdog reset |
| **OBS-06** | 2026-10-09 21:40 | `mode` / Analog channels | Nominal Analog Behavior | Clean curves across all analog signals | Commanded pass / Nominal state transition |

---

#### Pass 3 Rigorous Blind Verification (`make_blind.py` Stochastic Run)
To evaluate visual detection capabilities without prior bias:
1. Generated a stochastic evaluation dataset using `make_blind.py`.
2. Saved `anomalous_blind.csv` in `health-monitoring/` and strictly saved the ground truth key **outside the repository** (`~/answer_key_blind.csv`).
3. Rendered `plot_anomalous_blind.png` using `plot_data_blind.py`.
4. Conducted a strict blind visual inspection directly on `plot_anomalous_blind.png` **BEFORE** opening `~/answer_key_blind.csv`.
5. Documented all findings and cross-verified them against the external answer key.

*The following observations were logged solely by visually inspecting `plot_anomalous_blind.png`:*
### 1. OBS-01: Pulse Current Surge
- **Timestamp / Window:** $\approx \text{2026-10-12 01:00 UTC}$
- **Target Channel:** `bus_current_a`
- **Visual Pattern:** A single-frame positive current impulse spiking abruptly from the nominal baseline ($\sim 0.35\text{ A}$) to **$> 1.75\text{ A}$** before returning immediately to nominal.
- **Initial Diagnosis:** **Spike Anomaly**
- **Operational Impact:** Indicates a transient short-circuit, Single Event Latch-up (SEL), or sensor measurement corruption.

---

### 2. OBS-02: Sustained Baseline Step Change
- **Timestamp / Window:** $\approx \text{2026-10-12 04:00 UTC}$ to $\text{2026-10-12 06:00 UTC}$ ($\sim 2\text{ hours}$)
- **Target Channel:** `bus_current_a`
- **Visual Pattern:** Square-wave step-up shift where bus current jumps from $0.35\text{ A}$ to a sustained elevated level of **$\sim 0.60\text{ A}$**, before dropping sharply back to baseline.
- **Initial Diagnosis:** **Step Change Anomaly**
- **Operational Impact:** Uncommanded payload/heater activation or parasitic power load on the main power bus.

---

### 3. OBS-03: Cumulative Battery Voltage Decay
- **Timestamp / Window:** $\approx \text{2026-10-12 08:00 UTC}$ to $\text{2026-10-12 12:00 UTC}$ ($\sim 4\text{ hours}$)
- **Target Channel:** `batt_v`
- **Visual Pattern:** Progressive downward degradation across multiple orbital cycles. Peak and trough voltages decay systematically, reaching an abnormal trough minimum of **$\approx 7.05\text{ V}$** (breaching the nominal $7.50\text{ V}$ trough boundary).
- **Initial Diagnosis:** **Slow Drift Anomaly**
- **Operational Impact:** Progressive battery capacity depletion, solar array degradation, or EPS charging path fault.

---

### 4. OBS-04: Static Sensor Telemetry Flatline
- **Timestamp / Window:** $\approx \text{2026-10-12 13:00 UTC}$ to $\text{2026-10-12 15:30 UTC}$ ($\sim 2.5\text{ hours}$)
- **Target Channel:** `temp_battery_c`
- **Visual Pattern:** Complete cessation of normal orbital thermal oscillations ($+8^\circ\text{C}$ to $+18^\circ\text{C}$). The signal freezes into a static, horizontal line fixed at **$\approx 16.5^\circ\text{C}$**.
- **Initial Diagnosis:** **Flatline Anomaly**
- **Operational Impact:** ADC conversion freeze, sensor telemetry lockup, or I2C bus hangup.

---

### 5. OBS-05: Uncommanded Counter Rollback & Reset
- **Timestamp / Window:** $\approx \text{2026-10-12 16:00 UTC}$
- **Target Channel:** `uptime_s` (correlated with `reset_count` & `mode`)
- **Visual Pattern:** Continuous linear counter ramping ($\sim 57,000\text{ s}$) abruptly drops vertically to **$0\text{ s}$**, followed immediately by monotonic linear accumulation.
- **Initial Diagnosis:** **Reset Event**
- **Operational Impact:** On-Board Computer (OBC) watchdog reset, power interruption reboot, or Safe Mode transition.

---

## Pass 3 Results: Blind Readings vs Answer Key

Key file: `~/answer_key_blind.csv` (kept outside the repository, opened only after the readings above were written). Timing offsets are blind reading minus key; a reading counts as a detection when the channel, shape and approximate window agree.

| Event | Channel / shape (key) | Key window (UTC) | Blind reading | Start offset | End offset | Detected? |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: |
| **EV-01** | `bus_current_a` spike | `01:00` | `~01:00`, >1.75 A (true peak 2.10 A) | 0 | n/a | Yes |
| **EV-02** | `bus_current_a` step change | `04:00 - 05:56` | `~04:00 - 06:00`, ~0.60 A (true mean 0.585 A) | 0 | +4 min | Yes |
| **EV-03** | `batt_v` slow drift | `07:00 - 11:53` | `~08:00 - 12:00`, trough ~7.05 V (true 7.03 V) | +1 h | +7 min | Yes (start late: the early drift is hard to see) |
| **EV-04** | `temp_battery_c` flatline | `13:00 - 15:00` | `~13:00 - 15:30`, ~16.5 C (true 16.67 C) | 0 | +30 min | Yes |
| **EV-05** | `uptime_s, reset_count, mode` reset | `16:00 - 16:30` | `~16:00`, counter to 0 | 0 | not read | Yes |
| **EV-06** | `mode` commanded change (not an anomaly) | `19:00 - 19:30` | **Not examined.** The `mode` channel was not plotted or described in the readings. | n/a | n/a | Not assessed |

### Pass 3 Score

| Metric | Value | Interpretation |
| :--- | :---: | :--- |
| **Real anomalies detected** | **5 of 5** | All five were found by channel and shape. |
| **Missed (FN)** | **0** | |
| **False alarms (FP)** | **0** | Nothing was reported that is not in the key. |
| **Benign event** | **not assessed** | EV-06 was never looked at, so it is not counted as a true negative. Recognising a commanded change as harmless needs the `mode` channel and the command log. |
| **Timing accuracy** | within ~1 h | Worst case: EV-03 start (+1 h). Drift and flatline end times are the least precise. |

Limitation of this test: `make_blind.py` (version used for this data) always placed the events in the same order and started each on a whole hour, so the type order was predictable. The current `make_blind.py` shuffles the order, uses random minutes and accepts `--seed`; `anomalous_blind.csv` was produced by the earlier version and is kept as the dataset these readings refer to.

---

### Part E: Dashboard Performance Analysis

#### 1. What My Current Dashboard Actually Does (Real Limitations)
Evaluating the injected anomalies in `anomalous_blind.csv` (Pass 3 data: spike 2.10 A, drift trough 7.03 V, flatline 16.7 C) strictly against the existing `telemetry-dashboard/limits.json` and `status.py`:

| Event ID | Event Type | Target Field | Flagged by Current Dashboard? | Reason / Failure Mode |
| :---: | :--- | :--- | :---: | :--- |
| **EV-01** | Spike | `bus_current_a` | ❌ **MISSED** | `bus_current_a` is not defined in `limits.json`. |
| **EV-02** | Step Change | `bus_current_a` | ❌ **MISSED** | `bus_current_a` is not defined in `limits.json`. |
| **EV-03** | Slow Drift | `batt_v` | ❌ **MISSED** | **Name & Scale Mismatch:** `limits.json` expects `vbat_v` (single-cell scale, $3.70 - 4.20\text{ V}$), whereas simulated telemetry uses `batt_v` (two-cell pack scale, $7.40 - 8.15\text{ V}$). `status.py` returns `NO_DATA` for missing field keys. If renamed without rescaling, every sample would incorrectly alarm as `OUT_OF_RANGE`. The true trough reaches $7.030\text{ V}$. |
| **EV-04** | Flatline | `temp_battery_c` | ❌ **MISSED** | Static scalar range checks cannot detect frozen values ($16.7^\circ\text{C}$). The dashboard lacks rolling variance or rate-of-change evaluation algorithms. |
| **EV-05** | Reset Event | `uptime_s, mode` | ❌ **MISSED** | `reset_count = 1` sits inside the nominal range ($0 - 50$). Decreasing `uptime_s` counter rollbacks and `mode` state transitions are not evaluated by `status.py`. |

> **Key Operational Takeaway:** With the dashboard exactly as it currently exists in the repository, **0 out of 5 real anomalies** trigger a RED alarm. This gap proves the fundamental limitation of basic static range checking and establishes the direct operational requirement for **Session 18** (Automated Anomaly Detection algorithms).

---

#### 2. Theoretical Capability If Limits Were Added for Missing Fields
If range limits matching `normal.csv` baselines were added to `limits.json` for `bus_current_a` ($0.317\text{ A} - 0.381\text{ A}$) and `batt_v` (minimum $7.57\text{ V}$ measured from `normal.csv`):

| Event ID | Event Type | Target Field | Theoretical Result | Limitation Analysis |
| :---: | :--- | :--- | :---: | :--- |
| **EV-01** | Spike | `bus_current_a` | ✅ **CAUGHT** | Peak current $2.10\text{ A} > 0.381\text{ A}$ upper limit. |
| **EV-02** | Step Change | `bus_current_a` | ✅ **CAUGHT** | Mean current $0.59\text{ A} > 0.381\text{ A}$ upper limit. |
| **EV-03** | Slow Drift | `batt_v` | ✅ **CAUGHT (LATE)** | Flagged late when trough ($7.030\text{ V}$) breaches the $7.57\text{ V}$ baseline limit measured from `normal.csv`. Missed during early drift phase. |
| **EV-04** | Flatline | `temp_battery_c` | ❌ **STILL MISSED** | Static frozen value of $16.7^\circ\text{C}$ remains strictly inside the nominal thermal window ($7.75^\circ\text{C} - 18.52^\circ\text{C}$). |
| **EV-05** | Reset Event | `uptime_s, mode` | ❌ **STILL MISSED** | Counter rollbacks and mode flags cannot be caught by scalar min/max rules. |

---

## 6. Limitations of Single-Pass Beacon Data
Single-pass telemetry (10–15 minutes contact window) cannot reveal full orbital wave repetitions, long-term battery degradation trends, or periodic reset cycles. Only local noise amplitude, immediate inter-channel consistency, and instant flags can be validated during a single ground station pass.

---

## 7. Self-Check Answers
### Q1: Battery Voltage Drift (0.2 V Drop Over a Day Within Nominal Limits)
* **Which Detection Mechanisms Catch / Miss It:**
  * **Catches It:** **Operator review of trends** (analyzing time-series plots) and **Automation** (trend rate-of-change $\Delta V/\Delta t$ and statistical windowing rules introduced in Session 18).
  * **Misses It:** **Static limit alarms**, because the 0.2 V drop remains entirely within the defined nominal upper and lower limits.

* **Verification Steps to Confirm if it is a Real Spacecraft Anomaly:**
  1. **Cross-Check Power Inputs & Loads:** Compare the trend with solar panel output current (`solar_current_a`) and bus consumption current (`bus_current_a`) to determine if the drop is caused by insufficient solar charging or elevated power loads.
  2. **Eclipse Duration:** Check the orbit prediction model to verify whether eclipse periods have lengthened due to seasonal beta angle shifts.
  3. **Thermal Correlation:** Examine battery temperature (`temp_battery_c`), as lower temperatures can reduce terminal voltage.
  4. **Ground vs. Sensor Check:** Determine whether this reflects actual battery capacity degradation or merely a sensor calibration drift by evaluating discharge curves during eclipse.

---

### Q2: Temperature Channel Flatline at a Healthy Value
* **Why it is More Dangerous than a Spike:**
  * A **spike** (glitch) typically crosses range boundaries, triggering automated limit alarms, or is easily filtered out during processing.
  * A **flatline** (stuck value) at a plausible number remains completely **invisible** to range-based limit alarms. Even though the health dashboard displays a green status, the actual component might be overheating or undergoing thermal stress while reporting a stale, frozen buffer reading.

* **First Action:**
  1. Inspect adjacent temperature sensors on the same board or structure to check if they are showing normal thermal variations.
  2. Check flight software health flags and telemetry status logs to confirm whether the sensor telemetry loop has frozen or is repeatedly transmitting stale buffer values.

---

### Q3: Uptime Drops (40,000s -> 150s) & Reset Count Increments with Normal Analog Values
* **Is this an Anomaly?** **YES**, this is a critical system anomaly classified as a *Counter / Flag Event*.

* **What Happened:** The spacecraft experienced an unexpected **reset/reboot event** (e.g., watchdog timer reset, brownout reset from a momentary voltage drop, software crash, or a radiation-induced Single Event Upset).

* **Additional Channels / Indicators to Check:**
  1. **Mode Flag:** Verify if the spacecraft entered a recovery or survival state (`SAFE` mode).
  2. **Stored Telemetry / Onboard Dump:** Analyze onboard recorded telemetry leading up to the `uptime` drop to check for voltage dips or over-current spikes.
  3. **Command Counter:** Cross-reference command history logs to confirm that no reset command was intentionally transmitted from the ground station.

---

### Q4: Verification Steps Before Reporting a Spacecraft Anomaly (Decoded Pass)
Follow the 4-step ground chain verification order to rule out ground station errors before declaring a spacecraft fault:

1. **Step 1: Check Data Integrity (Frame & Raw Hex):** Validate frame sync markers, CRC/FCS integrity, and confirm there are no missing bytes, frame offset slips, or bit errors in the raw RF recording.
2. **Step 2: Check Decode Parameters:** Verify the ground software parser settings, ensuring the correct scaling factors, linear conversions, and endianness (byte order) were applied.
3. **Step 3: Check Timestamps & Duplicates:** Ensure the dataset does not contain duplicate frames, out-of-order records, or ground station clock timestamp errors.
4. **Step 4: Cross-Check with External Stations / Community:** Compare the pass data with recordings from independent SatNOGS stations or partner ground networks tracking the same pass. If independent stations reflect the same anomaly, escalate it as a confirmed spacecraft fault.