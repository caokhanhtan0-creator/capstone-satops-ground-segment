# Session 18: Automated Anomaly Detection - Implementation Notes & Report

> **Disclaimer:** The telemetry datasets (`normal.csv`, `anomalous.csv`) used in this report are simulated data generated via `make_data.py` (Seed 25, timestamps = pd.date_range(start="2026-10-09 00:00:00", periods=num_samples, freq="1min")) for educational and testing purposes.

---

## 1. Detection Methods Used & Operational Purpose
To overcome the blind spots of static range checking identified in Session 17, five detection mechanisms plus input validation were implemented in `health_check.py`:

- **Large Residual / Immediate Spike (`large_residual`):** Evaluates single-sample extreme deviations ($Z > 10.0$) against learned orbital residual profiles to capture transient spikes instantly.
- **Persistent Residual Z-Score (`residual_zscore`):** Subtracts the learned 95-minute orbital profile from raw channel values to isolate residual noise ($\sigma_{\text{residual}}$). Flags values where $\vert{}z\vert{} > 3.5$ for $N=3$ consecutive samples.
- **Flatline Check (`flatline` / Variation Limit):** Computes the rolling standard deviation over a sliding window. Flags channels where variation drops near zero, revealing frozen sensors or stale software telemetry buffers (with customized tight thresholds for low-noise channels like `bus_current_a`).
- **Counter Rules (`counter_rule`):** Evaluates any change in `reset_count` (both increases and decreases) and checks that `uptime_s` advances consistently with elapsed time calculated from timestamps within a 5-second tolerance.
- **Flag Rules (`flag_rule`):** Evaluates mode values against an allowed whitelist (`['NOMINAL', 'COMMANDED_PASS', 'SAFE']`), flagging any unrecognized mode.
- **Input Validation / Missing Data:** Validates datasets and explicitly returns `NO_DATA` when inputs are empty, missing required columns, contain unparseable timestamps, are not in chronological order, contain duplicate timestamps, or store numerical columns as text.

---

## 2. Baseline Profiling Analysis (`baseline.py`)
Comparing global standard deviation ($\sigma_{\text{global}}$) against residual standard deviation ($\sigma_{\text{residual}}$) obtained from `normal.csv`:

| Channel Name | Global Std ($\sigma_{\text{global}}$) | Residual Std ($\sigma_{\text{residual}}$) | Variance Reduction Ratio ($\sigma_{\text{global}} / \sigma_{\text{residual}}$) |
| :--- | :---: | :---: | :---: |
| `batt_v` | 0.1510 V | 0.0200 V | **7.56x** |
| `solar_current_a` | 0.3517 A | 0.0125 A | **28.23x** |
| `temp_panel_c` | 24.4084°C | 0.5046°C | **48.38x** |
| `temp_battery_c` | 3.2801°C | 0.1918°C | **17.10x** |
| `bus_current_a` | 0.0100 A | 0.0097 A | **1.03x** |

### Key Insight (Section 5.4 Lesson):
For channels with strong orbital periodic dynamics (`batt_v`, `solar_current_a`, `temp_panel_c`, `temp_battery_c`), global standard deviation includes the massive sinusoidal orbital swing. By subtracting the 95-minute mean orbit profile, the residual standard deviation drops significantly down to the true Gaussian sensor noise level. For unmodulated channels like `bus_current_a`, global and residual std remain nearly identical (measured in Amps).

---

## 3. Empirical Results on `anomalous.csv`

To validate the effectiveness and responsiveness of the automated health monitoring rules, `health_check.py` and `evaluate.py` were executed against the simulated telemetry dataset (`anomalous.csv`). 

### Summary Performance Table

| Event ID | Event Type | Target Channel | True Start Time | First Detection Time | Caught? | Primary Detecting Check / Rule | Detection Latency & Operational Notes |
| :---: | :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| **EV-01** | Spike | `bus_current_a` | `2026-10-09 02:00:00` | `2026-10-09 02:00:00` | **CAUGHT** | `large_residual` (High-Z) | **0 min** (Instantaneous spike) |
| **EV-02** | Step Change | `bus_current_a` | `2026-10-09 05:00:00` | `2026-10-09 05:00:00` | **CAUGHT** | `large_residual` (High-Z) | **0 min** (Captured immediately at onset) |
| **EV-03** | Slow Drift | `batt_v` | `2026-10-09 10:00:00` | `2026-10-09 11:15:00` | **CAUGHT** | `residual_zscore` (Persistence $N=3$) | **75 min** (Accumulated residual breach) |
| **EV-04** | Flatline | `temp_battery_c` | `2026-10-09 15:50:00` | `2026-10-09 15:50:00` | **CAUGHT** | `flatline` / `large_residual` | **0 min** (Caught initially via offset profile, rolling std confirms freeze) |
| **EV-05** | Reset & Mode Shift | `uptime_s`, `mode` | `2026-10-09 19:10:00` | `2026-10-09 19:10:00` | **CAUGHT** | `counter_rule` / `flag_rule` | **0 min** (Instantaneous uptime drop & SAFE mode entry) |
| **EV-06** | Commanded Change | `mode` | `2026-10-09 21:40:00` | `N/A` | **CORRECTLY IGNORED** | N/A | **Decoy Event:** Bypassed successfully (0 false alarms on maintenance pass) |

- **Total Generated Flags:** 654 (updated to include accurate tracking of `reset_count` increases).
- **False Alarms (Outside Event Windows):** **0**

---

## 4. Generalization Test on Hold-Out Datasets (Seeds 26, 27, 28, 31, 777)

To ensure that the automated monitoring checks and thresholds are robust and not overfitted to a single static dataset, `health_check.py` was evaluated against independently generated hold-out streams (`--seed 26`, `27`, `28`, `31`, `777`) and multiple `--shift` values. 

### Generalization Performance Summary
- **0 False Alarms:** Evaluated clean normal hold-out datasets yielding 0 flags.
- **100% Detection Rate:** All injected events across hold-out streams were successfully intercepted (with drift latencies ranging between 63–88 minutes across the tested seeds).
- **Stable Thresholds:** Empirical Z-score thresholds generalized effectively without requiring re-tuning.

---

## 5. Work Limitations & Real-World Realities

1. **Simulated Gaussian Noise vs. Spaceflight Realities:** Simulated noise in `normal.csv` is perfectly Gaussian. Operational RF telemetry suffers from non-Gaussian noise, ionospheric fading, and missing packet bursts.
2. **Phase Alignment & Gap Resilience:** Orbital phase calculation relies on timestamp elapsed intervals anchored to the first `eclipse_predicted` 0->1 transition, providing resilience against row cuts, deleted rows, and gaps up to 30 minutes. The pipeline depends on a valid `eclipse_predicted` column and returns `NO_DATA` without one.
3. **Known Edge Cases Handled:** Unsorted datasets, duplicate timestamps, text-stored numerical columns, and internal NaN blocks are safely intercepted and reported as `NO_DATA` rather than crashing.

---

## 6. Self-Check Answers

### Q1: False Alarms for a 3-Sigma Detector (1 Sample/Min)
- **Expected False Alarms:** For standard Gaussian noise, $P(\vert{}z\vert{} > 3) = 0.0027$. At 1 sample/minute (1440 samples/day), the expected rate is:
  $$\text{False Alarms/Day} = 1440 \times 0.0027 \approx \mathbf{3.89 \text{ alarms/day/channel}}$$

- **Two Quieter Adjustments:**
  1. Add **Persistence** ($N=3$ consecutive samples).
  2. Evaluate Z-scores on **Residuals** rather than raw channel values.

### Q2: Why Global Z-Score is Slow to Catch Voltage Drift
- **The Problem:** Battery voltage exhibits a large natural orbital swing, giving a large global standard deviation. A slow voltage drift is masked by this sinusoidal variation until it breaches extreme bounds.
- **The Solution:** Subtract the 95-minute learned **Orbit Profile** to calculate the **Residual**. Evaluating Z-score on the residual flags the drift much earlier.

### Q3: Frozen Temperature Sensor Detection
- **Caught By:** **Variation Limit Check / Flatline Check** (`flatline` via Rolling Standard Deviation). When a sensor freezes, its rolling variance drops to zero, triggering an immediate alarm.
- **Missed By:** **Static Range Checks** if the frozen value sits comfortably inside nominal operating limits.

### Q4: Battery Residual Drift Rate & Operations Decision
- **Time to Limit Calculation:**
  $$\text{Time to Limit} = \frac{\text{Current Margin}}{\text{Drift Rate}} = \frac{0.25\text{ V}}{0.04\text{ V/hour}} = \mathbf{6.25 \text{ hours}}$$
- **Operations Decision:** The Flight Director uses this 6.25-hour window to schedule emergency commanding during the next ground station pass.