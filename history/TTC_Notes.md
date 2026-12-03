# TT&C Architecture & Operational Concepts

## 1. Overview of TT&C Architecture

TT&C (Telemetry, Tracking, and Command) acts as the central nervous system connecting a spacecraft to its ground control segment. It establishes a continuous two-way link enabling engineers to monitor vehicle health and issue execution directives.

* **Telemetry (Downlink - Spacecraft to Ground):** A one-way continuous broadcast of spacecraft subsystem data (battery state of charge, board temperatures, attitude orientation, current draw, etc.). This stream flows automatically whenever the transmitter is active, irrespective of ground station availability.
* **Tracking (Position & Orbit Determination):** The process of measuring range, range-rate (Doppler shift), and angular positioning of the spacecraft relative to a ground station to refine orbital elements and keep ground antennas accurately aligned.
* **Command (Uplink - Ground to Spacecraft):** A control link used to send operational commands, parameter updates, mode changes, or flight software procedures to the satellite.
* **Frequency Separation:** Uplink and downlink channels operate on distinct frequencies or separate frequency bands (e.g., UHF/VHF for CubeSats, S-band or X-band for primary operational missions). This frequency division prevents local receiver desensitization, eliminates self-interference, and allows simultaneous command transmission and telemetry reception.

---

## 2. Telemetry Frame Structure & Characteristics

Telemetry data is packaged into strict, deterministic binary frame structures (such as CCSDS standards) to allow ground demuxing without parsing dynamic text:

1. **Frame Sync Word / Attached Sync Marker (ASM):** A fixed, unique bit sequence at the very start of every frame. Receiving hardware and decoders scan the raw bitstream for this exact pattern to mark the precise boundary where a frame begins.
2. **Header:** Contains essential frame metadata, including the Spacecraft ID, Frame Sequence Counter (to detect lost/dropped packets), and epoch Timestamp.
3. **Payload / Data Field:** Fixed-offset binary locations containing calibrated telemetry points (e.g., gyro telemetry at offset byte 12, battery voltage at byte 16).
4. **Trailer / Cyclic Redundancy Check (CRC):** A calculated checksum appended at the end of the frame. The ground decoder recalculates the checksum over the frame contents; if it mismatches the transmitted CRC, the frame is discarded to prevent corrupted readings from polluting ground databases.

### Real-Time vs. Stored Telemetry
* **Real-Time Telemetry:** Generated and transmitted instantly during line-of-sight passes over an active ground station.
* **Stored / Dump Telemetry:** Recorded to onboard non-volatile memory during uncontacted portions of the orbit and downlinked at high speed during subsequent ground station passes.

---

## 3. Command Uplink Concepts & Execution

Commanding follows stricter verification requirements than telemetry because a corrupted or malformed command could result in mission loss or unrecoverable vehicle state changes.

* **Command Structure:** Typically consists of an Opcode (identifying the target onboard software function), Parameters (arguments/data required by the function), and a strict CRC/checksum.
* **Validation & Security:** Before execution, the flight computer verifies the command checksum, validates opcode parameters against allowed limits, checks command sequence numbers to block replay attacks, and validates cryptographic authentication tags.
* **Real-Time vs. Time-Tagged Commands:**
  * **Real-Time Commands:** Executed immediately by the onboard command dispatcher upon validation.
  * **Time-Tagged / Stored Commands:** Uploaded with an embedded execution timestamp. The spacecraft holds the command in a queue and triggers execution automatically according to its onboard clock (ideal for out-of-view operations).
* **The Verification Loop:** Command execution is never assumed upon transmission. Operators close the loop by observing subsequent telemetry downlinks to confirm that the vehicle state or mode flag has actually transitioned to the desired state.

---

## 4. Self-Check Answers

### Question 1: Name the three T's of TT&C and the direction each one moves.
* **Telemetry:** Downlink (Spacecraft → Ground).
* **Tracking:** N/A (Measurement function; non-directional data flow used to establish position/orbit).
* **Command:** Uplink (Ground → Spacecraft).

### Question 2: Why does a telemetry frame need a fixed sync word instead of just starting to send data immediately?
* **Answer:** A raw digital RF receiver receives an unbroken stream of binary bits. Without a known fixed bit sequence (Sync Word / ASM) marking the exact beginning of a frame, the receiver cannot establish frame boundaries or align bit offsets, making it impossible to correctly isolate headers, parameters, or CRC positions.

### Question 3: What is the practical difference between a real-time command and a time-tagged command, and when would you use each?
* **Answer:** A real-time command executes instantly upon receipt and validation, used during active passes for immediate troubleshooting or live operations. A time-tagged command includes a scheduled execution timestamp and is stored onboard until that time arrives; it is used for automated routine operations that must execute when no ground station is in view (e.g., triggering a sensor payload over a target area).

### Question 4: Why would a spacecraft reject a command with an invalid checksum rather than attempting to execute it anyway?
* **Answer:** Noise over the RF uplink can mutate bits within the command packet. Attempting to execute a corrupted command could cause unpredictable flight software behavior, incorrect actuator burns, unintended resets, or catastrophic mission failure. Rejecting invalid checksums guarantees that only untampered, valid commands execute onboard.
