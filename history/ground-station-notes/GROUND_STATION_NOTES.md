# Ground Station Operations Notes - Hanoi Station

## 1. Ground Station Architecture Summary
* **Receive Path:** Signals captured by the directional/omnidirectional antenna pass through a Low-Noise Amplifier (LNA) and Band-Pass Filter (BPF) at the front-end to maximize Signal-to-Noise Ratio (SNR). The RF signal travels through a low-loss feed line to a Software Defined Radio (RTL-SDR v4) for quadrature downconversion and digital demodulation.
* **Transmit Path:** Transmit chain modulates ground commands into RF signals, which are amplified by a High-Power Amplifier (HPA) before reaching the transmit antenna. Precise duplexers or transmit/receive switches provide isolation to prevent receiver burnout during telecommand uplink.
* **Control & Support Infrastructure:** An Az-El antenna rotator system dynamically tracks passing spacecraft using computer-controlled driver boards. System synchronization relies on high-precision Network Time Protocol (NTP) servers to ensure exact time-tagging for Doppler compensation and pass prediction.
* **Local Setup Specification:** Single-channel, receive-only ground segment using an RTL-SDR receiver coupled with a calibrated V-dipole antenna, integrated with Gpredict for orbital propagation and SatDump for automatic signal decoding.

---

## 2. Pass Prediction & Orbital Mechanics
* **Prediction Pipeline:** Orbital pass prediction ingests updated Two-Line Element (TLE) sets into an SGP4 orbit propagator. The system calculates time-series topocentric coordinates including Azimuth (Az), Elevation (El), Slant Range ($d$), and Doppler shift relative to the Hanoi station coordinates ($21.0285^\circ\text{N}, 105.8542^\circ\text{E}$).
* **Operational Terminology:** 
  * **AOS (Acquisition of Signal):** Timestamp when spacecraft rises above the local elevation mask.
  * **LOS (Loss of Signal):** Timestamp when spacecraft drops below the elevation mask.
  * **TCA (Time of Closest Approach):** Instant of maximum elevation and shortest slant range.
  * **Max El:** Peak elevation angle achieved during a pass.
  * **Elevation Mask:** Set to a **$5^\circ$ cut-off angle** for operational pass analysis to maximize total contact window duration while maintaining an acceptable link margin.

---

## 3. Contact Scheduling & Priority Management
* **Data Volume Capacity:** Theoretical daily throughput equals the product of downlink data rate ($R_b$) and total cumulative contact time ($T_{\text{contact}}$). Real recovery efficiency is lower due to synchronization headers, protocol overhead, and link degradation at low elevations.
* **Unified Priority Rule:** When scheduling conflicting passes for a single-antenna station, operational priority is evaluated strictly in the following hierarchical order:
  1. **Anomalous / Safe-Mode Spacecraft:** Critical emergency telemetry recovery and command override.
  2. **Buffer Overflow Hazard:** Spacecraft with onboard memory utilization $\ge 90\%$.
  3. **Time-Critical Command Uplinks:** Scheduled orbit maneuver executions or payload configurations.
  4. **High Maximum Elevation (Max El):** Higher elevation pass preferred due to lower slant range and superior Link Margin.

---

## 4. Antenna Control & Pointing Dynamics
* **Beamwidth vs. Antenna Gain:** High-gain directional antennas (e.g., S-band parabolic dishes) concentrate RF energy into a narrow beam, governed by Half-Power Beamwidth ($\text{HPBW} \approx 70 \times \frac{\lambda}{D}$). A pointing error equal to half the beamwidth ($\frac{\text{HPBW}}{2}$) incurs an immediate 3 dB penalty (50% signal power loss).
* **Rotator Control Issues:** Azimuth-Elevation rotators suffer from the "keyhole problem" at zenith ($90^\circ$ elevation), where infinite azimuth speed is theoretically required to track a directly overhead pass.
* **Tracking Modes:** Open-loop program tracking drives rotators purely on SGP4 orbital propagation, whereas closed-loop autotrack actively senses RF monopulse/signal peak metrics to maintain beam alignment despite TLE age or mechanical drift.

---

## 5. Measured Data & Operations Analysis (Hanoi Station)

### Part A: Single Pass Detail (Target: NOAA 19 @ ~850 km LEO Orbit)
* **Station Location:** Hanoi, Vietnam ($21.0285^\circ\text{N}, 105.8542^\circ\text{E}$)
* **Target Satellite:** NOAA 19 (NORAD 33591, ~850 km LEO)
* **Frequency:** 137.10 MHz (APT Transmitter)
* **Selected Pass:** 2026/10/08 Pass 4 (Peak Pass of the day)
* **AOS Time / Azimuth:** `2026-10-08 15:48:59 UTC` | Azimuth: $184.99^\circ$ (S) | Slant Range: $\approx 2,785\text{ km}$ ($5^\circ$ El)
* **TCA Time / Max El:** `2026-10-08 15:56:31 UTC` | Max El: $36.73^\circ$ | Slant Range: $\approx 1,280\text{ km}$
* **LOS Time / Azimuth:** `2026-10-08 16:04:02 UTC` | Azimuth: $334.67^\circ$ (NNW) | Slant Range: $\approx 2,785\text{ km}$ ($5^\circ$ El)
* **Pass Duration:** $15\text{ minutes } 03\text{ seconds}$ ($903\text{ seconds}$)
* **FSPL Analysis (@ 137.10 MHz):**
  $$\text{FSPL}_{\text{TCA}} (1,280\text{ km}) = 32.45 + 20\log_{10}(1280) + 20\log_{10}(137.10) = \mathbf{137.35\text{ dB}}$$
  $$\text{FSPL}_{5^\circ} (2,785\text{ km}) = 32.45 + 20\log_{10}(2785) + 20\log_{10}(137.10) = \mathbf{144.09\text{ dB}}$$
  $$\Delta \text{FSPL} = 144.09 - 137.35 = \mathbf{6.74\text{ dB}}$$
*(Signal at $5^\circ$ horizon is $6.74\text{ dB}$ weaker than at peak TCA).*

---

### Part B: Daily Contact Totals & Recovery Capacity (2026-10-08 Window)
* **24-Hour Pass List (NOAA 19 over Hanoi, 5° Elevation Mask):**
  * **Pass 1:** 02:53:36 UTC | Duration: $870\text{ s}$ ($14\text{m } 30\text{s}$) | Max El: $26.94^\circ$
  * **Pass 2:** 04:34:10 UTC | Duration: $849\text{ s}$ ($14\text{m } 09\text{s}$) | Max El: $24.80^\circ$
  * **Pass 3:** 14:09:34 UTC | Duration: $801\text{ s}$ ($13\text{m } 21\text{s}$) | Max El: $18.34^\circ$
  * **Pass 4:** 15:48:59 UTC | Duration: $903\text{ s}$ ($15\text{m } 03\text{s}$) | Max El: $36.73^\circ$
* **Total Daily Contact Time:** $3,423\text{ seconds}$ ($\approx 57.05\text{ minutes}$)
* **Maximum Daily Bytes Ceiling (Hypothetical 9,600 bps CubeSat link):**
  $$\text{Cap} = \frac{9600\text{ bps} \times 3423\text{ s}}{8} = \mathbf{4,107,600\text{ Bytes}} \approx \mathbf{3.92\text{ MB/day}}$$
  *(Note: NOAA 19 APT is an analog image transmission; this throughput figure represents a hypothetical 9,600 bps digital downlink operating over the same contact duration).*

---

### Part C: Contact Conflict Decision Matrix
* **Conflict Scenario:** At `15:49 UTC`, NOAA 19 (Max El $36.73^\circ$, Nominal payload) overlaps with a secondary telemetry CubeSat B (Max El $19.50^\circ$, Onboard Solid-State Memory at $92\%$ overflow threshold).
* **Applied Priority Rule:** **Buffer Overflow Hazard (Priority Level 2)** overrides High Max Elevation (Priority Level 4).
* **Execution Strategy:** Track CubeSat B to execute an emergency memory dump and prevent permanent frame dropping.
* **Opportunity Cost:** Sacrificed $15\text{ minutes}$ of NOAA 19 APT imagery pass ($\approx 1.08\text{ MB}$ potential downlink on a hypothetical 9,600 bps stream) to guarantee zero data loss on CubeSat B.

---

### Part D: Design Thinking - Polar LEO Constellation Strategy
Because NOAA 19 is in a Sun-Synchronous Polar Orbit, a single mid-latitude ground station in Hanoi ($21.02^\circ\text{N}$) experiences coverage gaps of up to $10\text{ hours}$ between morning and evening pass clusters due to Earth rotation. To operate a constellation reliably, ground segment architecture must incorporate high-latitude polar ground stations (e.g., Svalbard $78^\circ\text{N}$). Polar stations intersect all orbital planes on every revolution, providing up to 12–14 contact passes per satellite daily, significantly reducing the risk of onboard buffer saturation.

---

## 6. Self-Check Answers

### Q1: Path Loss Comparison (5° Elevation vs. Overhead Zenith)
* **Simplified Rule-of-Thumb Premise:**
  If assuming a simplified 2.5x distance ratio ($2,000\text{ km}$ vs $800\text{ km}$), power scales by $2.5^2 = 6.25$, yielding $\approx \mathbf{7.96\text{ dB}}$ path loss difference.
* **Exact Geometric Calculation (800 km Orbit, $R_E = 6,371\text{ km}$):**
  Accounting for Earth curvature, the true slant range at $5^\circ$ elevation is calculated as:
  $$d = \sqrt{R_E^2 \sin^2\epsilon + 2 R_E h + h^2} - R_E \sin\epsilon \approx \mathbf{2,785\text{ km}}$$
  * **FSPL at Zenith ($800\text{ km}$ @ $137\text{ MHz}$):** $133.24\text{ dB}$
  * **FSPL at $5^\circ$ Elevation ($2,785\text{ km}$ @ $137\text{ MHz}$):** $144.08\text{ dB}$
  * **True Path Loss Difference:** $\Delta \text{FSPL} = 144.08 - 133.24 = \mathbf{10.84\text{ dB}}$
* **Conclusion:** The signal at $5^\circ$ horizon elevation is physically **~11 dB weaker** (roughly 12 times less power) than when directly overhead, requiring high low-noise amplifier gain and optimal link margin.

---

### Q2: Tracking Requirements (Dipole vs. 1m S-Band Dish) & Pointing Offset Cost
* **Omnidirectional Dipole:** Broad radiation pattern covers nearly the entire hemisphere with minimal gain ($0-2.15\text{ dBi}$), requiring zero mechanical tracking.
* **1m Parabolic Dish (2.2 GHz S-Band, $\lambda \approx 0.136\text{ m}$):** Focuses energy into an extremely narrow beam:
  $$\text{HPBW} \approx 70 \times \frac{0.136}{1.0} \approx \mathbf{9.52^\circ}$$
* **Off-Pointing Cost ($\frac{\text{HPBW}}{2} \approx 4.76^\circ$):** Being off-center by half beamwidth causes an immediate **3 dB power drop** (50% signal loss), risking receiver lock loss.

---

### Q3: Data Downlink Recovery & Multi-Station Capacity Analysis
* **Generated Data:** $3\text{ MB/day} = 3,145,728\text{ Bytes}$
* **Station Capacity (20 min contact @ 9,600 bps):**
  $$\text{Max Bytes Ceiling} = \frac{9600 \times 1200}{8} = \mathbf{1,440,000\text{ Bytes}} \approx \mathbf{1.37\text{ MB/day}}$$
* **Assessment:** **No.** Theoretical maximum recovery is $1.37\text{ MB/day}$, leaving $1.63\text{ MB/day}$ uncollected, leading to buffer overflow.
* **Required Network Capacity:** Total contact time needed = $\frac{3,145,728 \times 8}{9600} = \mathbf{2,621.44\text{ s}} \approx \mathbf{43.7\text{ minutes/day}}$. The mission must deploy at least 2 to 3 geographically distributed ground stations or utilize commercial GSaaS networks.

---

### Q4: Conflict Resolution Priority Rules & Exception Cases
* **Primary Scheduling Rule:** Default priority assigned to higher Maximum Elevation (Max El) passes due to shorter slant ranges and superior link margins.
* **Unified Exception Hierarchy:** Override Max El priority ONLY under:
  1. Critical spacecraft anomaly response (Safe-mode / Power emergency).
  2. Imminent onboard buffer overflow ($\ge 90\%$ capacity).
  3. Time-critical telecommand upload schedules.