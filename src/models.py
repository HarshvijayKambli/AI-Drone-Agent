from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class TelemetryData(BaseModel):
    timestamp: datetime
    zone: str
    latitude: float
    longitude: float
    altitude_m: float
    battery_pct: float = Field(ge=0.0, le=100.0)


class RawFrameInput(BaseModel):
    frame_id: str
    timestamp: datetime
    zone: str
    latitude: float = 19.0760
    longitude: float = 72.8777
    altitude_m: float = 22.0
    battery_pct: float = 85.0
    frame_description: str
    detected_objects: list[str] = Field(default_factory=list)
    activity: str = "routine observation"


class FusedFrameEvent(BaseModel):
    frame_id: str
    timestamp: datetime
    zone: str
    latitude: float
    longitude: float
    altitude_m: float
    battery_pct: float
    frame_description: str
    detected_objects: list[str]
    activity: str
    summary_context: str


class AlertRecord(BaseModel):
    alert_id: str
    timestamp: datetime
    zone: str
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    title: str
    message: str
    recommended_action: str
    frame_id: str


class IndexedFrame(BaseModel):
    frame_id: str
    timestamp: datetime
    time_str: str
    zone: str
    altitude_m: float
    battery_pct: float
    frame_description: str
    objects: list[str]
    activity: str
    log_entry: str
    repeat_count_today: int = 1
    alerts_triggered: list[str] = Field(default_factory=list)