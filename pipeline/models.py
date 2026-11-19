"""Canonical job contract, job identity, and the 9-stage lifecycle model.

This module is the single authoritative definition of:

* the canonical job record (:class:`Job`) and its field names,
* URL normalization and deduplication keys,
* stable job identity (``job_id``) and duplicate grouping,
* qualification categories derived from a resume-fit score,
* the 9-stage application lifecycle and its transition rules.

No other module may redefine these values. Notion property names are owned by
``pipeline/services/persistence.py`` (Phase 2), not by this module.

Reference: UNIFIED_ARCHITECTURE_SPECIFICATION.md Sections 4 and 7.
"""

from __future__ import annotations

import hashlib
import urllib.parse
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Iterable, Iterator, Literal, Mapping

__all__ = [
    # canonical contract
    "Job",
    "CANONICAL_FIELDS",
    "validate_job",
    # identity
    "normalize_url",
    "compute_dedup_key",
    "compute_job_id",
    "compute_duplicate_group_id",
    "deduplicate",
    "DedupResult",
    "duplicate_groups",
    # qualification categories
    "QUALIFICATION_BELOW_THRESHOLD",
    "QUALIFICATION_MARGINAL",
    "QUALIFICATION_STRONG",
    "QUALIFICATION_CATEGORIES",
    "qualification_category",
    # lifecycle stages
    "STAGE_DISCOVERED",
    "STAGE_REJECTED",
    "STAGE_BELOW_80",
    "STAGE_REVIEW_80_89",
    "STAGE_DOC_90_PLUS",
    "STAGE_DOCUMENTS_READY",
    "STAGE_AWAITING_APPROVAL",
    "STAGE_PREPARED",
    "STAGE_SUBMITTED",
    "PIPELINE_STAGES",
    "stage_index",
    "stage_for_score",
    "initial_stage",
    # transition rules
    "AUTOMATIC",
    "HUMAN",
    "TransitionRule",
    "TRANSITION_RULES",
    "allowed_transitions",
    "transition_rule",
    # lifecycle state
    "Authorization",
    "LifecycleState",
    "LifecycleError",
    "InvalidTransition",
    "AuthorizationRequired",
]

# ---------------------------------------------------------------------------
# Canonical job data contract (Specification Section 4.1)
# ---------------------------------------------------------------------------

CANONICAL_FIELDS: tuple[str, ...] = (
    "job_id",
    "source_url",
    "original_employer_vacancy_url",
    "source_specific_posting_id",
    "duplicate_group_id",
    "discovery_timestamp",
    "title",
    "company",
    "location",
    "description",
    "search_date",
    "geography",
    "source_type",
    "source_name",
)


@dataclass(frozen=True)
class Job:
    """A single job vacancy in canonical form.

    ``job_id`` and ``duplicate_group_id`` are derived, not stored: they are
    computed from normalized URLs so that they cannot drift from the URLs they
    describe. Any additional keys present in a source record are preserved in
    :attr:`extra` so that downstream consumers never lose information.
    """

    title: str
    company: str
    location: str = ""
    description: str = ""
    source_url: str | None = None
    original_employer_vacancy_url: str | None = None
    source_specific_posting_id: str | None = None
    discovery_timestamp: datetime | None = None
    search_date: date | None = None
    geography: str = "unknown"
    source_type: str = "unknown"
    source_name: str | None = None
    extra: Mapping[str, Any] = field(default_factory=dict, repr=False, compare=False)

    # -- derived identity -------------------------------------------------

    @property
    def job_id(self) -> str:
        """Stable identity hash. Never depends on discovery time."""
        return compute_job_id(self)

    @property
    def duplicate_group_id(self) -> str | None:
        """Group key for the same vacancy seen through multiple source URLs."""
        return compute_duplicate_group_id(self)

    # -- conversion -------------------------------------------------------

    def _raw_mapping(self) -> dict[str, Any]:
        """Return the stored fields only, without derived identity."""
        data = dict(self.extra)
        data.update(
            {
                "source_url": self.source_url,
                "original_employer_vacancy_url": self.original_employer_vacancy_url,
                "source_specific_posting_id": self.source_specific_posting_id,
                "discovery_timestamp": self.discovery_timestamp,
                "title": self.title,
                "company": self.company,
                "location": self.location,
                "description": self.description,
                "search_date": self.search_date,
                "geography": self.geography,
                "source_type": self.source_type,
                "source_name": self.source_name,
            }
        )
        return data

    def to_dict(self) -> dict[str, Any]:
        """Return a plain dict including derived identity fields."""
        data = self._raw_mapping()
        data["job_id"] = compute_job_id(data)
        data["duplicate_group_id"] = compute_duplicate_group_id(data)
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Job":
        """Build a Job from a mapping, preserving keys the contract lacks."""
        extra = {k: v for k, v in data.items() if k not in CANONICAL_FIELDS and not k.startswith("_")}
        return cls(
            title=str(data.get("title") or ""),
            company=str(data.get("company") or ""),
            location=str(data.get("location") or ""),
            description=str(data.get("description") or ""),
            source_url=_clean_optional(data.get("source_url")),
            original_employer_vacancy_url=_clean_optional(
                data.get("original_employer_vacancy_url")
            ),
            source_specific_posting_id=_clean_optional(
                data.get("source_specific_posting_id")
            ),
            discovery_timestamp=_as_datetime(data.get("discovery_timestamp")),
            search_date=_as_date(data.get("search_date")),
            geography=str(data.get("geography") or "unknown"),
            source_type=str(data.get("source_type") or "unknown"),
            source_name=_clean_optional(data.get("source_name")),
            extra=extra,
        )


def _clean_optional(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_datetime(value: Any) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def _as_date(value: Any) -> date | None:
    if value is None or isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _as_mapping(job: Job | Mapping[str, Any]) -> Mapping[str, Any]:
    if isinstance(job, Job):
        return job._raw_mapping()
    if isinstance(job, Mapping):
        return job
    raise TypeError("Expected a Job or a mapping, got {!r}".format(type(job).__name__))


def validate_job(job: Job | Mapping[str, Any]) -> list[str]:
    """Return a list of contract violations; an empty list means valid.

    A record must identify the vacancy (title + company). A URL is strongly
    recommended but not mandatory, because legacy records may lack one.
    """
    data = _as_mapping(job)
    problems: list[str] = []
    if not str(data.get("title") or "").strip():
        problems.append("title is required")
    if not str(data.get("company") or "").strip():
        problems.append("company is required")
    if not data.get("source_url") and not data.get("original_employer_vacancy_url"):
        if not str(data.get("location") or "").strip():
            problems.append(
                "location is required when neither source_url nor "
                "original_employer_vacancy_url is present"
            )
    return problems


# ---------------------------------------------------------------------------
# URL normalization and deduplication (Specification Sections 4.2 - 4.6)
# ---------------------------------------------------------------------------

TRACKING_PARAMETERS: frozenset[str] = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "gclid",
        "fbclid",
        "msclkid",
        "dclid",
    }
)


def normalize_url(url: str | None) -> str:
    """Normalize a job posting URL for consistent comparison.

    * strips surrounding whitespace,
    * lowercases the scheme (host, path and query keep their case),
    * removes a trailing slash from the path,
    * drops known tracking parameters and preserves meaningful ones,
    * drops the fragment.

    URL paths are case-sensitive and are deliberately **not** lowercased.
    """
    if not url:
        return ""
    text = str(url).strip()
    if not text:
        return ""
    parsed = urllib.parse.urlparse(text)
    query_pairs = [
        (name, value)
        for name, value in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        if name not in TRACKING_PARAMETERS
    ]
    return urllib.parse.urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc,
            parsed.path.rstrip("/"),
            parsed.params,
            urllib.parse.urlencode(query_pairs),
            "",
        )
    )


def compute_dedup_key(job: Job | Mapping[str, Any]) -> str:
    """Compute the primary deduplication key for a job.

    Priority order (Specification Section 4.4):

    1. normalized ``source_url`` - primary key, consistent with the Notion page key
    2. normalized ``original_employer_vacancy_url`` when ``source_url`` is absent
    3. ``company|title|location`` for jobs without any URL

    The discovery timestamp never participates in the key.
    """
    data = _as_mapping(job)
    source_url = data.get("source_url")
    if source_url:
        return normalize_url(source_url)

    original_url = data.get("original_employer_vacancy_url")
    if original_url:
        return normalize_url(original_url)

    return "{}|{}|{}".format(
        str(data.get("company") or "").lower().strip(),
        str(data.get("title") or "").lower().strip(),
        str(data.get("location") or "").lower().strip(),
    )


def _is_url_key(key: str) -> bool:
    return key.startswith("http://") or key.startswith("https://")


def _identity_source(job: Job | Mapping[str, Any]) -> str:
    data = _as_mapping(job)
    for field_name in (
        "source_url",
        "original_employer_vacancy_url",
    ):
        value = data.get(field_name)
        if value:
            return normalize_url(value)
    return compute_dedup_key(job)


def compute_job_id(job: Job | Mapping[str, Any]) -> str:
    """Return the stable SHA-256 identity for a job.

    Identity is derived from the normalized source URL. When a record has no
    URL at all, the legacy dedup key is hashed instead so that every record
    still has a stable identity. ``discovery_timestamp`` is never an input.
    """
    return hashlib.sha256(_identity_source(job).encode("utf-8")).hexdigest()


def compute_duplicate_group_id(job: Job | Mapping[str, Any]) -> str | None:
    """Return the group hash for a vacancy seen through a non-canonical URL.

    The group is computed from the normalized ``original_employer_vacancy_url``.
    Returns ``None`` when the record has no original employer URL, or when its
    ``source_url`` *is* the original employer URL (i.e. it is the canonical
    representative of the group).
    """
    data = _as_mapping(job)
    original_url = data.get("original_employer_vacancy_url")
    if not original_url:
        return None
    original = normalize_url(original_url)
    if not original:
        return None
    source_url = data.get("source_url")
    if source_url and normalize_url(source_url) == original:
        return None
    return hashlib.sha256(original.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class DedupResult:
    """Outcome of a deduplication pass.

    ``kept`` are the records to process. ``dropped`` are exact repeats of an
    already-seen URL. ``ambiguous`` pairs are records that share only a legacy
    ``company|title|location`` key: both are preserved and flagged for human
    review, never silently merged (Specification Section 4.5).
    """

    kept: tuple[Job, ...]
    dropped: tuple[Job, ...]
    ambiguous: tuple[tuple[Job, Job], ...]


def deduplicate(jobs: Iterable[Job | Mapping[str, Any]]) -> DedupResult:
    """Remove exact duplicates and flag ambiguous legacy matches.

    Duplicate source URLs are collapsed (first occurrence wins). Records that
    collide only on the legacy ``company|title|location`` fallback are kept and
    reported as ambiguous.
    """
    kept: list[Job] = []
    dropped: list[Job] = []
    ambiguous: list[tuple[Job, Job]] = []
    seen: dict[str, Job] = {}

    for raw in jobs:
        job = raw if isinstance(raw, Job) else Job.from_dict(raw)
        key = compute_dedup_key(job)
        previous = seen.get(key)
        if previous is None:
            seen[key] = job
            kept.append(job)
            continue

        if _is_url_key(key):
            dropped.append(job)
        else:
            ambiguous.append((previous, job))
            kept.append(job)

    return DedupResult(kept=tuple(kept), dropped=tuple(dropped), ambiguous=tuple(ambiguous))


def duplicate_groups(
    jobs: Iterable[Job | Mapping[str, Any]],
) -> dict[str, tuple[Job, ...]]:
    """Group records that share a ``duplicate_group_id``.

    Groups contain every record that carries the id, so callers can present
    "same vacancy, different source" evidence without merging records.
    """
    groups: dict[str, list[Job]] = {}
    for raw in jobs:
        job = raw if isinstance(raw, Job) else Job.from_dict(raw)
        group_id = compute_duplicate_group_id(job)
        if group_id is not None:
            groups.setdefault(group_id, []).append(job)
    return {gid: tuple(members) for gid, members in groups.items()}


# ---------------------------------------------------------------------------
# Qualification categories (Specification Sections 6.2.6 and 7.4)
#
# These are score-derived routing categories. They are NOT lifecycle stages.
# ---------------------------------------------------------------------------

QUALIFICATION_BELOW_THRESHOLD = "Below threshold"
QUALIFICATION_MARGINAL = "Marginal qualifier"
QUALIFICATION_STRONG = "Strong qualifier"

QUALIFICATION_CATEGORIES: dict[str, str] = {
    "<80": QUALIFICATION_BELOW_THRESHOLD,
    "80-89": QUALIFICATION_MARGINAL,
    "90+": QUALIFICATION_STRONG,
}


def qualification_category(score: float | None) -> str | None:
    """Map a 0-100 resume-fit score to its qualification category."""
    if score is None:
        return None
    value = float(score)
    if value < 80:
        return QUALIFICATION_BELOW_THRESHOLD
    if value < 90:
        return QUALIFICATION_MARGINAL
    return QUALIFICATION_STRONG


# ---------------------------------------------------------------------------
# Lifecycle model (Specification Section 7.2)
# ---------------------------------------------------------------------------

STAGE_DISCOVERED = "Jobs discovered"
STAGE_REJECTED = "Jobs rejected during initial matching"
STAGE_BELOW_80 = "Jobs scoring below 80"
STAGE_REVIEW_80_89 = "Jobs held for human review (80-89)"
STAGE_DOC_90_PLUS = "Jobs qualifying for document generation (90+)"
STAGE_DOCUMENTS_READY = "Documents generated and quality-checked"
STAGE_AWAITING_APPROVAL = "Applications awaiting user approval"
STAGE_PREPARED = "Applications prepared and awaiting final submission"
STAGE_SUBMITTED = "Applications submitted by the user"

PIPELINE_STAGES: tuple[str, ...] = (
    STAGE_DISCOVERED,
    STAGE_REJECTED,
    STAGE_BELOW_80,
    STAGE_REVIEW_80_89,
    STAGE_DOC_90_PLUS,
    STAGE_DOCUMENTS_READY,
    STAGE_AWAITING_APPROVAL,
    STAGE_PREPARED,
    STAGE_SUBMITTED,
)

_STAGE_INDEX: dict[str, int] = {stage: index for index, stage in enumerate(PIPELINE_STAGES)}


def stage_index(stage: str) -> int:
    """Return the 1-based position of a stage, raising for unknown names."""
    try:
        return _STAGE_INDEX[stage] + 1
    except KeyError:
        raise ValueError("Unknown pipeline stage: {!r}".format(stage)) from None


def stage_for_score(score: float) -> str:
    """Return the score-derived routing stage (no eligibility applied)."""
    if score < 80:
        return STAGE_BELOW_80
    if score < 90:
        return STAGE_REVIEW_80_89
    return STAGE_DOC_90_PLUS


def initial_stage(score: float, *, eligible: bool) -> str:
    """Return the stage a freshly evaluated job enters.

    Eligibility is decided by ``pipeline/eligibility/gate.py``; this function
    only routes the outcome. Ineligible or closed vacancies enter the rejected
    stage, everything else is routed by score.
    """
    if not eligible:
        return STAGE_REJECTED
    return stage_for_score(score)


# ---------------------------------------------------------------------------
# Transition rules (Specification Section 7.3)
# ---------------------------------------------------------------------------

AUTOMATIC: Literal["automatic"] = "automatic"
HUMAN: Literal["human"] = "human"

AuthorizationKind = Literal["automatic", "human"]


@dataclass(frozen=True)
class TransitionRule:
    """One permitted edge in the lifecycle graph."""

    source: str
    target: str
    authorization: AuthorizationKind

    @property
    def requires_human(self) -> bool:
        return self.authorization == HUMAN


#: Permitted edges.
#:
#: Stage 1 fans out to the four evaluation outcomes. Section 7.2 describes that
#: fan-out in prose ("auto-advance after eligibility + scoring"); the explicit
#: score-to-stage table in Section 6.2.6 defines which outcome applies.
#:
#: Deliberate deviation: Section 7.2 mentions advancing a rejected job to stage
#: 9 as an "archive" action. That is not permitted here, because stage 9 asserts
#: that the candidate submitted an application and would corrupt outcome
#: tracking. Rejected jobs may be reviewed (stage 7) instead.
TRANSITION_RULES: tuple[TransitionRule, ...] = (
    TransitionRule(STAGE_DISCOVERED, STAGE_REJECTED, AUTOMATIC),
    TransitionRule(STAGE_DISCOVERED, STAGE_BELOW_80, AUTOMATIC),
    TransitionRule(STAGE_DISCOVERED, STAGE_REVIEW_80_89, AUTOMATIC),
    TransitionRule(STAGE_DISCOVERED, STAGE_DOC_90_PLUS, AUTOMATIC),
    TransitionRule(STAGE_REJECTED, STAGE_AWAITING_APPROVAL, HUMAN),
    TransitionRule(STAGE_BELOW_80, STAGE_REVIEW_80_89, HUMAN),
    TransitionRule(STAGE_BELOW_80, STAGE_AWAITING_APPROVAL, HUMAN),
    TransitionRule(STAGE_REVIEW_80_89, STAGE_DOC_90_PLUS, HUMAN),
    TransitionRule(STAGE_DOC_90_PLUS, STAGE_DOCUMENTS_READY, AUTOMATIC),
    TransitionRule(STAGE_DOCUMENTS_READY, STAGE_AWAITING_APPROVAL, AUTOMATIC),
    TransitionRule(STAGE_AWAITING_APPROVAL, STAGE_PREPARED, HUMAN),
    TransitionRule(STAGE_PREPARED, STAGE_SUBMITTED, HUMAN),
)

_RULES: dict[tuple[str, str], TransitionRule] = {
    (rule.source, rule.target): rule for rule in TRANSITION_RULES
}


def transition_rule(source: str, target: str) -> TransitionRule | None:
    """Return the rule for an edge, or ``None`` when the edge is not allowed."""
    return _RULES.get((source, target))


def allowed_transitions(stage: str) -> tuple[str, ...]:
    """Return permitted next stages, ordered by lifecycle position."""
    targets = [rule.target for rule in TRANSITION_RULES if rule.source == stage]
    return tuple(sorted(set(targets), key=stage_index))


# ---------------------------------------------------------------------------
# Lifecycle state
# ---------------------------------------------------------------------------


class LifecycleError(Exception):
    """Base class for lifecycle violations."""


class InvalidTransition(LifecycleError):
    """Raised when an edge is not part of the lifecycle graph."""


class AuthorizationRequired(LifecycleError):
    """Raised when a human-gated transition has no matching authorization."""


@dataclass(frozen=True)
class Authorization:
    """Explicit human authorization for one stage transition."""

    target_stage: str
    actor: str
    reason: str
    granted_at: datetime
    evidence: str | None = None

    def __post_init__(self) -> None:
        if self.target_stage not in _STAGE_INDEX:
            raise ValueError("Unknown target stage: {!r}".format(self.target_stage))
        if not self.actor.strip():
            raise ValueError("Authorization requires a named actor")
        if not self.reason.strip():
            raise ValueError("Authorization requires a stated reason")


def _now() -> datetime:
    """Return the current local time (naive, consistent with existing records)."""
    return datetime.now()


@dataclass(frozen=True)
class LifecycleState:
    """Current stage plus deduplicated history for one job.

    Invariants:

    * ``current_stage`` is ``None`` only before the job is recorded.
    * ``current_stage`` is always the last entry of ``history``.
    * ``history`` never repeats a stage.
    * Only edges in :data:`TRANSITION_RULES` may be traversed.
    """

    current_stage: str | None = None
    history: tuple[str, ...] = ()
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.current_stage is None:
            if self.history:
                raise ValueError("A state without a current stage cannot have history")
            return
        if self.current_stage not in _STAGE_INDEX:
            raise ValueError("Unknown pipeline stage: {!r}".format(self.current_stage))
        if not self.history:
            raise ValueError("A state with a current stage must record history")
        if self.history[-1] != self.current_stage:
            raise ValueError(
                "current_stage must be the last recorded history entry "
                "({!r} != {!r})".format(self.history[-1], self.current_stage)
            )
        if len(set(self.history)) != len(self.history):
            raise ValueError("Stage history must be deduplicated")

    @classmethod
    def start(cls, at: datetime | None = None) -> "LifecycleState":
        """Create the initial state for a newly discovered job."""
        return cls(
            current_stage=STAGE_DISCOVERED,
            history=(STAGE_DISCOVERED,),
            updated_at=at or _now(),
        )

    @classmethod
    def restore(
        cls, history: Iterable[str], at: datetime | None = None
    ) -> "LifecycleState":
        """Rebuild state from persisted history (last stage is current)."""
        stages = tuple(history)
        if not stages:
            return cls()
        return cls(current_stage=stages[-1], history=stages, updated_at=at)

    def advance(
        self,
        target: str,
        *,
        authorization: Authorization | None = None,
        at: datetime | None = None,
    ) -> "LifecycleState":
        """Return the state after moving to *target*.

        Re-applying the current stage is a no-op so that repeated pipeline runs
        are idempotent. Any other edge must exist in the transition rules, and
        human-gated edges require a matching :class:`Authorization`.
        """
        if target not in _STAGE_INDEX:
            raise ValueError("Unknown pipeline stage: {!r}".format(target))

        if self.current_stage is None:
            if target != STAGE_DISCOVERED:
                raise InvalidTransition(
                    "An unrecorded job must enter at {!r}, not {!r}".format(
                        STAGE_DISCOVERED, target
                    )
                )
            return LifecycleState(
                current_stage=target, history=(target,), updated_at=at or _now()
            )

        if target == self.current_stage:
            return self

        rule = transition_rule(self.current_stage, target)
        if rule is None:
            raise InvalidTransition(
                "No transition from {!r} to {!r}".format(self.current_stage, target)
            )

        if rule.requires_human:
            if authorization is None:
                raise AuthorizationRequired(
                    "Transition {!r} -> {!r} requires explicit human authorization".format(
                        self.current_stage, target
                    )
                )
            if authorization.target_stage != target:
                raise AuthorizationRequired(
                    "Authorization is for {!r}, not {!r}".format(
                        authorization.target_stage, target
                    )
                )

        history = self.history if target in self.history else self.history + (target,)
        return LifecycleState(
            current_stage=target, history=history, updated_at=at or _now()
        )

    def iter_stages(self) -> Iterator[str]:
        """Yield recorded stages in order."""
        return iter(self.history)
