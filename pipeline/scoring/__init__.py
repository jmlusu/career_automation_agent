"""Resume-fit scoring package.

``pipeline.scoring.engine`` is the single authoritative scoring engine. It
performs scoring only and never touches a database (ADR-002).
"""

from pipeline.scoring.engine import (
    MAX_POINTS,
    ScoreResult,
    calculate_resume_fit,
    load_vocabulary,
)

__all__ = ["MAX_POINTS", "ScoreResult", "calculate_resume_fit", "load_vocabulary"]
