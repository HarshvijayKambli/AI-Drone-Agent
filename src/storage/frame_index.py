from __future__ import annotations

from datetime import time
from src.models import AlertRecord, IndexedFrame


class FrameIndexStore:
    """Stores indexed frames and alerts, supporting queries by object, zone, and time window."""

    def __init__(self) -> None:
        self.frames: list[IndexedFrame] = []
        self.alerts: list[AlertRecord] = []

    def add_frame(self, frame: IndexedFrame) -> None:
        self.frames.append(frame)

    def add_alerts(self, new_alerts: list[AlertRecord]) -> None:
        self.alerts.extend(new_alerts)

    def clear(self) -> None:
        self.frames.clear()
        self.alerts.clear()

    def query_by_object(self, object_query: str) -> list[IndexedFrame]:
        q = object_query.strip().lower()
        if not q:
            return list(self.frames)
        return [
            f
            for f in self.frames
            if any(q in obj.lower() for obj in f.objects)
            or q in f.frame_description.lower()
            or q in f.activity.lower()
        ]

    def query_by_time_range(self, start_t: time, end_t: time) -> list[IndexedFrame]:
        if start_t <= end_t:
            return [f for f in self.frames if start_t <= f.timestamp.time() <= end_t]
        # Handles overnight wrap-around ranges (e.g., 22:00 to 06:00)
        return [f for f in self.frames if f.timestamp.time() >= start_t or f.timestamp.time() <= end_t]

    def search(
        self,
        object_query: str = "",
        zone: str = "ALL",
        start_t: time | None = None,
        end_t: time | None = None,
    ) -> list[IndexedFrame]:
        results = self.query_by_object(object_query)
        if zone and zone.upper() != "ALL":
            z_lower = zone.strip().lower()
            results = [f for f in results if f.zone.lower() == z_lower]
        if start_t is not None and end_t is not None:
            allowed_ids = {f.frame_id for f in self.query_by_time_range(start_t, end_t)}
            results = [f for f in results if f.frame_id in allowed_ids]
        return results