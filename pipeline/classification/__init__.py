"""Industry classification capability.

``engine.py`` is the single authoritative classifier and ``taxonomy.py`` the
single authoritative 20-sector list (Specification Section 2).
"""

from __future__ import annotations

from pipeline.classification.engine import (
    ClassificationResult,
    SectorMatch,
    classify_industry_from_description,
)
from pipeline.classification.taxonomy import INDUSTRY_SECTOR_SET, INDUSTRY_SECTORS

__all__ = [
    "ClassificationResult",
    "INDUSTRY_SECTORS",
    "INDUSTRY_SECTOR_SET",
    "SectorMatch",
    "classify_industry_from_description",
]
