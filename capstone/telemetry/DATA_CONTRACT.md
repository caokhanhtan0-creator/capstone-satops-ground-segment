# Capstone Telemetry Data Contract (`DATA_CONTRACT.md`)

All telemetry in this component is **simulated** (no real flight telemetry exists for the capstone mission; data source is a synthetic generator until real pass/beacon data is integrated). All nominal ranges, cadences, and thresholds are **`placeholder`** values unless backed by a mission datasheet.

## Single Source Data Contract Table

| Column Name | Unit | Cadence (`placeholder`) | Format / Allowed Values | Missing Value Convention | Provenance & Notes |
|---|---|---|---|---|---|
| `timestamp_utc` | `ISO-8601 UTC` | `60 s` step (`placeholder`) | `YYYY-MM-DDTHH:MM:SSZ` | Empty / invalid timestamp -> flagged as missing/malformed | Primary replay clock (UTC ISO 8601) |
| `batt_v` | `V` | every `60 s` (`placeholder`) | float; nominal `11.40-12.60 V` (`placeholder`) | `NaN` or empty cell | Generated in Step 2 (no flight datasheet) |
| `bus_current_a` | `A` | every `60 s` (`placeholder`) | float; nominal `0.20-2.50 A` (`placeholder`) | `NaN` or empty cell | Generated in Step 2 (`placeholder` range) |
| `panel_temp_c` | `degC` | every `60 s` (`placeholder`) | float; nominal `-20.0 to +60.0 degC` (`placeholder`) | `NaN` or empty cell | Generated in Step 2 (`placeholder` range) |
| `bus_temp_c` | `degC` | every `60 s` (`placeholder`) | float; nominal `0.0 to +40.0 degC` (`placeholder`) | `NaN` or empty cell | Generated in Step 2 (`placeholder` range) |
| `attitude_rate_dps` | `deg/s` | every `60 s` (`placeholder`) | float; nominal `0.0 to 1.0 deg/s` (`placeholder`) | `NaN` or empty cell | Generated in Step 2 (`placeholder` range) |
| `mode` | `enum/string` | every `60 s` (`placeholder`) | `NOMINAL`, `STANDBY`, `SAFE` (`placeholder`) | `UNKNOWN` or empty string | Generated in Step 2 (`placeholder` modes) |
| `reset_count` | `count` | every `60 s` (`placeholder`) | non-negative integer; nominal `0` delta/pass (`placeholder`) | `NaN` or empty cell | Generated in Step 2 (`placeholder` expectation) |
| `uptime_s` | `s` | every `60 s` (`placeholder`) | monotonically increasing integer/float (`placeholder`) | `NaN` or empty cell | Generated in Step 2 (`placeholder` expectation) |
| `crc_ok` | `bool/int` | every `60 s` (`placeholder`) | `1` (valid frame/CRC) or `0` (CRC/frame error) | `0` or `NaN` | Link/frame integrity indicator for simulated ground/frame faults |
| `rssi_dbm` | `dBm` | every `60 s` (`placeholder`) | float; nominal `-105.0 to -75.0 dBm` (`placeholder`) | `NaN` or empty cell | Simulated ground-link signal indicator (`placeholder`) |
