"""Resolve and validate one occurrence of reported training."""

import re

from ..schemas import TrainingRecordCreate
from ..training_plans import SessionNotFound
from .schemas import RecordExtraction


def draft_report(state: dict, actor, report_extract, session_details) -> dict:
    message = state.get("user_text") or ""
    prior = dict(state.get("record_fields", {}))
    pending = set(state.get("record_pending", []))
    candidates = [
        {"session_id": item["id"], "focus": item["focus"], "date": item.get("scheduled_date")}
        for plan in state["training_history"] for item in plan["sessions"]
    ]
    base = {"user_text": None, "session_candidates": candidates, "plan_draft": None, "record_draft": None}
    # Require an explicit session ID, even when a candidate lookup returns only one result.
    ids = set(re.findall(
        r"(?:(?:\bsession(?:\s+id)?|場次)\s*#?\s*|練習\s*(?:#|ID\s*#?)\s*)"
        r"(\d{1,10})(?!\d)",
        message,
        re.I,
    ))
    selected = int(next(iter(ids))) if len(ids) == 1 else None
    if selected is not None and not 1 <= selected <= 2147483647:
        selected = None
        pending.add("session_id")
    if len(ids) > 1:
        pending.add("session_id")
    session_id = selected if selected is not None else prior.get("session_id")
    details = None
    if session_id is not None:
        try:
            details = session_details(actor, session_id)
        except SessionNotFound:
            pending.add("session_id")
    if details is not None and selected is not None:
        if selected != prior.get("session_id"):
            prior.pop("activity_results", None)
        prior["session_id"] = selected
        pending.discard("session_id")
    try:
        parsed = RecordExtraction.model_validate(report_extract({
            "message": message, "prior_report": prior, "formal_session": details,
            "session_candidates": candidates,
        }))
    except Exception:
        return {**base, "status": "extraction_error", "message": "無法確認回報內容，請重新說明。"}
    update = parsed.update.model_dump(mode="json", exclude_unset=True, exclude_none=True)
    update.pop("session_id", None)
    # Until a session is identified, preserve only fields whose meaning does not depend on its activities.
    if details is None or "session_id" in pending:
        update.pop("activity_results", None)
    if "activity_results" in update:
        submitted = update["activity_results"]
        ids = [item["activity_id"] for item in submitted]
        expected = {item["activity_id"] for item in details["activities"]}
        if len(ids) != len(set(ids)) or not set(ids) <= expected:
            update.pop("activity_results")
            pending.add("activity_results")
        else:
            merged = {item["activity_id"]: item for item in prior.get("activity_results", [])}
            merged.update({item["activity_id"]: item for item in submitted})
            update["activity_results"] = list(merged.values())
    fields = {**prior, **update}
    if details is not None and not details["activities"]:
        fields.setdefault("activity_results", [])
    pending.difference_update(update)
    pending.update(parsed.ambiguous)
    if details is not None and selected is not None:
        pending.discard("session_id")
    expected = {item["activity_id"] for item in details["activities"]} if details else set()
    actual = [item["activity_id"] for item in fields.get("activity_results", [])]
    if details is not None and (len(actual) != len(set(actual)) or set(actual) != expected):
        pending.add("activity_results")
    required = ("session_id", "performed_on", "actual_minutes", "activity_results")
    missing = [key for key in required if key not in fields or key in pending]
    missing += sorted(pending - set(required))
    base.update(record_fields=fields, record_pending=sorted(pending), missing=missing)
    if missing or details is None:
        prompts = {
            "session_id": "請選擇正式練習的 session ID，例如 session 123。",
            "performed_on": "這次實際練習是哪一天？請提供完整年月日。",
            "actual_minutes": "這一次實際練了幾分鐘？",
            "activity_results": "請逐項確認本次活動是完成、部分完成或未做。",
            "perceived_difficulty": "請確認這次難度（1–5）。",
            "feedback": "請確認這次要保存的心得。",
        }
        return {
            **base, "status": "needs_input", "message": " ".join(prompts[key] for key in missing),
        }
    draft = TrainingRecordCreate.model_validate(fields)
    return {
        **base, "record_draft": draft.model_dump(mode="json"),
        "status": "draft_ready", "draft_version": state.get("draft_version", 0) + 1,
        "message": "已整理本次自述練習回報，請確認後保存。",
    }
