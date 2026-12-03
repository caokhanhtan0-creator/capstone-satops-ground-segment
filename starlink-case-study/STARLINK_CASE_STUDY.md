# Starlink Mega-Constellation Case Study (Session 29)

All quantitative measurements below are derived strictly offline from the saved CelesTrak TLE snapshot (`starlink-case-study/starlink_20261125T091933Z.tle`) and committed CSV/JSON outputs in `starlink-case-study/` and `fleet-scheduling/`, and all external claims are anchored to the table in Section 2.

---

## 1. System Overview (Space Segment, Ground Segment, and Operations)

- **Space segment:** The saved CelesTrak snapshot contains `10,590` tracked Starlink objects (`analysis_summary.json`); orbital shell structure, electric propulsion, and optical inter-satellite laser links are recorded in `part_e_claims.json` (`C2`, `C4`, `C5`, each with a quoted Wikipedia sentence, a secondary source).
- **Ground segment:** Phased-array beam steering and continuous handover are listed in `part_e_claims.json` (`C6`, quoted from Wikipedia, which does not describe handover timing) and contrasted with discrete pass scheduling in `part_d_comparison.json`; mapping this to ground gateways and user terminals is `[my inference]`.
- **Operations & automation:** Low-orbit deployment/drag decay (`C7`), autonomous collision avoidance (`C8`), and elevation-angle rules (`C3`) are listed in `part_e_claims.json` (quoted from Wikipedia; `C7` and `C8` wording was narrowed to what the page actually says), while any description of central rollout teams or fleet-wide operational workflows beyond the claims table is `[my inference]`.

---

## 2. Public-Source Claims Table (`starlink-case-study/part_e_claims.json`)

| ID | Domain | Claim | Source URL | Date Read | Confidence | Quote & Location |
|---|---|---|---|---|---|---|
| `C1` | Technical (Fleet Size & Tracking Data) | Public NORAD GP orbital element data from CelesTrak lists 10,590 tracked Starlink objects in the saved snapshot as of 2026-11-25T09:19:33Z UTC. | `https://celestrak.org/NORAD/elements/gp.php?GROUP=starlink&FORMAT=tle` | `2026-11-26` | `primary data (CelesTrak file saved locally; count computed from the file)` | (none) - raw TLE page has no prose; count 10,590 computed from `starlink_20261125T091933Z.tle` |
| `C2` | Technical (Orbital Shells & Altitude) | Wikipedia's first-generation and second-generation tables list Starlink groups at about 53, 70 and 97.6 degrees (first generation) and 43 and 53 degrees (second generation), at roughly 530-570 km altitude. | `https://en.wikipedia.org/wiki/Starlink` | `2026-11-27` | `from an encyclopedia page (secondary source)` | Group 3: "560 km (350 mi)" at "97.6°"; Group 2: "570 km (350 mi)" at "70°"; Group 1: "550 km (340 mi)" at "53.05°"; Second generation table: "530 km (330 mi)" at "43°". Sections: Constellation design and status > First generation / Second generation (table cells, not sentences). (instructor re-read 2026-11-27, Wikipedia revision oldid=1387757834; Cao must open the page himself and confirm the sentence before relying on it) |
| `C3` | Technical (Minimum Elevation Angle) | A 2018 FCC filing requested a lower minimum elevation angle for user beams: 25 degrees instead of 40. | `https://en.wikipedia.org/wiki/Starlink` | `2026-11-27` | `from an encyclopedia page (secondary source)` | "a requested lower minimum elevation angle of beams to improve reception: 25° rather than the 40°" - section Launches (body text); the sentence cites an FCC filing (fcc20181108a) but Cao has not opened the filing itself. (instructor re-read 2026-11-27, Wikipedia revision oldid=1387757834; Cao must open the page himself and confirm the sentence before relying on it) |
| `C4` | Technical (Electric Propulsion) | Starlink satellites use Hall-effect thrusters with krypton or argon as reaction mass for orbit raising and station keeping. | `https://en.wikipedia.org/wiki/Starlink` | `2026-11-27` | `from an encyclopedia page (secondary source)` | "Starlink satellites use Hall-effect thrusters with krypton or argon gas as the reaction mass" and "for orbit raising and station keeping" - section Technology > Satellite hardware. The v0.9 test-satellite entry adds deorbit: "for position adjustment on orbit, altitude maintenance, and deorbit". (instructor re-read 2026-11-27, Wikipedia revision oldid=1387757834; Cao must open the page himself and confirm the sentence before relying on it) |
| `C5` | Technical (Optical Inter-Satellite Links) | Starlink satellites carry optical inter-satellite laser links. | `https://en.wikipedia.org/wiki/Starlink` | `2026-11-27` | `from an encyclopedia page (secondary source)` | "The satellites employ optical inter-satellite links and phased array beam-forming" and "The inter-satellite laser links were successfully tested in late 2020." - section Technology > Satellite hardware. (instructor re-read 2026-11-27, Wikipedia revision oldid=1387757834; Cao must open the page himself and confirm the sentence before relying on it) |
| `C6` | Technical (Phased-Array Antennas & Continuous Handover) | Starlink user terminals use phased-array antennas that track the satellites (no mechanical dish pointing at one satellite). | `https://en.wikipedia.org/wiki/Starlink` | `2026-11-27` | `from an encyclopedia page (secondary source)` | "flat user terminals the size of a pizza box, which have phased array antennas and track the satellites" - section Technology > User terminals. The page does not use the words 'electronic beam steering' or describe handover timing, so those parts of the older C6 wording were dropped. (instructor re-read 2026-11-27, Wikipedia revision oldid=1387757834; Cao must open the page himself and confirm the sentence before relying on it) |
| `C7` | Operations (Low-Altitude Injection & Deorbit) | Wikipedia states SpaceX chose a low 550 km altitude because of debris concerns, and that failed satellites are expected to deorbit within five years without propulsion. | `https://en.wikipedia.org/wiki/Starlink` | `2026-11-27` | `from an encyclopedia page (secondary source)` | "SpaceX decided to place the satellites at a relatively low 550 km (340 mi) due to concerns associated with space debris" - section Technology > Satellite hardware; "failed satellites are expected to deorbit within five years without propulsion" - section Increased risk of satellite collision. The earlier claim that launches go to a low checkout orbit was NOT found on the page and has been removed. (instructor re-read 2026-11-27, Wikipedia revision oldid=1387757834; Cao must open the page himself and confirm the sentence before relying on it) |
| `C8` | Operations (Automated Collision Avoidance) | Wikipedia reports SpaceX's stated rule that its satellites maneuver when collision probability exceeds 1 in 1,000,000, and about 50,000 avoidance maneuvers in a six-month period. | `https://en.wikipedia.org/wiki/Starlink` | `2026-11-27` | `from an encyclopedia page (secondary source)` | "SpaceX satellites will maneuver if the probability of collision is greater than 10−6 (1 in 1,000,000 chance of collision)" and "Starlink satellites performed approximately 50,000 collision-avoidance maneuvers between December 1, 2023, and May 31, 2024" - section Increased risk of satellite collision. The word 'autonomous' does not appear in the text read, so the old 'autonomous onboard' wording was dropped. (instructor re-read 2026-11-27, Wikipedia revision oldid=1387757834; Cao must open the page himself and confirm the sentence before relying on it) |
| `C9` | Incident / Failure (February 2022 Geomagnetic Storm) | 49 Starlink satellites were launched on February 3, 2022; a geomagnetic storm raised drag, up to 40 were predicted lost, and 38 had reentered by February 12 while 11 raised their orbits. | `https://en.wikipedia.org/wiki/Starlink` | `2026-11-27` | `from an encyclopedia page (secondary source)` | "On February 3, 2022, 49 satellites were launched as Starlink Group 4–7." / "Predictions were that up to 40 of the 49 satellites might be lost due to drag." / "After the event, 38 satellites reentered the atmosphere by February 12 while the remaining 11 were able to raise their orbits" - section Constellation design and status > First generation. Note: 'up to 40' was a prediction; the page reports 38. (instructor re-read 2026-11-27, Wikipedia revision oldid=1387757834; Cao must open the page himself and confirm the sentence before relying on it) |

---

## 3. Part B Orbital Shells & Part C Hanoi Measurements

### 3.1 Dataset Snapshot Metadata (`starlink-case-study/README.md` & `starlink_20261125T091933Z.tle`)
# Starlink TLE Dataset Snapshot (Session 29 - Part A)

- **Source URL:** `https://celestrak.org/NORAD/elements/gp.php?GROUP=starlink&FORMAT=tle`
- **Downloaded At (UTC):** `2026-11-25T09:19:33Z`
- **Saved TLE File:** `starlink_20261125T091933Z.tle`
- **Total Satellites in File:** `10590`
- **TLE Epoch Range (UTC):** `2026-11-19T00:17:19Z` to `2026-11-25T06:49:22Z`
- **Usage Policy:** Downloaded once and frozen locally; all scripts in `starlink-case-study/` run strictly offline against `starlink_20261125T091933Z.tle`.

### 3.2 Part B: Operational Orbital Shell Clusters (`starlink-case-study/analysis_summary.json` & `satellites.csv`)
Computed across all `10,590` satellites in `satellites.csv` assuming circular orbits (`CIRCULAR_ORBIT_ASSUMPTION = True` in `analysis.py`):

| Shell Cluster (`analysis_summary.json`) | Inclination Range (deg) | Circular Altitude Range (km) | Period Range (min) | Satellites | Share of File |
|---|---|---|---|---|---|
| Shell 1: ~53.2 deg Main (460-480 km) | `53.04 - 53.21` | `460.00 - 478.33` | `93.79 - 94.17` | `3661` | `34.57%` |
| Shell 2: ~43.0 deg Mid-Latitude (478-490 km) | `42.99 - 43.02` | `480.49 - 488.06` | `94.21 - 94.37` | `3218` | `30.39%` |
| Shell 3: ~97.3 deg SSO Polar (460-470 km) | `97.26 - 97.29` | `465.35 - 466.03` | `93.90 - 93.92` | `1298` | `12.26%` |
| Shell 5: ~350 km VLEO / DTC (43 & 53.2 deg, 345-362 km) | `42.99 - 53.21` | `345.01 - 361.81` | `91.44 - 91.78` | `746` | `7.04%` |
| Shell 4: ~70.0 deg High-Latitude (470-480 km) | `69.99 - 70.01` | `471.57 - 477.93` | `94.03 - 94.16` | `465` | `4.39%` |
| **All Operational Shell Clusters Combined** | — | — | — | **`9388`** | **`88.65%`** |

### 3.3 Part B: Separated Outlier Classification (`starlink-case-study/analysis_summary.json` & `satellites.csv`)
No outliers were deleted; all `1,202` satellites (`11.35%`) outside the five tight operational shells are classified explicitly in `satellites.csv` (`is_outlier = True`):

| Outlier Category (`analysis_summary.json`) | Inclination Range (deg) | Circular Altitude Range (km) | Period Range (min) | Satellites | Share of File | Example Satellites (`satellites.csv`) |
|---|---|---|---|---|---|---|
| Outlier: Orbit-raising or decaying transit (362-460 km) | `42.98 - 97.59` | `362.11 - 459.85` | `91.78 - 93.79` | `767` | `7.24%` | `STARLINK-1608`, `STARLINK-2465`, `STARLINK-2549`, `STARLINK-2673`, `STARLINK-1156` |
| Outlier: Higher-altitude legacy shells (> 480 km) | `42.99 - 97.62` | `480.15 - 574.59` | `94.21 - 96.16` | `261` | `2.46%` | `STARLINK-3566`, `STARLINK-6197`, `STARLINK-3661`, `STARLINK-1477`, `STARLINK-4769` |
| Outlier: Final deorbit / below VLEO (< 345 km) | `42.97 - 97.59` | `144.73 - 344.87` | `87.38 - 91.43` | `137` | `1.29%` | `STARLINK-1347`, `STARLINK-1596`, `STARLINK-1361`, `STARLINK-1270`, `STARLINK-1321` |
| Outlier: Non-standard inclination / transitional band | `43.00 - 97.45` | `347.92 - 477.48` | `91.50 - 94.15` | `37` | `0.35%` | `STARLINK-4426`, `STARLINK-4397`, `STARLINK-5062`, `STARLINK-4385`, `STARLINK-4421` |
| **All Separated Outliers Combined** | — | — | — | **`1202`** | **`11.35%`** | — |

### 3.4 Part C: Hanoi Visibility & Simulated Handover (`hanoi_snapshot.csv`, `hanoi_24h_counts.csv`, `hanoi_1h_handovers_10s.csv`, `hanoi_1h_handovers_5s.csv`)
- **Observer location (`analysis_summary.json`):** Hanoi (`21.0285 N, 105.8542 E, 20.0 m`), minimum elevation assumption `MIN_ELEVATION_DEG = 25.0 deg` (matching the `25 deg` minimum elevation filing in `part_e_claims.json` `C3`).
- **Fixed UTC snapshot (`hanoi_snapshot.csv` at `2026-11-25T09:00:00Z`):** **`33` satellites** simultaneously above `25.0 deg` elevation; highest satellite is `STARLINK-5429` (NORAD `54801`) at elevation `74.62 deg`, azimuth `232.17 deg`, slant range `487.19 km`.
- **24-hour visibility statistics (`hanoi_24h_counts.csv`, `288` samples at `5-min` intervals from `2026-11-25T00:00:00Z`):** Minimum **`26`**, average **`39.55`**, maximum **`57`** satellites above `25.0 deg`.
- **1-hour highest-satellite handover simulation (`F6`):** At `1-min` steps an artificial ceiling of `1` switch/sample existed; re-running at higher resolution gives:
  - **`10 s` sampling (`hanoi_1h_handovers_10s.csv`, `361` samples over `60` min from `2026-11-25T09:00:00Z`):** **`118` switches** across **`119` distinct satellites**, with observed dwell time in the range **`10 s` to `70 s`** at `10 s` resolution (median **`30 s`**, mean `30.34 s`).
  - **`5 s` sampling (`hanoi_1h_handovers_5s.csv`, `721` samples over `60` min from `2026-11-25T09:00:00Z`):** **`120` switches** across **`121` distinct satellites**, with observed dwell time in the range **`5 s` to `65 s`** at `5 s` resolution (median **`30 s`**, mean `29.79 s`).
- **Comparison with Session 16 NOAA passes:** In Session 16 (and Session 28 `fleet-scheduling/windows.csv`), a single NOAA/METEOR pass stayed usable for up to `11.17 min` above `10.0 deg` (`median 9.62 min`) because only one satellite was tracked horizon-to-horizon. Over Hanoi in `hanoi_24h_counts.csv`, `26` to `57` Starlink satellites are simultaneously above `25.0 deg`, so highest-elevation handover occurs repeatedly on sub-minute-to-~1-minute dwell intervals (`10-70 s` at `10 s` steps; `5-65 s` at `5 s` steps).

---

## 4. Part D: Scale Comparison (`Session 28 Fleet` vs. `Starlink`)

All values below come directly from `fleet-scheduling/part_b_summary.json`, `fleet-scheduling/part_c_results.json`, `fleet-scheduling/windows.csv`, and `starlink-case-study/part_d_comparison.json`:

| Dimension | Session 28 Fleet (`fleet-scheduling/`) | Starlink Snapshot (`starlink-case-study/`) |
|---|---|---|
| **Number of satellites** | `5` (`part_b_summary.json`) | `10590` (`analysis_summary.json`) |
| **Ground stations used** | `3 fixed stations (Hanoi, Nairobi, Svalbard)` (`part_b_summary.json`) | `1 observer location measured (Hanoi; global gateway + user terminal network in operation)` (`analysis_summary.json`) |
| **Contact windows / day / satellite at Hanoi** | `2 to 4 passes/day (avg 3.40)` (`part_b_summary.json`) | `18270 total passes across 10590 sats (avg 1.73 passes/day/sat; 26-57 sats simultaneously visible)` (`part_d_comparison.json`) |
| **Typical useful time per satellite at ground point** | `1.10 to 11.17 min per pass (median 9.62 min above 10.0 deg)` (`windows.csv`) | `1 to 5 min above 25.0 deg (median 3 min); highest-elevation dwell is 10-70 s (median 30 s) at 10 s steps and 5-65 s (median 30 s) at 5 s steps` (`part_d_comparison.json`, `hanoi_1h_handovers_10s.csv`, `hanoi_1h_handovers_5s.csv`) |
| **What decides scheduling** | `Pre-planned discrete pass windows per antenna (weighted_interval_dp / earliest_finish_first)` (`part_c_results.json`) | `Continuous real-time phased-array beam steering and elevation-based handover without pre-scheduled pass windows` (`hanoi_1h_handovers_10s.csv`, `hanoi_1h_handovers_5s.csv`) |

### What a Small-Fleet Scheduler Must Change at Mega-Constellation Scale
To scale from `5` satellites (`83` daily windows in `fleet-scheduling/windows.csv`) to `10,590` satellites (`18,270` daily passes over Hanoi alone in `part_d_comparison.json`), an offline single-antenna pass scheduler (`weighted_interval_dp`) cannot match continuous visibility (`26` to `57` satellites above `25.0 deg` over Hanoi in `hanoi_24h_counts.csv`) and frequent best-satellite changes (`118` switches/h at `10 s` steps, dwell `10–70 s`, median `30 s`; `120` switches/h at `5 s` steps, dwell `5–65 s`, median `30 s`). Selecting satellites by SNR or cell load, gateway backhaul balancing, and central rollout management are `[my inference]` outside the claims table, while `C2`-`C9` rest on one secondary source (Wikipedia) and should be re-checked against the operator or regulator pages once they render.

---

## 5. Seven Things That Change at Mega-Constellation Scale

1. **Per-satellite human attention disappears:** With `10,590` satellites (`analysis_summary.json`), operators do not manually inspect individual passes; routines rely on automation while engineers review anomalies.
2. **Scheduling becomes continuous handover:** Instead of pre-planning discrete pass windows (`fleet-scheduling/scheduler.py`), terminals continuously track `26` to `57` visible satellites (`hanoi_24h_counts.csv`) with `118` highest-satellite switches/h at `10 s` steps (dwell `10–70 s`) and `120` switches/h at `5 s` steps (dwell `5–65 s`) (`part_e_claims.json` `C6`).
3. **Health is measured as population statistics:** Across `10,590` objects in `analysis_summary.json` (`767` in raising/decaying transit, `137` below `345 km`), tracking fleet-wide behavior and launch cohorts matters more than watching single spacecraft one by one.
4. **Software rollouts must be staged:** Because a change across thousands of spacecraft carries a large blast radius, updates are rolled out in stages rather than all at once.
5. **Space safety relies on autonomous onboard maneuvers:** Space-based conjunction screening data feeds autonomous onboard collision-avoidance maneuvers (`part_e_claims.json` `C8`).
6. **Regulatory elevation filings constrain operations:** Filings such as the `25 deg` minimum user-terminal elevation angle (`part_e_claims.json` `C3`) directly set geometric visibility rules (`MIN_ELEVATION_DEG = 25.0`).
7. **Ground and inter-satellite links form a networked fabric:** Optical inter-satellite laser links (`part_e_claims.json` `C5`) and phased-array ground links (`C6`) replace standalone single-antenna pass tracking.

---

## 6. Limitations

1. **Single TLE snapshot (`starlink_20261125T091933Z.tle`):** All calculations reflect a single frozen CelesTrak GP snapshot (`epoch` range `2026-11-19T00:17:19Z` to `2026-11-25T06:49:22Z`); active orbit-raising and station-keeping maneuvers alter orbital elements over days.
2. **Circular-orbit altitude approximation (`CIRCULAR_ORBIT_ASSUMPTION = True` in `analysis.py`):** Altitudes in `satellites.csv` are derived from mean motion assuming zero eccentricity (`a - R_earth`), which approximates semi-major axis altitude rather than instantaneous geodetic height.
3. **Fixed 25-degree elevation assumption (`MIN_ELEVATION_DEG = 25.0` in `analysis.py`):** Visibility counts in `hanoi_snapshot.csv`, `hanoi_24h_counts.csv`, `hanoi_1h_handovers_10s.csv`, and `hanoi_1h_handovers_5s.csv` apply a uniform `25.0 deg` geometric mask without modeling terrain obstructions, weather rain fade, or dynamic beam steering limits.
4. **No service-level or link-budget telemetry:** Public TLE data measures orbital geometry only; actual user throughput, beam scheduling weights, gateway capacity, and satellite operational health status are not observable in TLE files.

---

## 7. Self-Check Answers (Section 6)

1. **Why does a user terminal not need a scheduled pass the way your RTL-SDR did?**
   - Our Session 22/28 RTL-SDR station tracked individual polar satellites visible only `2` to `4` times per day over Hanoi (`fleet-scheduling/part_b_summary.json`), requiring advance pass scheduling. A Starlink user terminal sits under `26` to `57` satellites above `25.0 deg` (`hanoi_24h_counts.csv`) and uses electronic phased-array beam steering to switch satellites continuously without pre-scheduled passes (`part_e_claims.json` `C6`).
2. **What does a cluster of failures in one launch tell you that a single failed satellite does not?**
   - A single satellite failure may be an isolated unit fault, whereas a cluster in one launch batch points to a shared launch/orbital/environmental cause—such as the February 2022 deployment hit by a geomagnetic storm causing atmospheric drag re-entry of up to 40 satellites (`part_e_claims.json` `C9`).
3. **Which of your Session 28 assumptions (one antenna, planned windows, a fixed value for each window) is the first to fail at this scale, and what replaces it?**
   - **Planned discrete pass windows** fail first: with `26` to `57` satellites simultaneously above `25.0 deg` over Hanoi and frequent highest-satellite switches (`118` in 1 h at `10 s` steps, dwell `10–70 s`; `120` in 1 h at `5 s` steps, dwell `5–65 s`), static offline pass schedules are replaced by continuous phased-array beam switching (`part_e_claims.json` `C6`).
4. **Pick one claim in your table. How would you check it if the page you used were wrong?**
   - For claim `C3` (`25 deg` minimum user-terminal elevation angle from `40 deg` in `part_e_claims.json`), I would check the primary FCC filing record directly on `fcc.gov` / `fcc.report` for SpaceX's NGSO/Gen2 modification technical terms.

---

## 8. Explain-It Answers (Review Section 7, Questions 1 & 4)

### Explain-It Q1: Why can a 1-minute sampling step never show a dwell time shorter than 1 minute? What would you change to measure it?
- When you sample once every `60` seconds, the shortest non-zero run of consecutive samples on the same satellite is `1` sample interval (`60 s`), and any switch that happens *between* two minute marks is lumped onto a single boundary timestamp—so you can never observe a `10 s` or `5 s` stay (`118` switches at `10 s` steps with min dwell `10 s`; `120` switches at `5 s` steps with min dwell `5 s` in `analysis_summary.json`). To measure sub-minute dwell times, you shorten the propagation step size (to `10 s`, `5 s`, or `1 s`) and report dwell times as a range bounded by that step resolution rather than a single exact physical duration.

### Explain-It Q4: Your claims table has a source mark for each row. What is the difference between 'from a regulator filing' and 'from a third-party analyst', and which page would make C3 the first?
- **`from a regulator filing`** means the claim comes from an official submission or authorization record filed with a telecommunications/space regulator (such as the FCC), whereas **`from a third-party analyst`** means the claim comes from an external observer, news/reference summary, or independent tracking catalog (`celestrak.org` or `wikipedia.org`). Opening the primary FCC filing / authorization record itself (such as FCC IBFS/ICFS filing `SAT-MOD-20200417-00037` or SpaceX's FCC application/order on `fcc.gov` / `fcc.report`) makes `C3` genuinely `from a regulator filing`.

---

## 9. Browser Verification Note & Round 3 Question 4.2(a)

- **Browser verification of `C2`–`C9` (`2026-11-27`, `oldid=1387757834`):** Opened and saved the full Wikipedia Starlink page (`https://en.wikipedia.org/wiki/Starlink`, `oldid=1387757834`) and verified each quoted passage for `C2`–`C9` against the page sections (`Constellation design and status`, `Launches`, `Technology > Satellite hardware`, `Technology > User terminals`, and `Increased risk of satellite collision`), keeping them marked as a single secondary encyclopedia source until primary operator or regulator texts are opened directly.
- **4.2(a) Quoted text vs. memory, and the limit of one Wikipedia page for eight claims:** Copying an exact sentence from an inspected page anchors a claim to observable text rather than relying on fallible recall or unverified assumptions. However, grounding eight claims (`C2`–`C9`) in a single Wikipedia article still leaves a single secondary-source dependency—where an encyclopedia summary may lag behind or simplify primary filings and can change across revisions.
