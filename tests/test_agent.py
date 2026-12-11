from datetime import datetime, time
from src.agent.alert_rules import evaluate_alert_rules
from src.agent.entity_tracker import EntityTracker
from src.ingestion.context_fusion import fuse_telemetry_and_frame
from src.models import RawFrameInput
from src.storage.frame_index import FrameIndexStore


def test_truck_logged_and_repeat_visit_tracked():
    tracker = EntityTracker()
    f1 = fuse_telemetry_and_frame(
        RawFrameInput(
            frame_id="T-1",
            timestamp=datetime(2026, 12, 10, 12, 0),
            zone="garage",
            frame_description="Blue Ford F150 spotted at garage.",
        )
    )
    c1 = tracker.record_event(f1)
    log1 = tracker.format_log_entry(f1, c1)
    assert "Blue Ford F150 spotted at garage, 12:00." in log1
    assert c1["blue ford f150"] == 1

    f2 = fuse_telemetry_and_frame(
        RawFrameInput(
            frame_id="T-2",
            timestamp=datetime(2026, 12, 10, 17, 45),
            zone="garage",
            frame_description="Blue Ford F150 entered garage again.",
        )
    )
    c2 = tracker.record_event(f2)
    assert c2["blue ford f150"] == 2


def test_alert_raised_at_midnight_for_loitering():
    event = fuse_telemetry_and_frame(
        RawFrameInput(
            frame_id="T-3",
            timestamp=datetime(2026, 12, 10, 0, 1),
            zone="main gate",
            frame_description="Person loitering near the main gate.",
        )
    )
    alerts = evaluate_alert_rules(event, {"person": 1})
    assert len(alerts) == 1
    assert "Person loitering at main gate, 00:01." in alerts[0].message


def test_frame_index_query_by_object_and_time():
    store = FrameIndexStore()
    from src.models import IndexedFrame

    e1 = fuse_telemetry_and_frame(
        RawFrameInput(
            frame_id="I-1",
            timestamp=datetime(2026, 12, 10, 0, 1),
            zone="main gate",
            frame_description="Person loitering near main gate.",
        )
    )
    e2 = fuse_telemetry_and_frame(
        RawFrameInput(
            frame_id="I-2",
            timestamp=datetime(2026, 12, 10, 12, 0),
            zone="garage",
            frame_description="Blue Ford F150 spotted at garage.",
        )
    )
    store.add_frame(
        IndexedFrame(
            frame_id=e1.frame_id,
            timestamp=e1.timestamp,
            time_str="00:01",
            zone=e1.zone,
            altitude_m=e1.altitude_m,
            battery_pct=e1.battery_pct,
            frame_description=e1.frame_description,
            objects=e1.detected_objects,
            activity=e1.activity,
            log_entry="Person loitering near main gate, 00:01.",
        )
    )
    store.add_frame(
        IndexedFrame(
            frame_id=e2.frame_id,
            timestamp=e2.timestamp,
            time_str="12:00",
            zone=e2.zone,
            altitude_m=e2.altitude_m,
            battery_pct=e2.battery_pct,
            frame_description=e2.frame_description,
            objects=e2.detected_objects,
            activity=e2.activity,
            log_entry="Blue Ford F150 spotted at garage, 12:00.",
        )
    )

    truck_frames = store.query_by_object("truck")
    assert len(truck_frames) == 1
    assert truck_frames[0].frame_id == "I-2"

    noon_frames = store.query_by_time_range(time(11, 0), time(13, 0))
    assert len(noon_frames) == 1
    assert noon_frames[0].frame_id == "I-2"