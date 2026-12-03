from plan import validate_checksum, classify_and_resolve

CFG = {
    "tle_max_age_hours": 72, "min_max_elevation_deg": 30.0,
    "pre_aos_margin_s": 60, "post_los_margin_s": 60, "min_inter_pass_gap_s": 10,
}

def test_tle_checksum():
    l1 = "1 57166U 23091A   26322.09172152  .00000216  00000+0  10309-3 0  9996"
    assert validate_checksum(l1) is True
    assert validate_checksum(l1[:-1] + "7") is False
    assert validate_checksum(l1[:10] + "9" + l1[11:]) is False

def test_stale_tle_gives_skipped():
    passes = [{"pass_id": "P_OLD", "norad_id": 57166, "aos_utc": "2026-11-19T10:00:00Z",
               "los_utc": "2026-11-19T10:12:00Z", "max_elevation_deg": 65.0, "tle_age_at_aos_hours": 80.5}]
    res = classify_and_resolve(passes, CFG)
    assert res[0]["status"] == "SKIPPED"
    assert res[0]["skip_reason"] == "tle_stale_or_unavailable"

def test_overlap_keeps_higher_elevation():
    passes = [
        {"pass_id": "P_LOW", "norad_id": 57166, "aos_utc": "2026-11-19T10:00:00Z",
         "los_utc": "2026-11-19T10:12:00Z", "max_elevation_deg": 42.0, "tle_age_at_aos_hours": 5.0},
        {"pass_id": "P_HIGH", "norad_id": 59051, "aos_utc": "2026-11-19T10:05:00Z",
         "los_utc": "2026-11-19T10:17:00Z", "max_elevation_deg": 71.5, "tle_age_at_aos_hours": 5.0},
    ]
    res = {p["pass_id"]: p for p in classify_and_resolve(passes, CFG)}
    assert res["P_HIGH"]["status"] == "SCHEDULED"
    assert res["P_LOW"]["status"] == "SKIPPED"
    assert res["P_LOW"]["skip_reason"] == "overlap_lower_elevation"
