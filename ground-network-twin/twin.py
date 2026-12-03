#!/usr/bin/env python3
"""Part B: Ground Network Digital Twin with simulated clock, reservation lifecycle, failures, and event log."""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

# ==============================================================================
# EXPLICIT MODEL ASSUMPTIONS (SIMPLIFIED EXERCISE PARAMETERS, NOT REAL HARDWARE)
# ==============================================================================
CONFIG: dict[str, Any] = {
    "assumptions_note": "All rates, setup/teardown times, lead times, backlogs, and priority weights are simplified exercise assumptions.",
    "epoch_utc": "2026-11-25T00:00:00Z",      # ASSUMPTION: Scenario horizon start (t = 0.0 s)
    "horizon_s": 86400.0,                     # ASSUMPTION: 24-hour evaluation horizon (1440.0 min)
    "antennas_per_station": 1,                # ASSUMPTION: 1 steerable antenna per ground station
    "default_setup_time_s": 0.0,              # ASSUMPTION: 0 s pre-pass antenna setup in baseline S1 (matches Session 28)
    "default_teardown_time_s": 0.0,           # ASSUMPTION: 0 s post-pass antenna teardown in baseline S1 (matches Session 28)
    "default_lead_time_s": 60.0,              # ASSUMPTION: 60 s minimum advance notice required before pass start
    "default_prediction_error_s": 0.0,        # ASSUMPTION: 0 s symmetric boundary error in baseline S1
    "downlink_rate_mbps": {                   # ASSUMPTION: Effective payload downlink rate per satellite (Mbps)
        "METEOR-M2 3": 1.20,
        "METEOR-M2 4": 1.20,
        "NOAA 19": 0.67,
        "NOAA 20 (JPSS-1)": 2.00,
        "ISS (ZARYA)": 0.50,
    },
    "default_downlink_rate_mbps": 1.00,
    "max_pass_backlog_mb": {                  # ASSUMPTION: Max deliverable payload volume per pass (MB)
        "METEOR-M2 3": 120.0,
        "METEOR-M2 4": 120.0,
        "NOAA 19": 80.0,
        "NOAA 20 (JPSS-1)": 180.0,
        "ISS (ZARYA)": 40.0,
    },
    "default_max_pass_backlog_mb": 100.0,
    "priority_weight": {                      # ASSUMPTION: Mission priority multiplier per satellite
        "METEOR-M2 3": 1.2,
        "METEOR-M2 4": 1.2,
        "NOAA 19": 1.0,
        "NOAA 20 (JPSS-1)": 1.1,
        "ISS (ZARYA)": 0.8,
    },
    "default_priority_weight": 1.0,
    "initial_queue_mb": 200.0,                # ASSUMPTION: Initial onboard data batch at t = 0.0 s for latency tracking (MB)
    "periodic_batch_interval_s": 21600.0,     # ASSUMPTION: New telemetry/payload batch generated every 6 hours (21600 s)
    "periodic_batch_mb": 50.0,                # ASSUMPTION: Size of each periodic onboard data batch (MB)
}


def _parse_utc(ts_str: str) -> datetime:
    return datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(timezone.utc)


def _format_sim_utc(epoch_utc: str, offset_s: float) -> str:
    dt = _parse_utc(epoch_utc) + timedelta(seconds=float(offset_s))
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class SimulatedClock:
    epoch_utc: str = str(CONFIG["epoch_utc"])
    now_s: float = 0.0

    def advance_to(self, target_s: float) -> float:
        target = float(target_s)
        if target < self.now_s - 1e-9:
            raise ValueError(f"Cannot move simulated clock backward: {target} < {self.now_s}")
        if target > self.now_s:
            self.now_s = target
        return self.now_s

    def step(self, delta_s: float) -> float:
        if delta_s < 0:
            raise ValueError(f"Cannot step simulated clock by negative delta: {delta_s}")
        return self.advance_to(self.now_s + float(delta_s))

    @property
    def now_utc(self) -> str:
        return _format_sim_utc(self.epoch_utc, self.now_s)


@dataclass
class Station:
    name: str
    antennas: int = 1
    setup_time_s: float = 0.0
    teardown_time_s: float = 0.0
    status: str = "ONLINE"
    outages: list[tuple[float, float]] = field(default_factory=list)

    def is_online_at(self, t_s: float) -> bool:
        for s_out, e_out in self.outages:
            if s_out <= t_s < e_out:
                return False
        return True


@dataclass
class DataBatch:
    created_s: float
    remaining_mb: float
    urgent: bool = False


@dataclass
class Satellite:
    name: str
    downlink_rate_mbps: float
    max_pass_backlog_mb: float
    priority_weight: float
    batches: list[DataBatch] = field(default_factory=list)
    total_delivered_mb: float = 0.0

    def add_batch(self, created_s: float, size_mb: float, urgent: bool = False) -> None:
        if size_mb > 0.0:
            self.batches.append(DataBatch(created_s=float(created_s), remaining_mb=float(size_mb), urgent=urgent))

    def drain_data(self, delivered_mb: float) -> None:
        rem = float(delivered_mb)
        self.total_delivered_mb = round(self.total_delivered_mb + rem, 6)
        for b in self.batches:
            if rem <= 1e-9:
                break
            if b.remaining_mb > 0.0:
                take = min(b.remaining_mb, rem)
                b.remaining_mb = round(b.remaining_mb - take, 6)
                rem = round(rem - take, 6)

    @property
    def undelivered_mb(self) -> float:
        return round(sum(b.remaining_mb for b in self.batches if b.remaining_mb > 1e-9), 4)

    def oldest_undelivered_age_s(self, at_time_s: float) -> float:
        active = [b.created_s for b in self.batches if b.remaining_mb > 1e-9 and b.created_s <= at_time_s + 1e-9]
        if not active:
            return 0.0
        return round(max(0.0, float(at_time_s) - min(active)), 2)


@dataclass
class ContactWindow:
    window_id: str
    satellite: str
    station: str
    start_utc: str
    end_utc: str
    start_s: float
    end_s: float
    max_el_deg: float

    @property
    def duration_s(self) -> float:
        return max(0.0, self.end_s - self.start_s)


@dataclass
class Reservation:
    reservation_id: str
    satellite: str
    station: str
    antenna_id: int
    start_s: float
    end_s: float
    setup_time_s: float
    teardown_time_s: float
    requested_at_s: float
    state: str = "REQUESTED"
    window_id: str | None = None
    win_start_s: float | None = None
    win_end_s: float | None = None
    rejection_reason: str | None = None
    failure_time_s: float | None = None
    usable_time_s: float = 0.0
    delivered_data_mb: float = 0.0
    delivered_data_mbit: float = 0.0
    delivered_value: float = 0.0

    @property
    def occupied_start_s(self) -> float:
        return self.start_s - self.setup_time_s

    @property
    def occupied_end_s(self) -> float:
        return self.end_s + self.teardown_time_s


@dataclass
class EventLogEntry:
    seq: int
    sim_time_s: float
    sim_time_utc: str
    event_type: str
    reservation_id: str | None
    station: str | None
    satellite: str | None
    from_state: str | None
    to_state: str | None
    detail: str


class GroundNetworkTwin:
    """Deterministic discrete-event Digital Twin of a multi-station satellite ground network."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config: dict[str, Any] = dict(CONFIG)
        if config:
            self.config.update(config)

        self.clock = SimulatedClock(epoch_utc=str(self.config["epoch_utc"]), now_s=0.0)
        self.stations: dict[str, Station] = {}
        self.satellites: dict[str, Satellite] = {}
        self.windows: list[ContactWindow] = []
        self.reservations: dict[str, Reservation] = {}
        self.event_log: list[EventLogEntry] = []
        self.prediction_error_s: float = float(self.config["default_prediction_error_s"])
        self._res_counter = 0
        self._next_periodic_batch_s = float(self.config["periodic_batch_interval_s"])

    def _log(
        self,
        event_type: str,
        detail: str,
        *,
        reservation_id: str | None = None,
        station: str | None = None,
        satellite: str | None = None,
        from_state: str | None = None,
        to_state: str | None = None,
        at_time_s: float | None = None,
    ) -> None:
        t_s = float(self.clock.now_s if at_time_s is None else at_time_s)
        entry = EventLogEntry(
            seq=len(self.event_log) + 1,
            sim_time_s=round(t_s, 3),
            sim_time_utc=_format_sim_utc(self.clock.epoch_utc, t_s),
            event_type=event_type,
            reservation_id=reservation_id,
            station=station,
            satellite=satellite,
            from_state=from_state,
            to_state=to_state,
            detail=detail,
        )
        self.event_log.append(entry)

    def _transition(self, res: Reservation, new_state: str, detail: str, at_time_s: float | None = None) -> None:
        old_state = res.state
        res.state = new_state
        self._log(
            event_type=f"RESERVATION_{new_state}",
            detail=detail,
            reservation_id=res.reservation_id,
            station=res.station,
            satellite=res.satellite,
            from_state=old_state,
            to_state=new_state,
            at_time_s=at_time_s,
        )

    def register_station(
        self,
        name: str,
        antennas: int | None = None,
        setup_time_s: float | None = None,
        teardown_time_s: float | None = None,
    ) -> Station:
        st = Station(
            name=name,
            antennas=int(self.config["antennas_per_station"] if antennas is None else antennas),
            setup_time_s=float(self.config["default_setup_time_s"] if setup_time_s is None else setup_time_s),
            teardown_time_s=float(self.config["default_teardown_time_s"] if teardown_time_s is None else teardown_time_s),
            status="ONLINE",
        )
        self.stations[name] = st
        return st

    def register_satellite(
        self,
        name: str,
        downlink_rate_mbps: float | None = None,
        max_pass_backlog_mb: float | None = None,
        priority_weight: float | None = None,
    ) -> Satellite:
        rate = float(
            self.config["downlink_rate_mbps"].get(name, self.config["default_downlink_rate_mbps"])
            if downlink_rate_mbps is None
            else downlink_rate_mbps
        )
        backlog = float(
            self.config["max_pass_backlog_mb"].get(name, self.config["default_max_pass_backlog_mb"])
            if max_pass_backlog_mb is None
            else max_pass_backlog_mb
        )
        weight = float(
            self.config["priority_weight"].get(name, self.config["default_priority_weight"])
            if priority_weight is None
            else priority_weight
        )
        sat = Satellite(
            name=name,
            downlink_rate_mbps=rate,
            max_pass_backlog_mb=backlog,
            priority_weight=weight,
        )
        sat.add_batch(created_s=0.0, size_mb=float(self.config["initial_queue_mb"]), urgent=False)
        self.satellites[name] = sat
        return sat

    @classmethod
    def from_windows_csv(cls, csv_path: str, config: dict[str, Any] | None = None) -> "GroundNetworkTwin":
        twin = cls(config=config)
        epoch_dt = _parse_utc(twin.clock.epoch_utc)
        with open(csv_path, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))

        for idx, r in enumerate(rows):
            sat_name = r["satellite"].strip()
            st_name = r["station"].strip()
            if st_name not in twin.stations:
                twin.register_station(st_name)
            if sat_name not in twin.satellites:
                twin.register_satellite(sat_name)
            s_dt = _parse_utc(r["start_utc"].strip())
            e_dt = _parse_utc(r["end_utc"].strip())
            s_off = (s_dt - epoch_dt).total_seconds()
            e_off = (e_dt - epoch_dt).total_seconds()
            twin.windows.append(
                ContactWindow(
                    window_id=f"W{idx + 1:03d}_{sat_name}_{st_name}",
                    satellite=sat_name,
                    station=st_name,
                    start_utc=r["start_utc"].strip(),
                    end_utc=r["end_utc"].strip(),
                    start_s=s_off,
                    end_s=e_off,
                    max_el_deg=float(r["max_el_deg"]),
                )
            )
        return twin

    def set_prediction_error(self, error_s: float) -> None:
        if error_s < 0.0:
            raise ValueError("Prediction error cannot be negative")
        self.prediction_error_s = float(error_s)

    def inject_urgent_request(
        self,
        satellite: str,
        extra_backlog_mb: float,
        new_max_pass_backlog_mb: float,
        new_priority_weight: float,
    ) -> None:
        sat = self.satellites[satellite]
        sat.add_batch(created_s=self.clock.now_s, size_mb=float(extra_backlog_mb), urgent=True)
        sat.max_pass_backlog_mb = float(new_max_pass_backlog_mb)
        sat.priority_weight = float(new_priority_weight)
        self._log(
            event_type="URGENT_REQUEST_INJECTED",
            satellite=satellite,
            detail=f"Added {extra_backlog_mb} MB urgent backlog; max_pass_backlog_mb={new_max_pass_backlog_mb}, priority={new_priority_weight}",
        )

    def inject_station_outage(self, station: str, start_s: float, end_s: float) -> None:
        st = self.stations[station]
        s_out = float(start_s)
        e_out = float(end_s)
        st.outages.append((s_out, e_out))
        st.outages.sort()
        self._log(
            event_type="STATION_OUTAGE_SCHEDULED",
            station=station,
            detail=f"Station {station} outage window [{s_out}, {e_out})",
        )
        # If outage covers current clock time, apply immediately
        if s_out <= self.clock.now_s < e_out:
            self._apply_station_offline(station, at_time_s=self.clock.now_s)

    def _apply_station_offline(self, station: str, at_time_s: float) -> None:
        st = self.stations[station]
        if st.status != "OFFLINE":
            st.status = "OFFLINE"
            self._log(
                event_type="STATION_OFFLINE",
                station=station,
                detail=f"Station {station} went OFFLINE at t={at_time_s}s",
                at_time_s=at_time_s,
            )
        # Any EXECUTING reservation on this station fails immediately at at_time_s
        for res in list(self.reservations.values()):
            if res.station == station and res.state == "EXECUTING":
                self._fail_reservation(res, at_time_s=at_time_s, reason="STATION_OUTAGE_MID_PASS")

    def _apply_station_online(self, station: str, at_time_s: float) -> None:
        st = self.stations[station]
        if st.status != "ONLINE":
            st.status = "ONLINE"
            self._log(
                event_type="STATION_ONLINE",
                station=station,
                detail=f"Station {station} restored ONLINE at t={at_time_s}s",
                at_time_s=at_time_s,
            )

    def _compute_delivered_for_pass(self, res: Reservation, end_eff_s: float) -> tuple[float, float, float, float]:
        """Compute (usable_time_s, delivered_mb, delivered_mbit, delivered_value)."""
        e = self.prediction_error_s
        w_start = res.start_s if res.win_start_s is None else res.win_start_s
        w_end = res.end_s if res.win_end_s is None else res.win_end_s
        sig_start = w_start + e
        sig_end = min(w_end - e, end_eff_s)
        eff_start = max(res.start_s, sig_start)
        eff_end = min(res.end_s, sig_end)
        usable_s = max(0.0, (eff_end - eff_start) - res.setup_time_s)

        sat = self.satellites[res.satellite]
        raw_mbit = usable_s * sat.downlink_rate_mbps
        cap_mbit = 8.0 * sat.max_pass_backlog_mb
        delivered_mbit = round(min(cap_mbit, raw_mbit), 4)
        delivered_mb = round(delivered_mbit / 8.0, 4)
        delivered_val = round(delivered_mb * sat.priority_weight, 4)
        return round(usable_s, 4), delivered_mb, delivered_mbit, delivered_val

    def _fail_reservation(self, res: Reservation, at_time_s: float, reason: str) -> None:
        res.failure_time_s = round(float(at_time_s), 3)
        if res.state == "EXECUTING" and at_time_s > res.start_s:
            usable_s, del_mb, del_mbit, del_val = self._compute_delivered_for_pass(res, end_eff_s=at_time_s)
        else:
            usable_s, del_mb, del_mbit, del_val = 0.0, 0.0, 0.0, 0.0
        res.usable_time_s = usable_s
        res.delivered_data_mb = del_mb
        res.delivered_data_mbit = del_mbit
        res.delivered_value = del_val
        self.satellites[res.satellite].drain_data(del_mb)
        self._transition(
            res,
            "FAILED",
            f"Pass failed ({reason}) at t={res.failure_time_s}s; partial delivered={del_mb} MB ({del_mbit} Mbit)",
            at_time_s=at_time_s,
        )

    def _complete_reservation(self, res: Reservation) -> None:
        usable_s, del_mb, del_mbit, del_val = self._compute_delivered_for_pass(res, end_eff_s=res.end_s)
        res.usable_time_s = usable_s
        res.delivered_data_mb = del_mb
        res.delivered_data_mbit = del_mbit
        res.delivered_value = del_val
        self.satellites[res.satellite].drain_data(del_mb)
        self._transition(
            res,
            "COMPLETED",
            f"Pass completed; usable={usable_s}s, delivered={del_mb} MB ({del_mbit} Mbit)",
            at_time_s=res.end_s,
        )

    def request_reservation(
        self,
        satellite: str,
        station: str,
        start_s: float,
        end_s: float,
        antenna_id: int = 0,
        setup_time_s: float | None = None,
        teardown_time_s: float | None = None,
        window_id: str | None = None,
        win_start_s: float | None = None,
        win_end_s: float | None = None,
    ) -> Reservation:
        self._res_counter += 1
        res_id = f"RES-{self._res_counter:04d}"

        st = self.stations.get(station)
        setup_s = float(
            (st.setup_time_s if st else self.config["default_setup_time_s"])
            if setup_time_s is None
            else setup_time_s
        )
        teardown_s = float(
            (st.teardown_time_s if st else self.config["default_teardown_time_s"])
            if teardown_time_s is None
            else teardown_time_s
        )

        res = Reservation(
            reservation_id=res_id,
            satellite=satellite,
            station=station,
            antenna_id=int(antenna_id),
            start_s=float(start_s),
            end_s=float(end_s),
            setup_time_s=setup_s,
            teardown_time_s=teardown_s,
            requested_at_s=self.clock.now_s,
            state="REQUESTED",
            window_id=window_id,
            win_start_s=float(start_s if win_start_s is None else win_start_s),
            win_end_s=float(end_s if win_end_s is None else win_end_s),
        )
        self.reservations[res_id] = res
        self._log(
            event_type="RESERVATION_REQUESTED",
            reservation_id=res_id,
            station=station,
            satellite=satellite,
            from_state=None,
            to_state="REQUESTED",
            detail=f"Requested {satellite} at {station} [{start_s}, {end_s})",
        )

        # Rule checks (never silent)
        if station not in self.stations:
            res.rejection_reason = f"UNKNOWN_STATION_RULE: station '{station}' does not exist"
            self._transition(res, "REJECTED", res.rejection_reason)
            return res

        if satellite not in self.satellites:
            res.rejection_reason = f"UNKNOWN_SATELLITE_RULE: satellite '{satellite}' does not exist"
            self._transition(res, "REJECTED", res.rejection_reason)
            return res

        if not (0 <= antenna_id < st.antennas):
            res.rejection_reason = f"OVERLAP_RULE: invalid antenna_id {antenna_id} for {station} (antennas={st.antennas})"
            self._transition(res, "REJECTED", res.rejection_reason)
            return res

        if end_s <= start_s or start_s < self.clock.now_s - 1e-9:
            res.rejection_reason = f"INVALID_WINDOW_RULE: invalid window [{start_s}, {end_s}) at clock {self.clock.now_s}s"
            self._transition(res, "REJECTED", res.rejection_reason)
            return res

        lead_req = float(self.config["default_lead_time_s"])
        if (start_s - self.clock.now_s) < lead_req - 1e-9:
            res.rejection_reason = (
                f"LEAD_TIME_RULE: start_s={start_s}s is only {start_s - self.clock.now_s:.1f}s ahead of clock "
                f"{self.clock.now_s}s (< required {lead_req:.1f}s)"
            )
            self._transition(res, "REJECTED", res.rejection_reason)
            return res

        # Overlap check against active RESERVED / EXECUTING bookings on the same (station, antenna_id)
        for existing in self.reservations.values():
            if existing.reservation_id == res_id:
                continue
            if existing.station == station and existing.antenna_id == antenna_id and existing.state in ("RESERVED", "EXECUTING"):
                if not (res.occupied_end_s <= existing.occupied_start_s + 1e-9 or res.occupied_start_s >= existing.occupied_end_s - 1e-9):
                    res.rejection_reason = (
                        f"OVERLAP_RULE: conflicts with {existing.reservation_id} "
                        f"[{existing.occupied_start_s}, {existing.occupied_end_s}) on {station} antenna {antenna_id}"
                    )
                    self._transition(res, "REJECTED", res.rejection_reason)
                    return res

        self._transition(res, "RESERVED", f"Accepted on {station} antenna {antenna_id}")
        return res

    def cancel_reservation(self, reservation_id: str) -> bool:
        """Cancel a reservation. Idempotent: cancelling twice does not crash or duplicate log entries."""
        res = self.reservations.get(reservation_id)
        if res is None:
            return False
        if res.state == "CANCELLED":
            return False
        if res.state in ("COMPLETED", "FAILED", "REJECTED"):
            return False
        self._transition(res, "CANCELLED", f"Reservation {reservation_id} cancelled at t={self.clock.now_s}s")
        return True

    def advance_to(self, target_s: float) -> float:
        """Advance simulated clock to target_s, processing every state transition in chronological order."""
        target = float(target_s)
        if target < self.clock.now_s - 1e-9:
            raise ValueError(f"Cannot move simulated clock backward: {target} < {self.clock.now_s}")

        while True:
            cur = self.clock.now_s
            next_event_t = target

            # Periodic onboard data batch generation
            if self._next_periodic_batch_s <= next_event_t + 1e-9 and self._next_periodic_batch_s > cur + 1e-9:
                next_event_t = min(next_event_t, self._next_periodic_batch_s)

            # Station outage boundary events
            for st in self.stations.values():
                for s_out, e_out in st.outages:
                    if cur + 1e-9 < s_out <= next_event_t + 1e-9:
                        next_event_t = min(next_event_t, s_out)
                    if cur + 1e-9 < e_out <= next_event_t + 1e-9:
                        next_event_t = min(next_event_t, e_out)

            # Reservation start/end events
            for res in self.reservations.values():
                if res.state == "RESERVED" and cur + 1e-9 < res.start_s <= next_event_t + 1e-9:
                    next_event_t = min(next_event_t, res.start_s)
                elif res.state == "EXECUTING" and cur + 1e-9 < res.end_s <= next_event_t + 1e-9:
                    next_event_t = min(next_event_t, res.end_s)

            self.clock.advance_to(next_event_t)
            t_now = self.clock.now_s

            # 1. Periodic data generation
            if abs(t_now - self._next_periodic_batch_s) <= 1e-9:
                for sat in self.satellites.values():
                    sat.add_batch(created_s=t_now, size_mb=float(self.config["periodic_batch_mb"]), urgent=False)
                self._next_periodic_batch_s += float(self.config["periodic_batch_interval_s"])

            # 2. Update station online/offline state at t_now
            for st_name, st in self.stations.items():
                if st.is_online_at(t_now):
                    self._apply_station_online(st_name, at_time_s=t_now)
                else:
                    self._apply_station_offline(st_name, at_time_s=t_now)

            # 3. Complete any EXECUTING reservations whose end_s <= t_now
            for res in sorted(self.reservations.values(), key=lambda r: (r.end_s, r.reservation_id)):
                if res.state == "EXECUTING" and res.end_s <= t_now + 1e-9:
                    self._complete_reservation(res)

            # 4. Start or fail any RESERVED reservations whose start_s <= t_now
            for res in sorted(self.reservations.values(), key=lambda r: (r.start_s, r.reservation_id)):
                if res.state == "RESERVED" and res.start_s <= t_now + 1e-9:
                    st = self.stations[res.station]
                    if not st.is_online_at(t_now):
                        self._fail_reservation(res, at_time_s=t_now, reason="STATION_OFFLINE_AT_AOS")
                    else:
                        self._transition(
                            res,
                            "EXECUTING",
                            f"Pass started on {res.station} antenna {res.antenna_id}",
                            at_time_s=t_now,
                        )
                        if res.end_s <= t_now + 1e-9:
                            self._complete_reservation(res)

            if abs(t_now - target) <= 1e-9:
                break

        return self.clock.now_s

    def summary_metrics(self, horizon_end_s: float | None = None) -> dict[str, Any]:
        """Extract all evaluation metrics directly from the twin's event log and satellite state."""
        t_eval = float(self.config["horizon_s"] if horizon_end_s is None else horizon_end_s)
        completed = [r for r in self.reservations.values() if r.state == "COMPLETED"]
        failed = [r for r in self.reservations.values() if r.state == "FAILED"]
        cancelled = [r for r in self.reservations.values() if r.state == "CANCELLED"]
        rejected = [r for r in self.reservations.values() if r.state == "REJECTED"]

        # Partial data from mid-pass failures is also counted in delivered volume
        all_exec_or_done = completed + failed
        total_mb = round(sum(r.delivered_data_mb for r in all_exec_or_done), 2)
        total_mbit = round(sum(r.delivered_data_mbit for r in all_exec_or_done), 2)
        total_val = round(sum(r.delivered_value for r in all_exec_or_done), 4)
        usable_min = round(sum(r.usable_time_s for r in all_exec_or_done) / 60.0, 2)

        oldest_ages = {
            sat_name: sat.oldest_undelivered_age_s(t_eval) for sat_name, sat in sorted(self.satellites.items())
        }
        max_latency_s = max(oldest_ages.values()) if oldest_ages else 0.0

        return {
            "windows_completed": len(completed),
            "windows_failed": len(failed),
            "windows_cancelled": len(cancelled),
            "windows_rejected": len(rejected),
            "usable_contact_minutes": usable_min,
            "total_data_delivered_mb": total_mb,
            "total_data_delivered_mbit": total_mbit,
            "total_delivered_value": total_val,
            "oldest_undelivered_age_s": round(max_latency_s, 2),
            "oldest_undelivered_age_min": round(max_latency_s / 60.0, 2),
            "per_satellite_latency_min": {k: round(v / 60.0, 2) for k, v in oldest_ages.items()},
            "event_log_entries": len(self.event_log),
        }
