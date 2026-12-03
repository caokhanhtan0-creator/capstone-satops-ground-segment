import streamlit as st
import pandas as pd
import numpy as np
import json
import os
from datetime import datetime, timezone
import plotly.graph_objects as go
from status import get_status, freshness_state, overall_banner
from typing import Any

st.set_page_config(page_title="CELESTA Telemetry Health Dashboard", layout="wide")

# Load Limits
@st.cache_data
def load_limits():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(base_dir, "limits.json"), "r", encoding="utf-8") as f:
        return json.load(f)

limits = load_limits()

st.sidebar.title("Data Selection")
base_dir = os.path.dirname(os.path.abspath(__file__))
available_files = [os.path.join(base_dir, "telemetry.csv")]
# test_data/ ships with the repo; TELEMETRY_EXTRA_DIR lets tests add temporary files
for folder in (os.path.join(base_dir, "test_data"), os.environ.get("TELEMETRY_EXTRA_DIR", "")):
    if folder and os.path.isdir(folder):
        available_files.extend(sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".csv")))

stage1_candidate = os.path.abspath(os.path.join(base_dir, "..", "anomaly-scenario", "stages", "stage1.csv"))
if os.path.isfile(stage1_candidate) and stage1_candidate not in available_files:
    available_files.append(stage1_candidate)

selected_file = st.sidebar.selectbox("Select telemetry file::", available_files)

# Streamlit Reload Data
def load_data(file_path):
    try:
        df = pd.read_csv(file_path)
        if df.empty:
            return df
            
        if 'timestamp' in df.columns:
            df['timestamp'] = pd.to_datetime(df['timestamp'], errors='coerce')
            
        return df
    except FileNotFoundError:
        st.error(f"File not found: {file_path}")
        return pd.DataFrame()
    except pd.errors.EmptyDataError:
        st.warning(f"File is empty: {file_path}")
        return pd.DataFrame()
    except pd.errors.ParserError as e:
        st.error(f"CSV Parsing Error in {file_path}: {e}")
        return pd.DataFrame()

df = load_data(selected_file)

st.title("🛰️ CELESTA Satellite Telemetry Health Dashboard")

if df.empty:
    st.error("⚠️ CRITICAL: File is empty or invalid! (NO DATA AVAILABLE)")
    st.stop()

# Ensure DataFrame is sorted by timestamp if valid timestamps exist
if 'timestamp' in df.columns and df['timestamp'].notna().any():
    df = df.sort_values('timestamp')

latest_row = df.iloc[-1]
latest_time = latest_row.get('timestamp', pd.NaT)

now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
fresh_key, time_diff = freshness_state(latest_time, now_utc)
if fresh_key == 'UNKNOWN':
    freshness_state_text = "Timestamp unknown - freshness cannot be assessed"
    time_diff_str = "N/A"
    last_frame_str = "UNKNOWN"
else:
    freshness_state_text = "FRESH 🟢" if fresh_key == 'FRESH' else "STALE 🟠"
    time_diff_str = f"{int(time_diff)} seconds ago" if time_diff < 86400 else "Historical Pass"
    last_frame_str = str(latest_time)

field_statuses = {}
severity_rank = {'OUT_OF_RANGE': 1, 'MARGINAL': 2, 'NO_DATA': 3, 'OK': 4}

summary_data = []

LEGACY_FIELDS = ("reset_count", "vbat_v", "uptime_s", "obc_temp_c")
CAPSTONE_FIELDS = ("batt_v", "bus_current_a", "panel_temp_c", "bus_temp_c", "attitude_rate_dps", "rssi_dbm", "reset_count", "uptime_s")
if "timestamp" not in df.columns and "timestamp_utc" in df.columns:
    df["timestamp"] = df["timestamp_utc"]
selected_fields = CAPSTONE_FIELDS if "batt_v" in df.columns else LEGACY_FIELDS
active_limits = {k: limits[k] for k in selected_fields if k in limits}

for field, config in active_limits.items():
    val = latest_row.get(field, None)
    stat = get_status(field, val, limits)
    field_statuses[field] = stat
    
    # pandas rows hold numpy numbers, so check with is_number rather than isinstance(int, float)
    if pd.notna(val) and pd.api.types.is_number(val):
        if isinstance(val, (int, np.integer)):
            val_str = f"{int(val)}"
        else:
            val_str = f"{float(val):.2f}"
    else:
        val_str = "NO DATA"
    
    sym_map = {
        'OK': '✅ OK',
        'MARGINAL': '⚠️ MARGINAL',
        'OUT_OF_RANGE': '🚨 OUT OF RANGE',
        'NO_DATA': '⚪ NO DATA'
    }
    
    summary_data.append({
        'Field': field,
        'Value': f"{val_str} {config['unit']}" if val_str != "NO DATA" else f"NO DATA {config['unit']}",
        'Status': sym_map[stat],
        'Raw_Status': stat,
        'Nominal Band': f"{config['nominal_low']} ~ {config['nominal_high']} {config['unit']}",
        'Outer Band': f"{config['outer_low']} ~ {config['outer_high']} {config['unit']}",
        'Source': config['source']
    })

# 1. Overall Status Banner
worst_status = min(field_statuses.values(), key=lambda x: severity_rank[x])

level, banner_text = overall_banner(worst_status, fresh_key)
getattr(st, level)(banner_text)


def render_anomaly_assistant_panel(
    *,
    incident_id: str | None,
    csv_path: str,
    start_utc: str | None,
    end_utc: str | None,
    flags: list[dict] | None,
    other_flags: list[dict] | None = None,
    command_log_path: str | None = None,
    baseline_path: str | None = None,
    detector_no_data: bool = False,
    assistant_runner: Any = None,
    packet_builder: Any = None,
    repo_root: str | None = None,
) -> dict[str, Any]:
    """Render the AI Anomaly Assistant panel below the status banner with one button."""
    st.subheader("AI Anomaly Assistant (Advisory)")

    if not incident_id or not flags:
        st.caption("State: no incident")
        st.info("No incident detected in the current window.")
        return {"state": "no_incident", "calls": 0}

    if detector_no_data:
        st.caption("State: NO_DATA")
        st.warning("Detector reports NO_DATA for this incident; assistant explanation skipped.")
        return {"state": "no_data", "calls": 0}

    import sys as _sys
    _repo = repo_root or os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    _asst_dir = os.path.join(_repo, "anomaly-assistant")
    if _asst_dir not in _sys.path:
        _sys.path.insert(0, _asst_dir)

    import client as _asst_client
    from evidence import build_evidence_packet as _default_build_packet

    build_fn = packet_builder or _default_build_packet
    run_fn = assistant_runner or _asst_client.run_assistant

    packet = build_fn(
        incident_id=incident_id,
        csv_path=csv_path,
        start_utc=start_utc or "2026-10-09T00:00:00Z",
        end_utc=end_utc or "2026-10-09T23:59:59Z",
        flags=flags,
        other_flags=other_flags,
        command_log_path=command_log_path,
        baseline_path=baseline_path,
        root=_repo,
    )
    if not packet:
        st.caption("State: no incident")
        st.info("No incident evidence packet built.")
        return {"state": "no_incident", "calls": 0}

    pkt_hash = _asst_client.compute_packet_hash(packet)
    cache_map = st.session_state.setdefault("anomaly_assistant_cache", {})
    last_failure_map = st.session_state.setdefault("anomaly_assistant_last_failure", {})
    call_counter_key = "anomaly_assistant_call_count"
    st.session_state.setdefault(call_counter_key, 0)

    clicked = st.button("Explain incident", key=f"explain_btn_{pkt_hash[:12]}")
    if clicked and pkt_hash not in cache_map:
        outcome = run_fn(packet)
        st.session_state[call_counter_key] = int(st.session_state[call_counter_key]) + 1
        # Cache accepted and rejected replies (the model answered), but NEVER transport/API failures
        if outcome.get("status") in {"accepted", "rejected"} and outcome.get("reply") is not None:
            cache_map[pkt_hash] = outcome
            last_failure_map.pop(pkt_hash, None)
        else:
            last_failure_map[pkt_hash] = outcome

    active_outcome = cache_map.get(pkt_hash) or last_failure_map.get(pkt_hash)
    if active_outcome is None:
        st.caption("State: ready (evidence packet built; awaiting click)")
        return {
            "state": "building_evidence",
            "packet_hash": pkt_hash,
            "calls": int(st.session_state[call_counter_key]),
        }

    status = active_outcome.get("status")
    failure_reason = active_outcome.get("failure_reason")
    validation = active_outcome.get("validation") or {}
    reply = active_outcome.get("reply")

    if failure_reason in {
        "missing_key",
        "daily_cap_reached",
        "timeout",
        "rate_limit",
        "connection_error",
        "api_error",
        "invalid_json",
        "max_tokens",
        "refusal",
    } or status == "failed":
        st.caption("State: model unavailable")
        st.warning(f"Model unavailable ({failure_reason}). Raw detector flags remain authoritative below.")
        st.json(flags)
        return {"state": "model_unavailable", "calls": int(st.session_state[call_counter_key])}

    if status == "rejected" or (validation and not validation.get("accepted", True)):
        st.caption("State: reply rejected")
        st.error("Assistant reply rejected by validator; raw reply text is withheld.")
        for v in validation.get("violations", []):
            st.write(f"- {v.get('rule')}: {v.get('reason')}")
        return {"state": "reply_rejected", "calls": int(st.session_state[call_counter_key])}

    if reply:
        st.caption("State: reply accepted")
        st.markdown("**AI Draft Explanation** (advisory only; verify against raw telemetry)")
        st.write(reply.get("summary", ""))
        ev_lookup = {e.get("id"): e for e in packet.get("evidence", []) if e.get("id")}
        for obs in reply.get("observations", []):
            st.write(f"- {obs.get('text', '')}")
            for eid in obs.get("evidence_ids", []):
                with st.expander(f"Evidence {eid}"):
                    st.json(ev_lookup.get(eid, {"id": eid, "note": "not found"}))
        return {"state": "reply_accepted", "calls": int(st.session_state[call_counter_key])}

    st.caption("State: ready (evidence packet built; awaiting click)")
    return {"state": "building_evidence", "calls": int(st.session_state[call_counter_key])}


def _render_dashboard_assistant_section(df: pd.DataFrame, selected_csv: str, base_directory: str) -> None:
    """Connect health_check flag adapter to the advisory assistant panel on the live dashboard."""
    import sys as _sys
    _repo = os.path.abspath(os.path.join(base_directory, ".."))
    _asst_dir = os.path.join(_repo, "anomaly-assistant")
    if _asst_dir not in _sys.path:
        _sys.path.insert(0, _asst_dir)

    from flag_adapter import select_incident_context

    ctx = select_incident_context(df, selected_csv, root=_repo)
    cmd_log = None
    sel_dir = os.path.dirname(os.path.abspath(selected_csv))
    stage_cmd = os.path.join(sel_dir, "command_log_stage1.csv")
    if os.path.basename(selected_csv) == "stage1.csv" and os.path.isfile(stage_cmd):
        cmd_log = stage_cmd

    if ctx.get("baseline"):
        st.caption(
            f"Incident = earliest detector flag. Detector baseline: {ctx['baseline']}. "
            f"Other flags outside the packet window: {ctx.get('flags_outside_window', 0)}."
        )

    render_anomaly_assistant_panel(
        incident_id=ctx["incident_id"],
        csv_path=selected_csv,
        start_utc=ctx["start_utc"],
        end_utc=ctx["end_utc"],
        flags=ctx["flags"],
        other_flags=ctx["other_flags"],
        command_log_path=cmd_log,
        baseline_path=ctx.get("baseline"),
        detector_no_data=ctx["detector_no_data"],
        repo_root=_repo,
    )


_render_dashboard_assistant_section(df, selected_file, base_dir)


# Freshness Bar
col1, col2, col3 = st.columns(3)
col1.metric("Last Frame Time", last_frame_str)
col2.metric("Elapsed Time", time_diff_str)
col3.metric("Data Freshness State", freshness_state_text)

st.markdown("---")

# 2. Sort Summary Table by Severity
summary_df = pd.DataFrame(summary_data)
summary_df['rank'] = summary_df['Raw_Status'].map(severity_rank)
summary_df = summary_df.sort_values('rank').drop(columns=['rank', 'Raw_Status'])

st.subheader("📊 Telemetry Summary Table (Sorted by Severity)")
st.dataframe(summary_df, width='stretch')

st.markdown("---")
st.subheader("📈 Telemetry Trend Charts with Limit Bands")

for field, config in active_limits.items():
    fig = go.Figure()
    
    if field in df.columns:
        valid_df = df.dropna(subset=[field])
        has_ts = 'timestamp' in valid_df.columns and valid_df['timestamp'].notna().any()
        x_data = valid_df['timestamp'] if has_ts else valid_df.index
        fig.add_trace(go.Scatter(x=x_data, y=valid_df[field], mode='lines+markers', name=field))
    
    # Outer Band
    fig.add_hrect(y0=config['outer_low'], y1=config['outer_high'], fillcolor="yellow", opacity=0.1, line_width=0, annotation_text="Outer Limit Band")
    # Nominal Band
    fig.add_hrect(y0=config['nominal_low'], y1=config['nominal_high'], fillcolor="green", opacity=0.2, line_width=0, annotation_text="Nominal Band")
    
    fig.update_layout(title=f"{field.upper()} Trend ({config['unit']})", xaxis_title="Timestamp", yaxis_title=config['unit'])
    st.plotly_chart(fig, width='stretch', key=f'trend_chart_{field}')