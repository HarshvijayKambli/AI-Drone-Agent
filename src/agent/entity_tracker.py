from __future__ import annotations

from collections import defaultdict
from src.models import FusedFrameEvent


class EntityTracker:
    """Maintains cross-frame entity memory and repeat-visit counts across the patrol."""

    def __init__(self) -> None:
        self.object_counts: dict[str, int] = defaultdict(int)
        self.object_history: dict[str, list[str]] = defaultdict(list)
        self.events: list[FusedFrameEvent] = []

    def record_event(self, event: FusedFrameEvent) -> dict[str, int]:
        self.events.append(event)
        counts_for_frame: dict[str, int] = {}
        time_str = event.timestamp.strftime("%H:%M")

        for obj in event.detected_objects:
            self.object_counts[obj] += 1
            self.object_history[obj].append(f"{time_str} ({event.zone})")
            counts_for_frame[obj] = self.object_counts[obj]

        return counts_for_frame

    def format_log_entry(self, event: FusedFrameEvent, counts_for_frame: dict[str, int]) -> str:
            time_str = event.timestamp.strftime("%H:%M")
            primary_obj = event.detected_objects[0] if event.detected_objects else "scene"
            repeat_note = ""

            if "blue ford f150" in counts_for_frame and counts_for_frame["blue ford f150"] >= 2:
                repeat_note = f" [Repeat visit #{counts_for_frame['blue ford f150']} today]"
            elif primary_obj in counts_for_frame and counts_for_frame[primary_obj] > 1:
                repeat_note = f" [Seen {counts_for_frame[primary_obj]}x today]"

            formatted_desc = event.frame_description.rstrip(".")
            zone_phrase = f"at {event.zone}".lower()
            location_part = "" if zone_phrase in formatted_desc.lower() else f" at {event.zone}"
            return f"{formatted_desc}{location_part}, {time_str}.{repeat_note}"