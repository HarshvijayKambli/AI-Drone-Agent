from __future__ import annotations

from datetime import time
from src.models import AlertRecord, FusedFrameEvent


def _is_night_hours(t: time) -> bool:
    """Night window: 22:00 (10 PM) through 05:59 (5:59 AM)."""
    return t >= time(22, 0) or t < time(6, 0)


def evaluate_alert_rules(
    event: FusedFrameEvent,
    counts_for_frame: dict[str, int],
    existing_alert_count: int = 0,
) -> list[AlertRecord]:
    alerts: list[AlertRecord] = []
    t = event.timestamp.time()
    time_str = event.timestamp.strftime("%H:%M")
    desc_lower = event.frame_description.lower()
    activity_lower = event.activity.lower()
    zone_lower = event.zone.lower()

    has_person = "person" in event.detected_objects
    is_loitering = "loiter" in desc_lower or "loiter" in activity_lower or "suspicious" in desc_lower

    # Rule 1: Person loitering near main gate or perimeter at night / midnight
    if has_person and is_loitering and (_is_night_hours(t) or "gate" in zone_lower):
        severity = "CRITICAL" if _is_night_hours(t) else "HIGH"
        idx = existing_alert_count + len(alerts) + 1
        alerts.append(
            AlertRecord(
                alert_id=f"ALT-{idx:03d}",
                timestamp=event.timestamp,
                zone=event.zone,
                severity=severity,
                title=f"Person loitering at {event.zone}",
                message=f"Person loitering at {event.zone}, {time_str}. ({event.frame_description})",
                recommended_action="Dispatch security guard to main gate, zoom drone camera for ID check, and log incident.",
                frame_id=event.frame_id,
            )
        )

    # Rule 2: Any person detected during night hours even if not explicitly labeled loitering
    elif has_person and _is_night_hours(t):
        idx = existing_alert_count + len(alerts) + 1
        alerts.append(
            AlertRecord(
                alert_id=f"ALT-{idx:03d}",
                timestamp=event.timestamp,
                zone=event.zone,
                severity="HIGH",
                title=f"After-hours person detected in {event.zone}",
                message=f"Person detected in {event.zone} during night hours at {time_str}.",
                recommended_action="Verify shift roster and track subject movement across adjacent zones.",
                frame_id=event.frame_id,
            )
        )

    # Rule 3: Unattended package / item detected
    if "package" in event.detected_objects and ("unattended" in desc_lower or "left" in desc_lower or _is_night_hours(t)):
        idx = existing_alert_count + len(alerts) + 1
        alerts.append(
            AlertRecord(
                alert_id=f"ALT-{idx:03d}",
                timestamp=event.timestamp,
                zone=event.zone,
                severity="MEDIUM",
                title=f"Unattended package in {event.zone}",
                message=f"Unattended package spotted in {event.zone} at {time_str}.",
                recommended_action="Keep safe standoff distance, check CCTV/delivery log, and alert facility safety lead.",
                frame_id=event.frame_id,
            )
        )

    # Rule 4: Repeat vehicle entry anomaly (3+ visits in a single patrol)
    vehicle_count = max(
        counts_for_frame.get("blue ford f150", 0),
        counts_for_frame.get("truck", 0),
        counts_for_frame.get("vehicle", 0),
    )
    if vehicle_count >= 3:
        idx = existing_alert_count + len(alerts) + 1
        alerts.append(
            AlertRecord(
                alert_id=f"ALT-{idx:03d}",
                timestamp=event.timestamp,
                zone=event.zone,
                severity="MEDIUM",
                title=f"Repeated vehicle activity in {event.zone}",
                message=f"Vehicle activity observed {vehicle_count} times today; latest at {event.zone}, {time_str}.",
                recommended_action="Cross-check gate pass / dispatch log to confirm authorized repeat trips.",
                frame_id=event.frame_id,
            )
        )

    # Rule 5: Low drone battery warning
    if event.battery_pct <= 20.0:
        idx = existing_alert_count + len(alerts) + 1
        alerts.append(
            AlertRecord(
                alert_id=f"ALT-{idx:03d}",
                timestamp=event.timestamp,
                zone=event.zone,
                severity="LOW",
                title="Drone battery low",
                message=f"Drone battery at {event.battery_pct:.0f}% over {event.zone} at {time_str}.",
                recommended_action="Command drone to return to dock for recharge.",
                frame_id=event.frame_id,
            )
        )

    return alerts