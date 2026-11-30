"""File-backed handoff queue for manual Browse challenge resolution.

The engine records only request metadata and outcomes. It never reads or
writes credentials, cookies, tokens, or form values.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

PROFILE_DIR = Path(__file__).with_name(".browser-profile")
HANDOFF_QUEUE = PROFILE_DIR / "handoffs.jsonl"
OUTCOMES = {"continued", "timeout", "closed", "cancelled"}


def _append(record: dict, queue_path: Path) -> dict:
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    with queue_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def _records(queue_path: Path) -> list[dict]:
    if not queue_path.exists():
        return []
    out = []
    for line in queue_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def request_handoff(board, unit, url, challenge_type, evidence, deadline,
                    queue_path=HANDOFF_QUEUE):
    """Append a request and return the persisted record."""
    return _append({
        "kind": "request",
        "id": uuid.uuid4().hex,
        "board": str(board),
        "unit": str(unit),
        "url": str(url),
        "challenge_type": str(challenge_type),
        "evidence": str(evidence)[:240],
        "created_at": time.time(),
        "deadline": float(deadline),
    }, Path(queue_path))


def read_pending(queue_path=HANDOFF_QUEUE):
    """Return requests with no outcome record yet."""
    records = _records(Path(queue_path))
    answered = {r["id"] for r in records if r.get("kind") == "outcome"}
    return [r for r in records
            if r.get("kind") == "request" and r.get("id") not in answered]


def write_outcome(request_id, outcome, queue_path=HANDOFF_QUEUE):
    """Append an outcome for a previously written request."""
    if outcome not in OUTCOMES:
        raise ValueError(f"unknown handoff outcome: {outcome}")
    return _append({
        "kind": "outcome",
        "id": str(request_id),
        "outcome": outcome,
        "recorded_at": time.time(),
    }, Path(queue_path))


def wait_for_outcome(request_id, deadline, queue_path=HANDOFF_QUEUE, poll=0.25):
    """Wait until an outcome is recorded or the deadline passes."""
    queue_path = Path(queue_path)
    while True:
        for rec in _records(queue_path):
            if rec.get("kind") == "outcome" and rec.get("id") == str(request_id):
                return rec["outcome"]
        if time.time() >= float(deadline):
            write_outcome(request_id, "timeout", queue_path)
            return "timeout"
        time.sleep(max(0.01, float(poll)))
