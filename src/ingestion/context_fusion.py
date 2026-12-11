from __future__ import annotations

import re
from src.models import FusedFrameEvent, RawFrameInput, TelemetryData


KNOWN_OBJECT_PATTERNS: list[tuple[str, str]] = [
    (r"\bblue ford f150\b", "blue ford f150"),
    (r"\bford f150\b", "ford f150"),
    (r"\b(truck|pickup)\b", "truck"),
    (r"\b(car|sedan|suv|vehicle)\b", "vehicle"),
    (r"\b(person|man|woman|individual|intruder)\b", "person"),
    (r"\b(drone|quadcopter)\b", "drone"),
    (r"\b(package|box|parcel)\b", "package"),
    (r"\b(dog|animal)\b", "animal"),
]


def extract_objects_from_text(description: str, existing: list[str] | None = None) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()

    for item in existing or []:
        cleaned = item.strip().lower()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            found.append(cleaned)

    lower_desc = description.lower()
    for pattern, label in KNOWN_OBJECT_PATTERNS:
        if re.search(pattern, lower_desc) and label not in seen:
            seen.add(label)
            found.append(label)

    # Collapse generic "truck" if specific "blue ford f150" is present, while keeping both searchable if helpful
    if "blue ford f150" in seen and "truck" not in seen:
        found.append("truck")
        seen.add("truck")

    return found


def fuse_telemetry_and_frame(raw: RawFrameInput) -> FusedFrameEvent:
    telemetry = TelemetryData(
        timestamp=raw.timestamp,
        zone=raw.zone,
        latitude=raw.latitude,
        longitude=raw.longitude,
        altitude_m=raw.altitude_m,
        battery_pct=raw.battery_pct,
    )
    objects = extract_objects_from_text(raw.frame_description, raw.detected_objects)
    time_label = telemetry.timestamp.strftime("%H:%M")
    summary_context = (
        f"[{time_label} | Zone: {telemetry.zone} | Alt: {telemetry.altitude_m:.1f}m | "
        f"Bat: {telemetry.battery_pct:.0f}%] {raw.frame_description.strip()}"
    )

    return FusedFrameEvent(
        frame_id=raw.frame_id,
        timestamp=telemetry.timestamp,
        zone=telemetry.zone,
        latitude=telemetry.latitude,
        longitude=telemetry.longitude,
        altitude_m=telemetry.altitude_m,
        battery_pct=telemetry.battery_pct,
        frame_description=raw.frame_description.strip(),
        detected_objects=objects,
        activity=raw.activity.strip() or "routine observation",
        summary_context=summary_context,
    )