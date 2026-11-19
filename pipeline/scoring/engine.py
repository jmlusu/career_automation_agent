"""Single authoritative resume-fit scoring engine.

This is a *resume-fit* evaluation: it measures how well a vacancy's stated
requirements are evidenced by one candidate's master resume. It is **not** an
employer ATS score and must never be presented as one.

Design rules
------------
* Pure and deterministic: identical inputs always produce an identical score.
  No randomness, no clock, no network, no database.
* The master resume is read-only. It is read, never written.
* The vocabulary comes from ``Keywords/keywords.txt`` (436 consolidated terms).
* Six weighted components make up the score; their earned points sum exactly to
  ``ScoreResult.raw_score`` before the mandatory-failure cap.

Reference: UNIFIED_ARCHITECTURE_SPECIFICATION.md Section 6.2.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

from pipeline.models import QUALIFICATION_BELOW_THRESHOLD, qualification_category

__all__ = [
    "MAX_POINTS",
    "MANDATORY_FAILURE_CAP",
    "DEFAULT_RESUME_PATH",
    "DEFAULT_VOCABULARY_PATH",
    "ScoreResult",
    "calculate_resume_fit",
    "load_vocabulary",
]

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESUME_PATH = PROJECT_ROOT / "Master_Resume" / "Jacob Mlusu Master Resume 2026.md"
DEFAULT_VOCABULARY_PATH = PROJECT_ROOT / "Keywords" / "keywords.txt"

#: Component weights. They sum to 100.
MAX_POINTS: dict[str, int] = {
    "core_skills": 25,
    "experience": 20,
    "responsibilities": 20,
    "seniority": 15,
    "education": 10,
    "domain": 10,
}

#: A confirmed missing mandatory qualification caps the score here.
MANDATORY_FAILURE_CAP = 79

#: Minimum vocabulary volume assumed when judging core-skill coverage. A very
#: thin description that names three technologies cannot demonstrate the same
#: evidence of fit as one that names twenty, so the ratio is damped rather than
#: allowed to saturate at 100%.
_CORE_SKILL_EVIDENCE_FLOOR = 8

#: Tokens that carry no discriminating power when judging a requirement clause.
_GENERIC_REQUIREMENT_TERMS: frozenset[str] = frozenset(
    {
        "ability",
        "applicant",
        "candidate",
        "candidates",
        "competency",
        "competencies",
        "demonstrated",
        "desirable",
        "essential",
        "evidence",
        "excellent",
        "experience",
        "experienced",
        "familiarity",
        "knowledge",
        "mandatory",
        "minimum",
        "must",
        "preferred",
        "proven",
        "qualification",
        "qualifications",
        "required",
        "requirement",
        "requirements",
        "skill",
        "skills",
        "strong",
        "understanding",
        "work",
        "working",
        "year",
        "years",
    }
)

_STOPWORDS: frozenset[str] = frozenset(
    {
        "about",
        "after",
        "also",
        "among",
        "and",
        "any",
        "are",
        "because",
        "been",
        "before",
        "being",
        "between",
        "both",
        "but",
        "can",
        "could",
        "does",
        "each",
        "for",
        "from",
        "has",
        "have",
        "into",
        "its",
        "may",
        "more",
        "most",
        "not",
        "our",
        "over",
        "own",
        "per",
        "shall",
        "should",
        "such",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "under",
        "upon",
        "using",
        "very",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "will",
        "with",
        "within",
        "without",
        "would",
        "you",
        "your",
    }
)

#: Broad domain signals used for the domain-relevance component. This is a
#: scoring vocabulary, not the industry taxonomy owned by classification.
_DOMAIN_TERMS: tuple[str, ...] = (
    "agriculture",
    "banking",
    "climate",
    "construction",
    "digital health",
    "education",
    "energy",
    "finance",
    "government",
    "health",
    "humanitarian",
    "insurance",
    "logistics",
    "manufacturing",
    "mining",
    "public sector",
    "telecommunications",
    "water",
)

_DUTY_VERBS: tuple[str, ...] = (
    "build",
    "coordinate",
    "deliver",
    "design",
    "develop",
    "drive",
    "establish",
    "implement",
    "improve",
    "lead",
    "manage",
    "oversee",
    "plan",
    "provide",
    "support",
)

_SENIORITY_BANDS: tuple[tuple[int, tuple[str, ...]], ...] = (
    (6, ("director", "chief", "executive", "ceo", "cto", "cfo", "coo", "vice president")),
    (5, ("manager", "head of")),
    (4, ("senior", "lead", "principal", "architect")),
    (3, ("specialist", "consultant")),
    (2, ("officer", "assistant", "coordinator", "analyst", "associate")),
    (1, ("entry", "junior", "graduate", "intern")),
)

_EDUCATION_BANDS: tuple[tuple[int, tuple[str, ...]], ...] = (
    (4, ("phd", "ph.d", "doctorate", "doctoral")),
    (3, ("master", "masters", "msc", "m.sc", "mba")),
    (2, ("bachelor", "bachelors", "bsc", "b.sc", "degree")),
    (1, ("diploma", "certificate")),
)

_REQUIRED_MARKERS: tuple[str, ...] = (
    "required",
    "must have",
    "must-have",
    "mandatory",
    "essential",
    "minimum qualification",
)

_PREFERRED_MARKERS: tuple[str, ...] = (
    "preferred",
    "desirable",
    "nice to have",
    "nice-to-have",
    "advantage",
    "a plus",
)

#: Clauses that state an eligibility/logistics condition rather than a
#: qualification. They belong to the eligibility gate, so they must never
#: produce a mandatory qualification failure.
_ELIGIBILITY_CLAUSE_MARKERS: tuple[str, ...] = (
    "relocation",
    "relocate",
    "visa",
    "sponsorship",
    "work permit",
    "eligible",
    "citizen",
    "resident",
)

_YEARS_REQUIRED_RE = re.compile(
    r"(\d{1,2})\s*(?:\+|plus)?\s*(?:-|to)?\s*(?:\d{1,2})?\s*years?\b", re.IGNORECASE
)
_YEARS_ANY_RE = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*years?\b", re.IGNORECASE)


@dataclass(frozen=True)
class ScoreResult:
    """Outcome of one resume-fit evaluation.

    ``score`` is the published 0-100 value after the mandatory-failure cap.
    ``raw_score`` is the uncapped sum of the breakdown. ``score_breakdown``
    holds earned points per component and sums to ``raw_score``.
    """

    score: int
    raw_score: int
    matched_competencies: tuple[str, ...]
    missing_competencies: tuple[str, ...]
    required_failures: tuple[str, ...]
    preferred_matches: int
    score_breakdown: dict[str, int]
    mandatory_failure_applied: bool
    qualification_category: str

    def as_dict(self) -> dict[str, Any]:
        """Return the documented output shape (Section 6.2.5)."""
        return {
            "score": self.score,
            "matched_competencies": list(self.matched_competencies),
            "missing_competencies": list(self.missing_competencies),
            "required_failures": list(self.required_failures),
            "preferred_matches": self.preferred_matches,
            "score_breakdown": dict(self.score_breakdown),
            "raw_score": self.raw_score,
            "mandatory_failure_applied": self.mandatory_failure_applied,
            "qualification_category": self.qualification_category,
        }

    def __int__(self) -> int:
        return self.score

    def __float__(self) -> float:
        return float(self.score)


# ---------------------------------------------------------------------------
# Text utilities
# ---------------------------------------------------------------------------


def _contains(text: str, term: str) -> bool:
    """Whole-term, case-insensitive containment check."""
    if not term:
        return False
    pattern = r"(?<![-\w])" + re.escape(term) + r"(?![-\w])"
    return re.search(pattern, text, re.IGNORECASE) is not None


def load_vocabulary(path: str | Path | None = None) -> tuple[str, ...]:
    """Load the authoritative keyword list, preserving file order.

    Blank lines and ``#`` comments are skipped and duplicates removed.
    """
    vocabulary_path = Path(path) if path is not None else DEFAULT_VOCABULARY_PATH
    seen: set[str] = set()
    terms: list[str] = []
    with open(vocabulary_path, "r", encoding="utf-8") as handle:
        for line in handle:
            term = line.strip().lower()
            if not term or term.startswith("#") or term in seen:
                continue
            seen.add(term)
            terms.append(term)
    return tuple(terms)


def _read_resume(path: str | Path | None) -> str:
    resume_path = Path(path) if path is not None else DEFAULT_RESUME_PATH
    if not resume_path.exists():
        raise FileNotFoundError(
            "Master resume not found at {}. The resume is a read-only input.".format(
                resume_path
            )
        )
    return resume_path.read_text(encoding="utf-8")


def _clauses(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[.;\n•]+", text) if part.strip()]


def _content_terms(text: str) -> list[str]:
    """Extract discriminating lower-case tokens from a requirement clause."""
    tokens: list[str] = []
    for token in re.findall(r"[A-Za-z][A-Za-z0-9+#./-]{2,}", text):
        lowered = token.lower().strip(".-/")
        if len(lowered) < 3:
            continue
        if lowered in _STOPWORDS or lowered in _GENERIC_REQUIREMENT_TERMS:
            continue
        if lowered not in tokens:
            tokens.append(lowered)
    return tokens


def _clauses_with_marker(text: str, markers: Iterable[str]) -> list[str]:
    return [
        clause
        for clause in _clauses(text)
        if any(_contains(clause, marker) for marker in markers)
    ]


def _seniority_level(text: str) -> int | None:
    """Return the highest seniority band mentioned in *text*."""
    levels = [
        level
        for level, keywords in _SENIORITY_BANDS
        if any(_contains(text, keyword) for keyword in keywords)
    ]
    return max(levels) if levels else None


def _education_level(text: str) -> int | None:
    best: int | None = None
    for level, keywords in _EDUCATION_BANDS:
        if any(_contains(text, keyword) for keyword in keywords):
            best = level if best is None else max(best, level)
    return best


def _years_required(text: str) -> int | None:
    match = _YEARS_REQUIRED_RE.search(text)
    return int(match.group(1)) if match else None


def _years_evidenced(resume_text: str) -> int | None:
    values = [int(value) for value in _YEARS_ANY_RE.findall(resume_text)]
    return max(values) if values else None


# ---------------------------------------------------------------------------
# Components
# ---------------------------------------------------------------------------


def _score_core_skills(matched: Sequence[str], job_terms: Sequence[str]) -> int:
    if not job_terms:
        return 0
    evidence_base = max(len(job_terms), _CORE_SKILL_EVIDENCE_FLOOR)
    ratio = len(matched) / evidence_base
    return round(MAX_POINTS["core_skills"] * min(ratio, 1.0))


def _score_responsibilities(matched: Sequence[str], job_text: str) -> int:
    duties = [
        clause
        for clause in _clauses(job_text)
        if any(_contains(clause, verb) for verb in _DUTY_VERBS)
    ]
    if not duties:
        # No duties were stated, so there is no responsibility gap to measure.
        return MAX_POINTS["responsibilities"]
    covered = sum(1 for duty in duties if any(_contains(duty, term) for term in matched))
    return round(MAX_POINTS["responsibilities"] * (covered / len(duties)))


def _score_experience(job_text: str, resume_text: str) -> int:
    required = _years_required(job_text)
    evidenced = _years_evidenced(resume_text)
    weight = MAX_POINTS["experience"]
    if required is None:
        # An unstated requirement cannot be failed.
        return weight
    if evidenced is None:
        return 0
    if evidenced >= required:
        return weight
    gap = required - evidenced
    if gap <= 2:
        return round(weight * 0.7)
    if gap <= 5:
        return round(weight * 0.35)
    return 0


def _score_seniority(job_title: str, job_text: str, resume_text: str) -> int:
    weight = MAX_POINTS["seniority"]
    job_level = _seniority_level(job_title) or _seniority_level(job_text)
    # "Executive Assistant" is an assistant role, not an executive one.
    if "assistant" in job_title.lower():
        job_level = 2
    candidate_level = _seniority_level(resume_text)
    if job_level is None:
        return weight
    if candidate_level is None:
        return 0
    gap = abs(job_level - candidate_level)
    if gap == 0:
        return weight
    if gap == 1:
        return round(weight * 0.7)
    if gap == 2:
        return round(weight * 0.4)
    return round(weight * 0.1)


def _score_education(job_text: str, resume_text: str) -> int:
    weight = MAX_POINTS["education"]
    required = _education_level(job_text)
    candidate = _education_level(resume_text)
    if required is None:
        return weight
    if candidate is None:
        return 0
    if candidate >= required:
        return weight
    if candidate == required - 1:
        return round(weight * 0.5)
    return 0


def _score_domain(job_text: str, resume_text: str) -> int:
    weight = MAX_POINTS["domain"]
    job_domains = [term for term in _DOMAIN_TERMS if _contains(job_text, term)]
    if not job_domains:
        return weight
    overlaps = [term for term in job_domains if _contains(resume_text, term)]
    return round(weight * (len(overlaps) / len(job_domains)))


# ---------------------------------------------------------------------------
# Qualification analysis
# ---------------------------------------------------------------------------


def _confirmed_missing(clause: str, resume_text: str) -> bool:
    """Return True only when a requirement has no meaningful resume evidence.

    At least half of a requirement's discriminating terms must be evidenced for
    the requirement to count as met. That keeps different terminology and
    indirect references from triggering a hard failure, while a clause such as
    "Kubernetes and Terraform platform engineering" still fails when the
    candidate has none of it (Section 6.2.4).
    """
    terms = _content_terms(clause)
    if not terms:
        return False
    evidenced = sum(1 for term in terms if _contains(resume_text, term))
    return (evidenced / len(terms)) <= 0.5


def _analyse_qualifications(
    job_text: str,
    resume_text: str,
    required_qualifications: Sequence[str] | None,
    preferred_qualifications: Sequence[str] | None,
) -> tuple[list[str], int]:
    required_clauses = (
        list(required_qualifications)
        if required_qualifications is not None
        else _clauses_with_marker(job_text, _REQUIRED_MARKERS)
    )
    preferred_clauses = (
        list(preferred_qualifications)
        if preferred_qualifications is not None
        else _clauses_with_marker(job_text, _PREFERRED_MARKERS)
    )

    # A clause cannot be both required and preferred; required wins.
    preferred_clauses = [
        clause
        for clause in preferred_clauses
        if clause not in required_clauses
    ]

    def is_qualification(clause: str) -> bool:
        return not any(
            _contains(clause, marker) for marker in _ELIGIBILITY_CLAUSE_MARKERS
        )

    required_clauses = [clause for clause in required_clauses if is_qualification(clause)]
    preferred_clauses = [
        clause for clause in preferred_clauses if is_qualification(clause)
    ]

    failures = [clause for clause in required_clauses if _confirmed_missing(clause, resume_text)]
    preferred_matches = sum(
        1
        for clause in preferred_clauses
        if any(_contains(resume_text, term) for term in _content_terms(clause))
    )
    return failures, preferred_matches


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def calculate_resume_fit(
    job_description: str,
    location: str = "",
    *,
    job_title: str = "",
    resume_path: str | Path | None = None,
    vocabulary_path: str | Path | None = None,
    required_qualifications: Sequence[str] | None = None,
    preferred_qualifications: Sequence[str] | None = None,
) -> ScoreResult:
    """Score how well *job_description* fits the candidate's master resume.

    Parameters
    ----------
    job_description:
        Full vacancy text. Required.
    location:
        Optional location string, included in the match text.
    job_title:
        Optional title, used for seniority detection and included in the text.
    resume_path:
        Master resume markdown. Defaults to the project's read-only master.
    vocabulary_path:
        Keyword list. Defaults to ``Keywords/keywords.txt``.
    required_qualifications / preferred_qualifications:
        Optional explicit clause lists. When omitted they are extracted from the
        description using the required/preferred markers.

    Returns
    -------
    ScoreResult
        Deterministic score, competencies, failures and the component breakdown.
    """
    description = job_description or ""
    vocabulary = load_vocabulary(vocabulary_path)
    resume_text = _read_resume(resume_path)

    job_text = " ".join(part for part in (job_title, description, location) if part)

    job_terms = [term for term in vocabulary if _contains(job_text, term)]
    matched = sorted(term for term in job_terms if _contains(resume_text, term))
    missing = sorted(term for term in vocabulary if not _contains(job_text, term))

    required_failures, preferred_matches = _analyse_qualifications(
        job_text, resume_text, required_qualifications, preferred_qualifications
    )

    breakdown = {
        "core_skills": _score_core_skills(matched, job_terms),
        "experience": _score_experience(job_text, resume_text),
        "responsibilities": _score_responsibilities(matched, job_text),
        "seniority": _score_seniority(job_title, job_text, resume_text),
        "education": _score_education(job_text, resume_text),
        "domain": _score_domain(job_text, resume_text),
    }
    raw_score = sum(breakdown.values())

    mandatory_failure = bool(required_failures)
    score = min(raw_score, MANDATORY_FAILURE_CAP) if mandatory_failure else raw_score
    score = max(0, min(100, int(score)))

    category = qualification_category(score) or QUALIFICATION_BELOW_THRESHOLD

    return ScoreResult(
        score=score,
        raw_score=raw_score,
        matched_competencies=tuple(matched),
        missing_competencies=tuple(missing),
        required_failures=tuple(required_failures),
        preferred_matches=preferred_matches,
        score_breakdown=breakdown,
        mandatory_failure_applied=mandatory_failure,
        qualification_category=category,
    )
