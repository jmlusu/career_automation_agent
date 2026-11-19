"""Eligibility gate - the single authoritative implementation.

Defines the 8 eligibility statuses and ``parse_eligibility_from_description()``.
Every other module imports from here rather than maintaining a copy.

Precedence order (UNIFIED_ARCHITECTURE_SPECIFICATION.md Section 6.1):

1. ``CLOSED_OR_EXPIRED`` - a closure takes absolute precedence.
2. ``NOT_ELIGIBLE`` - explicit exclusions beat any positive wording. This is
   deliberate: the specification states that positive keyword matches must not
   override contradictory restrictions, and several exclusion phrases
   ("malawi residents only") contain the positive phrase as a substring.
3. The five positive statuses, most specific first.
4. ``ELIGIBILITY_UNCLEAR`` when nothing matches.

Matching is case-insensitive and token-aware: a keyword only matches as a whole
term, so a "closed-loop control system" is not mistaken for a closed vacancy.
"""

from __future__ import annotations

import re

__all__ = [
    "ELIGIBILITY_STATUSES",
    "REJECTING_STATUSES",
    "STATUS_KEYWORDS",
    "parse_eligibility_from_description",
    "is_eligible",
    "evidence_for",
]

#: Single authoritative list of the 8 eligibility statuses.
ELIGIBILITY_STATUSES: tuple[str, ...] = (
    "ELIGIBLE_MALAWI",
    "ELIGIBLE_AFRICA",
    "ELIGIBLE_WORLDWIDE",
    "SPONSORSHIP_CONFIRMED",
    "RELOCATION_REQUIRED",
    "ELIGIBILITY_UNCLEAR",
    "NOT_ELIGIBLE",
    "CLOSED_OR_EXPIRED",
)

#: Statuses that stop a job before resume-fit scoring.
REJECTING_STATUSES: frozenset[str] = frozenset({"NOT_ELIGIBLE", "CLOSED_OR_EXPIRED"})

#: Trigger phrases per status. Order is the evaluation precedence order.
STATUS_KEYWORDS: dict[str, tuple[str, ...]] = {
    "CLOSED_OR_EXPIRED": (
        "application closed",
        "closed",
        "expired",
        "position filled",
    ),
    "NOT_ELIGIBLE": (
        "malawians not eligible",
        "malawian citizens excluded",
        "local candidates only",
        "malawi residents only",
        "must be malawian",
        "malawian only",
    ),
    "ELIGIBLE_MALAWI": (
        "malawian citizens",
        "malawian residents",
        "malawian national",
        "encouraged to apply",
        "malawi-based",
        "malawi resident",
    ),
    "ELIGIBLE_AFRICA": (
        "african citizens",
        "african residents",
        "african applicants",
        "africa-based applicants",
        "across africa",
        "southern africa",
        "east africa",
        "west africa",
    ),
    "ELIGIBLE_WORLDWIDE": (
        "worldwide applicants",
        "global applicants",
        "no work visa required",
        "anywhere in the world",
        "anywhere",
        "international applicants",
    ),
    "SPONSORSHIP_CONFIRMED": (
        "visa sponsorship",
        "work visa",
        "sponsorship available",
        "employer sponsorship",
        "sponsor license",
    ),
    "RELOCATION_REQUIRED": (
        "relocation required",
        "must relocate",
        "move to",
        "relocating",
        "relocation package",
    ),
}


def _pattern(keyword: str) -> re.Pattern[str]:
    """Compile a keyword into a whole-term, case-insensitive pattern.

    Hyphens and word characters block a match on both sides, so "closed" does
    not fire on "closed-loop" and "malawi resident" does not fire inside
    "malawi residents only" when that exclusion is evaluated on its own.
    """
    return re.compile(r"(?<![-\w])" + re.escape(keyword) + r"(?![-\w])", re.IGNORECASE)


_PATTERNS: dict[str, tuple[tuple[str, re.Pattern[str]], ...]] = {
    status: tuple((keyword, _pattern(keyword)) for keyword in keywords)
    for status, keywords in STATUS_KEYWORDS.items()
}
_EVALUATION_ORDER: tuple[str, ...] = tuple(STATUS_KEYWORDS)


def _matches(text: str, keywords: tuple[tuple[str, re.Pattern[str]], ...]) -> list[str]:
    return [keyword for keyword, pattern in keywords if pattern.search(text)]


def parse_eligibility_from_description(description: str) -> tuple[str, list[str]]:
    """Parse job description text into an eligibility status and evidence.

    Returns
    -------
    tuple[str, list[str]]
        ``(status, evidence_keywords)`` where ``status`` is one of
        :data:`ELIGIBILITY_STATUSES` and ``evidence_keywords`` are the trigger
        phrases that produced it (empty for ``ELIGIBILITY_UNCLEAR``).
    """
    text = description or ""
    if not text.strip():
        return ("ELIGIBILITY_UNCLEAR", [])

    for status in _EVALUATION_ORDER:
        evidence = _matches(text, _PATTERNS[status])
        if evidence:
            return (status, evidence)

    return ("ELIGIBILITY_UNCLEAR", [])


def is_eligible(status: str) -> bool:
    """Return whether a status may proceed to resume-fit scoring."""
    return status not in REJECTING_STATUSES


def evidence_for(description: str, status: str) -> list[str]:
    """Return the trigger phrases for *status* present in *description*."""
    patterns = _PATTERNS.get(status)
    if patterns is None:
        raise ValueError("Unknown eligibility status: {!r}".format(status))
    return _matches(description or "", patterns)
