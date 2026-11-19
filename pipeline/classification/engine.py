"""Single authoritative industry classification engine.

Replaces ``classify_industry_from_description()`` that lived inside the
orchestrator (Specification Section 2 component mapping). The orchestrator now
calls this module; it contains no classification logic of its own.

The classifier is deliberately simple and explainable: it scores each of the 20
taxonomy sectors by how many of that sector's own words appear in the vacancy
text. Matching is token-based, so ``trade`` does not fire on ``trading`` and
``real`` does not fire on ``really``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from pipeline.classification.taxonomy import INDUSTRY_SECTORS, SECTOR_ALIASES

#: Words too common or too short to identify a sector.
_STOPWORDS = frozenset(
    {
        "and",
        "the",
        "for",
        "with",
        "services",
        "service",
        "industries",
        "industry",
        "production",
        "other",
    }
)

_TOKEN_PATTERN = re.compile(r"[a-z0-9+#.]+")

#: Maximum sectors returned (Specification Section 7.1: top 3).
MAX_SECTORS = 3

#: Points awarded per matched sector word, capped at 100.
POINTS_PER_MATCH = 15


@dataclass(frozen=True)
class SectorMatch:
    """One classified sector."""

    name: str
    confidence: int
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class ClassificationResult:
    """The top sectors for a vacancy and everything that was considered."""

    sectors: tuple[SectorMatch, ...]
    all_matches: dict[str, int]

    @property
    def top_sectors(self) -> tuple[str, ...]:
        return tuple(match.name for match in self.sectors)

    @property
    def avg_confidence(self) -> float:
        """Average confidence of the top sectors (0 when none matched)."""
        if not self.sectors:
            return 0.0
        return round(sum(match.confidence for match in self.sectors) / len(self.sectors), 1)

    @property
    def evidence_keywords(self) -> tuple[str, ...]:
        ordered: list[str] = []
        for match in self.sectors:
            for word in match.evidence:
                if word not in ordered:
                    ordered.append(word)
        return tuple(ordered)

    def as_dict(self) -> dict:
        return {
            "sectors": [
                {
                    "name": match.name,
                    "confidence": match.confidence,
                    "evidence": list(match.evidence),
                }
                for match in self.sectors
            ],
            "all_matches": dict(self.all_matches),
            "avg_confidence": self.avg_confidence,
        }


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in _TOKEN_PATTERN.findall((text or "").lower())
        if len(token) > 3 and token not in _STOPWORDS
    }


def _sector_words(sector: str) -> tuple[str, ...]:
    """Return the tokens that identify *sector*, label plus aliases."""
    label_words = _TOKEN_PATTERN.findall(sector.lower())
    aliases = SECTOR_ALIASES.get(sector, ())
    ordered: list[str] = []
    for word in (*label_words, *aliases):
        if len(word) > 3 and word not in _STOPWORDS and word not in ordered:
            ordered.append(word)
    return tuple(ordered)


def classify_industry_from_description(
    description: str, sectors: Iterable[str] = INDUSTRY_SECTORS
) -> ClassificationResult:
    """Return the top three sectors that explain *description*.

    Ties are broken by the taxonomy order, so the result is deterministic.
    """
    present = _tokens(description)
    scored: list[tuple[str, list[str]]] = []

    for sector in sectors:
        matched = [word for word in _sector_words(sector) if word in present]
        if matched:
            scored.append((sector, matched))

    # Stable sort: taxonomy order breaks ties.
    scored.sort(key=lambda item: len(item[1]), reverse=True)
    top = scored[:MAX_SECTORS]

    return ClassificationResult(
        sectors=tuple(
            SectorMatch(
                name=sector,
                confidence=min(len(matched) * POINTS_PER_MATCH, 100),
                evidence=tuple(dict.fromkeys(matched)),
            )
            for sector, matched in top
        ),
        all_matches={sector: len(matched) for sector, matched in scored},
    )


__all__ = [
    "ClassificationResult",
    "MAX_SECTORS",
    "SectorMatch",
    "classify_industry_from_description",
]
