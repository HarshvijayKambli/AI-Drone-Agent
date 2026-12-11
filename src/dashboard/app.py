from __future__ import annotations

import json
import sys
from datetime import datetime, time
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.agent.alert_rules import evaluate_alert_rules
from src.agent.entity_tracker import EntityTracker
from src.agent.semantic_analyst import answer_follow_up_question, generate_one_sentence_summary
from src.ingestion.context_fusion import fuse_telemetry_and_frame
from src.models import IndexedFrame, RawFrameInput
from src.storage.frame_index import FrameIndexStore

SAMPLE_DATA_PATH = ROOT_DIR / "data" / "simulated_patrol.json"

SCENARIO_PRESETS: dict[str, dict] = {
    "Midnight Gate Intrusion": {
        "time_str": "00:15",
        "zone": "main gate",
        "description": "Person loitering near main gate and testing perimeter latch.",
        "activity": "loitering",
        "altitude_m": 16.0,
        "battery_pct": 78.0,
    },
    "3rd Truck Visit Today": {
        "time_str": "19:20",
        "zone": "garage",
        "description": "Blue Ford F150 entered garage again for third visit today.",
        "activity": "vehicle entry",
        "altitude_m": 20.0,
        "battery_pct": 62.0,
    },
    "Low Battery Return-to-Dock": {
        "time_str": "21:10",
        "zone": "east yard",
        "description": "Routine perimeter sweep over east yard storage area.",
        "activity": "routine patrol",
        "altitude_m": 24.0,
        "battery_pct": 15.0,
    },
}


def _load_sample_frames() -> list[RawFrameInput]:
    if not SAMPLE_DATA_PATH.exists():
        return []
    payload = json.loads(SAMPLE_DATA_PATH.read_text(encoding="utf-8"))
    return [RawFrameInput.model_validate(item) for item in payload]


def _init_state() -> None:
    if "initialized" in st.session_state:
        return

    st.session_state.initialized = True
    st.session_state.tracker = EntityTracker()
    st.session_state.index_store = FrameIndexStore()
    st.session_state.logs: list[str] = []
    st.session_state.qa_history: list[tuple[str, str]] = []
    st.session_state.custom_counter = 8

    for raw in _load_sample_frames():
        _ingest_single_frame(raw)


def _ingest_preset(preset_name: str) -> None:
    preset = SCENARIO_PRESETS[preset_name]
    parsed_t = datetime.strptime(preset["time_str"], "%H:%M").time()
    ts = datetime(2026, 12, 10, parsed_t.hour, parsed_t.minute)
    idx = st.session_state.custom_counter
    st.session_state.custom_counter += 1
    raw = RawFrameInput(
        frame_id=f"FRM-{idx:03d}",
        timestamp=ts,
        zone=preset["zone"],
        altitude_m=preset["altitude_m"],
        battery_pct=preset["battery_pct"],
        frame_description=preset["description"],
        activity=preset["activity"],
    )
    _ingest_single_frame(raw)


def _ingest_single_frame(raw: RawFrameInput) -> None:
    tracker: EntityTracker = st.session_state.tracker
    store: FrameIndexStore = st.session_state.index_store

    fused = fuse_telemetry_and_frame(raw)
    counts = tracker.record_event(fused)
    log_line = tracker.format_log_entry(fused, counts)
    new_alerts = evaluate_alert_rules(
        fused,
        counts_for_frame=counts,
        existing_alert_count=len(store.alerts),
    )

    indexed = IndexedFrame(
        frame_id=fused.frame_id,
        timestamp=fused.timestamp,
        time_str=fused.timestamp.strftime("%H:%M"),
        zone=fused.zone,
        altitude_m=fused.altitude_m,
        battery_pct=fused.battery_pct,
        frame_description=fused.frame_description,
        objects=fused.detected_objects,
        activity=fused.activity,
        log_entry=log_line,
        repeat_count_today=max(counts.values(), default=1),
        alerts_triggered=[a.alert_id for a in new_alerts],
    )

    store.add_frame(indexed)
    store.add_alerts(new_alerts)
    st.session_state.logs.append(log_line)


def _reset_simulation() -> None:
    st.session_state.tracker = EntityTracker()
    st.session_state.index_store = FrameIndexStore()
    st.session_state.logs = []
    st.session_state.qa_history = []
    st.session_state.custom_counter = 8
    for raw in _load_sample_frames():
        _ingest_single_frame(raw)


def main() -> None:
    st.set_page_config(
        page_title="SentinelDock — Drone Security Analyst Agent",
        page_icon="🚁",
        layout="wide",
    )
    _init_state()

    store: FrameIndexStore = st.session_state.index_store
    tracker: EntityTracker = st.session_state.tracker

    st.title("🚁 SentinelDock — Drone Security Analyst Agent")
    st.caption(
        "Docked property drone prototype fusing simulated telemetry + video frames, cross-frame memory, "
        "rule alerts, frame indexing, and Q&A."
    )

    with st.sidebar:
        st.header("Agent & Simulation Controls")
        api_key = st.text_input(
            "Optional Gemini API Key (uses smart local fallback if blank)",
            type="password",
            help="Leave blank to run with zero external API keys; enter a Gemini key for LLM-generated summary & Q&A.",
        )

        col_r1, col_r2 = st.columns(2)
        with col_r1:
            if st.button("Reset Patrol", width="stretch"):
                _reset_simulation()
                st.rerun()
        with col_r2:
            if st.button("Clear All", width="stretch"):
                tracker.object_counts.clear()
                tracker.object_history.clear()
                tracker.events.clear()
                store.clear()
                st.session_state.logs = []
                st.session_state.qa_history = []
                st.rerun()

        st.divider()
        st.subheader("Quick Test Scenarios")
        for preset_label in SCENARIO_PRESETS:
            if st.button(f"▶ {preset_label}", width="stretch"):
                _ingest_preset(preset_label)
                st.rerun()

        st.divider()
        st.subheader("Inject Custom / Emergency Frame")
        with st.form("inject_frame_form", clear_on_submit=True):
            time_input = st.text_input("Time (HH:MM)", value="00:15")
            zone_input = st.selectbox(
                "Zone",
                ["main gate", "garage", "north perimeter", "east yard", "south dock", "perimeter fence"],
            )
            desc_input = st.text_area(
                "Simulated Frame Description",
                value="Person loitering near main gate and testing perimeter latch.",
            )
            activity_input = st.text_input("Activity Label", value="loitering")
            alt_input = st.slider("Altitude (m)", min_value=5.0, max_value=60.0, value=18.0, step=1.0)
            bat_input = st.slider("Battery (%)", min_value=5.0, max_value=100.0, value=82.0, step=1.0)
            submitted = st.form_submit_button("Process Frame", width="stretch")

            if submitted and desc_input.strip():
                try:
                    parsed_t = datetime.strptime(time_input.strip(), "%H:%M").time()
                except ValueError:
                    parsed_t = time(0, 15)

                ts = datetime(2026, 12, 10, parsed_t.hour, parsed_t.minute)
                idx = st.session_state.custom_counter
                st.session_state.custom_counter += 1
                raw = RawFrameInput(
                    frame_id=f"FRM-{idx:03d}",
                    timestamp=ts,
                    zone=zone_input,
                    altitude_m=alt_input,
                    battery_pct=bat_input,
                    frame_description=desc_input.strip(),
                    activity=activity_input.strip() or "custom observation",
                )
                _ingest_single_frame(raw)
                st.success(f"Ingested {raw.frame_id} at {raw.timestamp.strftime('%H:%M')}")
                st.rerun()

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Indexed Frames", len(store.frames))
    m2.metric("Active Alerts", len(store.alerts))
    m3.metric("Unique Object Types", len(tracker.object_counts))
    latest_bat = f"{store.frames[-1].battery_pct:.0f}%" if store.frames else "N/A"
    m4.metric("Latest Drone Battery", latest_bat)

    summary_text = generate_one_sentence_summary(store.frames, store.alerts, api_key=api_key or None)
    st.info(f"**Patrol Summary:** {summary_text}")

    tab_alerts, tab_logs, tab_index, tab_qa, tab_arch = st.tabs(
        [
            "🚨 Alerts & Recommendations",
            "📝 Activity Logs & Entities",
            "🔎 Frame Index Search",
            "💬 Follow-Up Q&A",
            "🏗️ Architecture & Scale",
        ]
    )

    with tab_alerts:
        st.subheader("Security & Safety Alerts")
        if not store.alerts:
            st.success("No alerts triggered.")
        else:
            for alert in reversed(store.alerts):
                badge_map = {
                    "CRITICAL": "🔴 CRITICAL",
                    "HIGH": "🟠 HIGH",
                    "MEDIUM": "🟡 MEDIUM",
                    "LOW": "🔵 LOW",
                }
                badge = badge_map.get(alert.severity, alert.severity)
                with st.container(border=True):
                    st.markdown(f"**{badge} — {alert.title}** (`{alert.timestamp.strftime('%H:%M')}` | `{alert.zone}`)")
                    st.write(alert.message)
                    st.caption(f"**Recommended Action:** {alert.recommended_action}")

    with tab_logs:
        st.subheader("Chronological Patrol Logs")
        for line in st.session_state.logs:
            st.markdown(f"- {line}")

        st.divider()
        st.subheader("Cross-Frame Object Counts")
        if tracker.object_counts:
            df_counts = pd.DataFrame(
                [
                    {
                        "Object": obj,
                        "Total Appearances": cnt,
                        "Seen At": ", ".join(tracker.object_history[obj]),
                    }
                    for obj, cnt in sorted(tracker.object_counts.items(), key=lambda x: (-x[1], x[0]))
                ]
            )
            st.dataframe(df_counts, width="stretch", hide_index=True)

    with tab_index:
        st.subheader("Search Indexed Frames by Object, Zone, or Time")
        c1, c2, c3, c4 = st.columns([2, 1.5, 1, 1])
        with c1:
            obj_q = st.text_input("Object / Keyword", placeholder="e.g., truck, person, package, f150")
        with c2:
            zones = ["ALL"] + sorted({f.zone for f in store.frames})
            zone_q = st.selectbox("Zone", zones)
        with c3:
            start_q = st.time_input("From Time", value=time(0, 0))
        with c4:
            end_q = st.time_input("To Time", value=time(23, 59))

        matched = store.search(
            object_query=obj_q,
            zone=zone_q,
            start_t=start_q,
            end_t=end_q,
        )
        st.caption(f"Showing {len(matched)} matching frame(s)")
        if matched:
            rows = [
                {
                    "Frame ID": f.frame_id,
                    "Time": f.time_str,
                    "Zone": f.zone,
                    "Objects": ", ".join(f.objects),
                    "Activity": f.activity,
                    "Description": f.frame_description,
                    "Log": f.log_entry,
                }
                for f in matched
            ]
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    with tab_qa:
        st.subheader("Ask Follow-Up Questions About This Patrol")
        st.caption("Try: *What objects were in the video?* or *When did the blue Ford F150 arrive?* or *What alerts happened?*")
        question = st.text_input("Your question", key="followup_question_input")
        if st.button("Ask Agent"):
            answer = answer_follow_up_question(question, store.frames, store.alerts, api_key=api_key or None)
            st.session_state.qa_history.append((question, answer))

        for q_item, a_item in reversed(st.session_state.qa_history):
            with st.container(border=True):
                st.markdown(f"**Q:** {q_item}")
                st.markdown(f"**Agent:** {a_item}")

    with tab_arch:
        st.subheader("System Architecture & Production Scaling")
        st.code(
            """
[Simulated Drone Telemetry + Frame Feed]
        │
        ▼
[1. Context Fusion Layer]  ──► Normalizes timestamp, zone, altitude, battery & extracts entities
        │
        ├──► [2a. Entity Tracker] ──► Tracks repeat visits across frames (e.g., Blue Ford F150)
        ├──► [2b. Alert Rules]    ──► Evaluates night loitering, unattended items, repeats & battery
        └──► [2c. Semantic Analyst]► Generates 1-sentence summary & answers follow-up Q&A (Gemini / fallback)
        │
        ▼
[3. Frame Index Store]     ──► Indexed by timestamp, zone & detected objects
        │
        ▼
[4. Streamlit Dashboard]   ──► Live alerts, patrol logs, frame search, Q&A & scenario presets
            """,
            language="text",
        )
        st.markdown(
            """
- **Real Drone Feed:** Replace simulated text frames/telemetry with live RTSP/WebRTC video + MAVLink telemetry streamed over MQTT/Kafka.
- **Vision-Language / Detection:** Run edge/cloud vision models (e.g., YOLO + a lightweight VLM) to turn raw video frames into structured descriptions and bounding-box metadata.
- **Scale & Persistence:** Upgrade the in-memory index to PostgreSQL + `pgvector` (or OpenSearch) with object-storage frame snapshots and per-property partitioning.
            """
        )


if __name__ == "__main__":
    main()