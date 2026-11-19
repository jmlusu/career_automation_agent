"""Deprecated compatibility shim.

The authoritative implementations moved to:

* :func:`pipeline.scoring.engine.calculate_resume_fit` -- scoring
* :func:`pipeline.services.persistence.update_notion_job` -- Notion upsert

This module no longer contains scoring logic, stage maps, or a Notion client.
It exists only so older scripts that import ``fit_engine`` keep importing. It
performs **no network call at import time** and never requires credentials
until an upsert is actually attempted (ADR-002).

Return types changed during consolidation: ``calculate_resume_fit`` now returns
a :class:`~pipeline.scoring.engine.ScoreResult` and ``update_notion_job`` returns
a :class:`~pipeline.services.persistence.PersistenceResult`, not a raw Notion
page dict. Scripts that consumed the old return shapes must be updated.
"""

from __future__ import annotations

from pathlib import Path

from pipeline.scoring.engine import (
    MANDATORY_FAILURE_CAP,
    MAX_POINTS,
    ScoreResult,
    calculate_resume_fit,
    load_vocabulary,
)
from pipeline.services.persistence import (
    PersistenceResult,
    update_notion_job,
)

__all__ = [
    "MANDATORY_FAILURE_CAP",
    "MAX_POINTS",
    "PersistenceResult",
    "ScoreResult",
    "_extract_resume_keywords",
    "calculate_resume_fit",
    "load_vocabulary",
    "update_notion_job",
]


def _extract_resume_keywords(resume_path: str | Path) -> list[str]:
    """Return vocabulary terms present in the master resume.

    Kept for the legacy inspection scripts. The vocabulary itself comes from
    the single authoritative list, not from a private copy.
    """
    text = Path(resume_path).read_text(encoding="utf-8").lower()
    return [term for term in load_vocabulary() if term in text]
