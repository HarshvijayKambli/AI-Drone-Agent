from __future__ import annotations

import os
from collections import Counter
from src.models import AlertRecord, IndexedFrame

try:
    from google import genai
except ImportError:  # pragma: no cover
    genai = None


def _build_context_digest(frames: list[IndexedFrame], alerts: list[AlertRecord]) -> str:
    frame_lines = [
        f"- {f.frame_id} | {f.time_str} | Zone: {f.zone} | Objects: {', '.join(f.objects) or 'none'} | "
        f"Activity: {f.activity} | Desc: {f.frame_description}"
        for f in frames
    ]
    alert_lines = [
        f"- [{a.severity}] {a.timestamp.strftime('%H:%M')} at {a.zone}: {a.message} -> Action: {a.recommended_action}"
        for a in alerts
    ]
    return "INDEXED FRAMES:\n" + ("\n".join(frame_lines) if frame_lines else "None") + "\n\nALERTS:\n" + (
        "\n".join(alert_lines) if alert_lines else "None"
    )


def _call_gemini(prompt: str, api_key: str | None) -> str | None:
    key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
    if not key or genai is None:
        return None
    try:
        client = genai.Client(api_key=key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        return (response.text or "").strip() or None
    except Exception:
        return None


def generate_one_sentence_summary(
    frames: list[IndexedFrame],
    alerts: list[AlertRecord],
    api_key: str | None = None,
) -> str:
    if not frames:
        return "No patrol frames have been processed yet."

    digest = _build_context_digest(frames, alerts)
    llm_out = _call_gemini(
        "Summarize this drone property patrol in strictly ONE clear, concise sentence mentioning key objects, "
        f"activity, and alerts:\n\n{digest}",
        api_key=api_key,
    )
    if llm_out:
        return llm_out.splitlines()[0].strip()

    obj_counts = Counter(obj for f in frames for obj in f.objects)
    top_objs = ", ".join(f"{k} ({v})" for k, v in obj_counts.most_common(3)) or "routine activity"
    zones = ", ".join(dict.fromkeys(f.zone for f in frames))
    return (
        f"Across {len(frames)} monitored frames in {zones}, the drone observed {top_objs} "
        f"and raised {len(alerts)} security/safety alert(s)."
    )


def answer_follow_up_question(
    question: str,
    frames: list[IndexedFrame],
    alerts: list[AlertRecord],
    api_key: str | None = None,
) -> str:
    q = question.strip()
    if not q:
        return "Please enter a question about the patrol frames, objects, or alerts."
    if not frames:
        return "No frames have been indexed yet. Run or load a simulation first."

    digest = _build_context_digest(frames, alerts)
    llm_out = _call_gemini(
        "You are a Drone Security Analyst Agent. Answer the operator's question accurately using only "
        f"the patrol context below, citing exact timestamps and zones when relevant.\n\n{digest}\n\nQuestion: {q}",
        api_key=api_key,
    )
    if llm_out:
        return llm_out

    q_lower = q.lower()
    obj_counts = Counter(obj for f in frames for obj in f.objects)

    if "object" in q_lower or "what was" in q_lower or "seen" in q_lower or "spotted" in q_lower:
        if not obj_counts:
            return "No distinct objects were logged in the processed frames."
        details = ", ".join(f"{obj} ({cnt}x)" for obj, cnt in obj_counts.most_common())
        return f"Objects detected across the patrol: {details}."

    if "alert" in q_lower or "loiter" in q_lower or "midnight" in q_lower:
        if not alerts:
            return "No alerts were triggered during this patrol."
        return "Triggered alerts: " + " | ".join(a.message for a in alerts)

    if "truck" in q_lower or "f150" in q_lower or "vehicle" in q_lower:
        matches = [
            f for f in frames if any(k in " ".join(f.objects).lower() for k in ("truck", "f150", "vehicle"))
        ]
        if not matches:
            return "No truck or vehicle events were found in the indexed frames."
        return "Vehicle events: " + " | ".join(f"{m.time_str} at {m.zone}: {m.frame_description}" for m in matches)

    matching_frames = [
        f for f in frames if any(word in f"{f.zone} {f.frame_description} {f.activity}".lower() for word in q_lower.split() if len(word) > 3)
    ]
    if matching_frames:
        return "Relevant observations: " + " | ".join(
            f"{m.time_str} ({m.zone}): {m.frame_description}" for m in matching_frames[:4]
        )

    return (
        f"I reviewed {len(frames)} indexed frames and {len(alerts)} alerts. "
        f"Key detected objects include {', '.join(obj_counts.keys()) or 'none'}."
    )