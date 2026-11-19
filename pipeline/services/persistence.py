"""Single authoritative Notion persistence service.

This module owns every Notion interaction in the pipeline. It is the only place
that knows Notion property names, property types, and option lists
(Specification Sections 7.1 and 7.5).

Design rules enforced here:

* **One current stage.** ``Pipeline Stage`` always holds exactly one value.
  ``Stage History`` accumulates the stages a job has passed through, in order,
  without repetition.
* **Forward only.** A stage never moves backwards, and a human-gated edge is
  never taken automatically. Re-evaluation keeps the current stage when the new
  score would require a human decision or a backward move.
* **No schema drift.** Option values are validated against the authoritative
  lists in :mod:`pipeline.models`, :mod:`pipeline.eligibility.gate`, and
  :mod:`pipeline.classification.taxonomy` before any write.
* **Dry run is real.** In dry-run mode the full decision is computed and logged;
  no client is constructed and no HTTP request is made.
* **Scoring never persists.** The scoring engine has no reference to this
  module (ADR-002).

The client library is imported lazily so this module stays importable and
testable without network access or credentials.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from pipeline.classification.taxonomy import INDUSTRY_SECTOR_SET
from pipeline.eligibility.gate import ELIGIBILITY_STATUSES
from pipeline.models import (
    PIPELINE_STAGES,
    STAGE_DISCOVERED,
    Authorization,
    initial_stage,
    stage_index,
    transition_rule,
)

#: The live database. Overridable through ``NOTION_DATABASE_ID``.
DEFAULT_DATABASE_ID = "41a777b9175f8059ac29dbc1ffddd5aa"

#: Review Status values (Specification Section 7.6).
REVIEW_STATUSES: tuple[str, ...] = (
    "New",
    "Review",
    "Shortlisted",
    "Rejected",
    "Approved to Apply",
    "Applied",
)

#: Existing property that is not part of the canonical mapping. It is preserved
#: and never written by the pipeline; it is listed so schema checks do not flag
#: it as an error.
LEGACY_PRESERVED_PROPERTIES: tuple[str, ...] = ("Archived",)

#: HTTP statuses worth retrying (Specification Section 7.7).
RETRYABLE_STATUSES: frozenset[int] = frozenset({408, 429, 500, 502, 503, 504})

#: Notion rejects rich-text objects longer than this.
MAX_RICH_TEXT_LENGTH = 2000


class PersistenceError(RuntimeError):
    """A non-retryable persistence failure."""


class SchemaMismatchError(PersistenceError):
    """The live schema contradicts the canonical definition."""


def load_local_environment(project_root: str | Path | None = None) -> None:
    """Populate ``os.environ`` from the project ``.env`` when present.

    ``python-dotenv`` searches upward from the *calling file's* directory. When a
    module lives outside the project (tests, temp scripts) that search fails, so
    the path is resolved explicitly here. Real environment variables always win.
    """
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - dotenv is a declared dependency
        return

    root = Path(project_root) if project_root else Path(__file__).resolve().parents[2]
    env_file = root / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=False)


# ---------------------------------------------------------------------------
# Canonical property definitions
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PropertyDefinition:
    """One canonical Notion property."""

    name: str
    type: str
    options: tuple[str, ...] = ()
    number_format: str | None = None

    def notion_schema(self) -> dict[str, Any]:
        """Return the payload used to create this property."""
        if self.type == "multi_select":
            return {
                "multi_select": {
                    "options": [{"name": option} for option in self.options]
                }
            }
        if self.type == "number":
            return {"number": {"format": self.number_format or "number"}}
        return {self.type: {}}


#: The canonical mapping (Specification Section 7.1) plus the separate
#: ``Stage History`` property required by the one-current-stage rule (7.2).
PROPERTY_DEFINITIONS: tuple[PropertyDefinition, ...] = (
    PropertyDefinition("Job Title", "title"),
    PropertyDefinition("Company", "rich_text"),
    PropertyDefinition("Location", "rich_text"),
    PropertyDefinition("Source URL", "url"),
    PropertyDefinition("Overall Score", "number", number_format="number"),
    PropertyDefinition("Eligibility Status", "multi_select", ELIGIBILITY_STATUSES),
    PropertyDefinition(
        "Industry Sector", "multi_select", tuple(sorted(INDUSTRY_SECTOR_SET))
    ),
    PropertyDefinition("Subsector", "rich_text"),
    PropertyDefinition("Job Function", "rich_text"),
    PropertyDefinition("Seniority", "rich_text"),
    PropertyDefinition(
        "Classification Confidence", "number", number_format="percent"
    ),
    PropertyDefinition("Classification Evidence", "rich_text"),
    PropertyDefinition("Pipeline Stage", "multi_select", PIPELINE_STAGES),
    PropertyDefinition("Stage History", "multi_select", PIPELINE_STAGES),
    PropertyDefinition("Search Date", "date"),
    PropertyDefinition("Review Status", "multi_select", REVIEW_STATUSES),
    PropertyDefinition("Application Outcome", "rich_text"),
    PropertyDefinition("Duplicate Group ID", "rich_text"),
)

PROPERTY_DEFINITION_BY_NAME: dict[str, PropertyDefinition] = {
    definition.name: definition for definition in PROPERTY_DEFINITIONS
}


# ---------------------------------------------------------------------------
# Property payload helpers
# ---------------------------------------------------------------------------


def rich_text_payload(value: Any) -> dict[str, Any]:
    """Return a ``rich_text`` payload, truncated to Notion's limit."""
    text = "" if value is None else str(value)
    if len(text) > MAX_RICH_TEXT_LENGTH:
        text = text[: MAX_RICH_TEXT_LENGTH - 1] + "\u2026"
    return {"rich_text": [{"type": "text", "text": {"content": text}}] if text else []}


def title_payload(value: Any) -> dict[str, Any]:
    """Return a ``title`` payload."""
    text = "" if value is None else str(value)
    if len(text) > MAX_RICH_TEXT_LENGTH:
        text = text[: MAX_RICH_TEXT_LENGTH - 1] + "\u2026"
    return {"title": [{"type": "text", "text": {"content": text}}] if text else []}


def multi_select_payload(values: Iterable[str]) -> dict[str, Any]:
    """Return a ``multi_select`` payload preserving order and dropping repeats."""
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return {"multi_select": [{"name": value} for value in seen]}


def date_payload(value: date | datetime | str | None) -> dict[str, Any]:
    """Return a ``date`` payload using ISO ``YYYY-MM-DD``."""
    if value is None:
        return {"date": None}
    if isinstance(value, datetime):
        return {"date": {"start": value.date().isoformat()}}
    if isinstance(value, date):
        return {"date": {"start": value.isoformat()}}
    return {"date": {"start": str(value)}}


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _require_choice(name: str, value: str, allowed: Sequence[str]) -> str:
    if value not in allowed:
        raise ValueError(
            "{} must be one of the {} canonical values; got {!r}".format(
                name, len(allowed), value
            )
        )
    return value


def validate_eligibility_status(value: str) -> str:
    return _require_choice("Eligibility Status", value, ELIGIBILITY_STATUSES)


def validate_pipeline_stage(value: str) -> str:
    return _require_choice("Pipeline Stage", value, PIPELINE_STAGES)


def validate_review_status(value: str) -> str:
    return _require_choice("Review Status", value, REVIEW_STATUSES)


def validate_industry_sectors(values: Sequence[str]) -> tuple[str, ...]:
    """Validate sector names and keep at most the top three.

    Notion creates unknown ``multi_select`` options on write, so an unvalidated
    sector name would silently mutate the live schema.
    """
    ordered: list[str] = []
    for value in values:
        if value not in INDUSTRY_SECTOR_SET:
            raise ValueError(
                "Industry Sector {!r} is not in the 20-sector taxonomy".format(value)
            )
        if value not in ordered:
            ordered.append(value)
    if len(ordered) > 3:
        raise ValueError("Industry Sector accepts at most 3 top sectors")
    return tuple(ordered)


def validate_confidence(value: float | int | None) -> float | None:
    """Validate a 0-100 confidence value.

    ``Classification Confidence`` is a percent-formatted number, and Notion's
    percent format appends a sign to the stored value; it does not rescale it.
    The canonical range is therefore 0-100 (Specification Section 7.6).
    """
    if value is None:
        return None
    number = float(value)
    if not 0 <= number <= 100:
        raise ValueError("Classification Confidence must be between 0 and 100")
    return number


# ---------------------------------------------------------------------------
# Stage resolution
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StageDecision:
    """The outcome of resolving a stage against an existing page."""

    stage: str
    history: tuple[str, ...]
    changed: bool
    blocked_reason: str | None = None


def _clean_history(stages: Iterable[str]) -> tuple[str, ...]:
    """Return known stages in order, without repetition."""
    cleaned: list[str] = []
    for stage in stages:
        if stage in PIPELINE_STAGES and stage not in cleaned:
            cleaned.append(stage)
    return tuple(cleaned)


def resolve_stage(
    target: str,
    *,
    current: str | None,
    history: Sequence[str] = (),
    authorization: Authorization | None = None,
) -> StageDecision:
    """Resolve which stage a job should have after this evaluation.

    A new page simply takes *target*. An existing page only moves when the
    lifecycle model permits the edge and, for human-gated edges, when an
    authorization is present. Otherwise the current stage is kept and the
    reason is reported, so a re-run never regresses a job or approves it by
    accident.
    """
    validate_pipeline_stage(target)
    if current is None:
        cleaned = _clean_history(history)
        if target != STAGE_DISCOVERED and transition_rule(STAGE_DISCOVERED, target):
            # Every job enters through discovery; record it when the target is
            # a legitimate first hop from stage 1.
            cleaned = _clean_history((STAGE_DISCOVERED, *cleaned))
        return StageDecision(
            stage=target, history=_clean_history((*cleaned, target)), changed=True
        )

    validate_pipeline_stage(current)
    cleaned = _clean_history((*history, current))
    if target == current:
        return StageDecision(stage=current, history=cleaned, changed=False)

    rule = transition_rule(current, target)
    if rule is None:
        return StageDecision(
            stage=current,
            history=cleaned,
            changed=False,
            blocked_reason="no permitted transition from {!r} to {!r}".format(
                current, target
            ),
        )
    if rule.requires_human and authorization is None:
        return StageDecision(
            stage=current,
            history=cleaned,
            changed=False,
            blocked_reason="{} -> {} requires human authorization".format(
                current, target
            ),
        )
    if authorization is not None and authorization.target_stage != target:
        return StageDecision(
            stage=current,
            history=cleaned,
            changed=False,
            blocked_reason="authorization is for {!r}, not {!r}".format(
                authorization.target_stage, target
            ),
        )

    return StageDecision(
        stage=target, history=_clean_history((*cleaned, target)), changed=True
    )


# ---------------------------------------------------------------------------
# Page property parsing
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PageState:
    """The parts of an existing page the pipeline needs to reason about."""

    page_id: str
    source_url: str
    current_stage: str | None
    stage_history: tuple[str, ...]
    review_status: tuple[str, ...]

    @property
    def effective_history(self) -> tuple[str, ...]:
        """History, falling back to the single current stage for legacy pages."""
        if self.stage_history:
            return self.stage_history
        return (self.current_stage,) if self.current_stage else ()


def _multi_select_names(prop: Mapping[str, Any] | None) -> tuple[str, ...]:
    if not isinstance(prop, Mapping):
        return ()
    items = prop.get("multi_select")
    if not isinstance(items, list):
        return ()
    return tuple(
        item.get("name", "")
        for item in items
        if isinstance(item, Mapping) and item.get("name")
    )


def parse_page_state(page: Mapping[str, Any]) -> PageState:
    """Read a Notion page into a :class:`PageState`.

    If ``Pipeline Stage`` somehow holds several values, the most advanced one
    wins. That can only happen to a page written by the legacy code; new writes
    always produce exactly one value.
    """
    properties = page.get("properties") or {}
    stages = [
        stage for stage in _multi_select_names(properties.get("Pipeline Stage"))
        if stage in PIPELINE_STAGES
    ]
    current = max(stages, key=stage_index) if stages else None
    source_url = ""
    url_prop = properties.get("Source URL")
    if isinstance(url_prop, Mapping) and url_prop.get("url"):
        source_url = url_prop["url"]
    return PageState(
        page_id=page.get("id", ""),
        source_url=source_url,
        current_stage=current,
        stage_history=_clean_history(
            _multi_select_names(properties.get("Stage History"))
        ),
        review_status=_multi_select_names(properties.get("Review Status")),
    )


# ---------------------------------------------------------------------------
# Property building
# ---------------------------------------------------------------------------


@dataclass
class JobProperties:
    """Inputs required to build a page's properties.

    ``None`` means "leave this property alone" on update and "omit it" on
    create. An empty string clears a free-text property.
    """

    source_url: str
    company: str
    job_title: str
    location: str = ""
    score: float | None = None
    eligibility_status: str | None = None
    stage: str | None = None
    stage_history: Sequence[str] = ()
    industry_sectors: Sequence[str] = ()
    subsector: str | None = None
    job_function: str | None = None
    seniority: str | None = None
    classification_confidence: float | None = None
    classification_evidence: str | Iterable[str] | None = None
    search_date: date | datetime | str | None = None
    review_status: str | None = None
    application_outcome: str | None = None
    duplicate_group_id: str | None = None


def _evidence_text(value: str | Iterable[str]) -> str:
    if isinstance(value, str):
        return value
    return ", ".join(str(item) for item in value if item)


def build_properties(
    job: JobProperties, *, current_stage: str | None = None
) -> dict[str, Any]:
    """Build a Notion ``properties`` payload from validated inputs."""
    properties: dict[str, Any] = {
        "Job Title": title_payload(job.job_title),
        "Company": rich_text_payload(job.company),
        "Source URL": {"url": job.source_url},
    }

    if job.location is not None:
        properties["Location"] = rich_text_payload(job.location)
    if job.score is not None:
        properties["Overall Score"] = {"number": float(job.score)}

    if job.eligibility_status is not None:
        properties["Eligibility Status"] = multi_select_payload(
            (validate_eligibility_status(job.eligibility_status),)
        )

    if job.industry_sectors:
        properties["Industry Sector"] = multi_select_payload(
            validate_industry_sectors(job.industry_sectors)
        )

    for name, value in (
        ("Subsector", job.subsector),
        ("Job Function", job.job_function),
        ("Seniority", job.seniority),
        ("Application Outcome", job.application_outcome),
        ("Duplicate Group ID", job.duplicate_group_id),
    ):
        if value is not None:
            properties[name] = rich_text_payload(value)

    if job.classification_confidence is not None:
        properties["Classification Confidence"] = {
            "number": validate_confidence(job.classification_confidence)
        }
    if job.classification_evidence is not None:
        properties["Classification Evidence"] = rich_text_payload(
            _evidence_text(job.classification_evidence)
        )
    if job.search_date is not None:
        properties["Search Date"] = date_payload(job.search_date)
    if job.review_status is not None:
        properties["Review Status"] = multi_select_payload(
            (validate_review_status(job.review_status),)
        )

    stage = job.stage or current_stage
    if stage is not None:
        validate_pipeline_stage(stage)
        # Exactly one value: the authoritative current stage.
        properties["Pipeline Stage"] = multi_select_payload((stage,))
        properties["Stage History"] = multi_select_payload(
            _clean_history((*job.stage_history, stage))
        )

    return properties


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PersistenceResult:
    """What the persistence service did, or would have done."""

    action: str  # "create" | "update" | "unchanged"
    source_url: str
    page_id: str | None
    stage_before: str | None
    stage_after: str | None
    stage_changed: bool
    dry_run: bool
    blocked_reason: str | None = None
    properties: Mapping[str, Any] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "source_url": self.source_url,
            "page_id": self.page_id,
            "stage_before": self.stage_before,
            "stage_after": self.stage_after,
            "stage_changed": self.stage_changed,
            "dry_run": self.dry_run,
            "blocked_reason": self.blocked_reason,
            "property_names": sorted(self.properties),
        }


@dataclass(frozen=True)
class SchemaDiff:
    """Difference between the canonical schema and the live data source."""

    missing: tuple[str, ...] = ()
    type_mismatches: tuple[tuple[str, str, str], ...] = ()
    missing_options: tuple[tuple[str, tuple[str, ...]], ...] = ()
    extra: tuple[str, ...] = ()

    @property
    def is_clean(self) -> bool:
        return not (
            self.missing or self.type_mismatches or self.missing_options
        )

    def describe(self) -> str:
        lines: list[str] = []
        if self.missing:
            lines.append("create: " + ", ".join(self.missing))
        if self.missing_options:
            lines.append(
                "add options: "
                + "; ".join(
                    "{} += [{}]".format(name, ", ".join(options))
                    for name, options in self.missing_options
                )
            )
        for name, expected, actual in self.type_mismatches:
            lines.append(
                "TYPE MISMATCH {}: expected {} but live schema is {}".format(
                    name, expected, actual
                )
            )
        if self.extra:
            lines.append("preserved (not canonical): " + ", ".join(self.extra))
        return "\n".join(lines) or "schema matches the canonical definition"


# ---------------------------------------------------------------------------
# Persistence service
# ---------------------------------------------------------------------------


class NotionPersistence:
    """The single gateway to the Notion database."""

    def __init__(
        self,
        *,
        database_id: str | None = None,
        token: str | None = None,
        dry_run: bool = False,
        log_path: str | Path | None = None,
        max_attempts: int = 3,
        base_delay: float = 0.5,
        clock: Callable[[], float] = time.sleep,
        client: Any | None = None,
    ) -> None:
        self.database_id = database_id or os.getenv(
            "NOTION_DATABASE_ID", DEFAULT_DATABASE_ID
        )
        self._token = token or os.getenv("NOTION_TOKEN") or os.getenv("notion_api_token")
        self.dry_run = dry_run
        self.max_attempts = max(1, int(max_attempts))
        self.base_delay = base_delay
        self._sleep = clock
        self._client = client
        self._data_source_id: str | None = None
        self.log_path = Path(log_path) if log_path else None
        self.operations: list[dict[str, Any]] = []

    # -- connection --------------------------------------------------------

    @property
    def client(self) -> Any:
        if self._client is None:
            if self.dry_run:
                raise PersistenceError(
                    "Dry-run mode never constructs a Notion client"
                )
            if not self._token:
                raise PersistenceError(
                    "Missing notion_api_token / NOTION_TOKEN in the environment"
                )
            from notion_client import Client

            self._client = Client(auth=self._token, notion_version="2025-09-03")
        return self._client

    def _request(
        self, method: str, path: str, body: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        """Perform one request with bounded exponential backoff."""
        if self.dry_run:
            raise PersistenceError("Dry-run mode must not issue HTTP requests")

        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                return self.client.request(method=method, path=path, body=body)
            except Exception as error:  # narrowed by _is_transient
                if not _is_transient(error) or attempt == self.max_attempts:
                    raise
                last_error = error
                self._sleep(self.base_delay * (2 ** (attempt - 1)))
        raise PersistenceError("request failed: {!r}".format(last_error))

    def resolve_data_source(self) -> str:
        """Return the data source id, fetching it once."""
        if self._data_source_id:
            return self._data_source_id
        database = self._request("get", "databases/{}".format(self.database_id))
        sources = database.get("data_sources") or []
        if not sources:
            raise PersistenceError(
                "Database {} has no data sources".format(self.database_id)
            )
        if len(sources) > 1:
            raise PersistenceError(
                "Database {} has {} data sources; exactly one is required".format(
                    self.database_id, len(sources)
                )
            )
        self._data_source_id = sources[0]["id"]
        return self._data_source_id

    # -- schema ------------------------------------------------------------

    def live_properties(self) -> dict[str, Mapping[str, Any]]:
        data_source = self._request(
            "get", "data_sources/{}".format(self.resolve_data_source())
        )
        return dict(data_source.get("properties") or {})

    def schema_diff(
        self, live: Mapping[str, Mapping[str, Any]] | None = None
    ) -> SchemaDiff:
        live = self.live_properties() if live is None else live
        missing: list[str] = []
        mismatches: list[tuple[str, str, str]] = []
        missing_options: list[tuple[str, tuple[str, ...]]] = []

        for definition in PROPERTY_DEFINITIONS:
            live_property = live.get(definition.name)
            if live_property is None:
                missing.append(definition.name)
                continue
            actual_type = live_property.get("type")
            if actual_type != definition.type:
                mismatches.append((definition.name, definition.type, str(actual_type)))
                continue
            if definition.options:
                config = live_property.get(definition.type) or {}
                existing = tuple(
                    option.get("name", "")
                    for option in config.get("options", [])
                    if option.get("name")
                )
                absent = tuple(
                    option for option in definition.options if option not in existing
                )
                if absent:
                    missing_options.append((definition.name, absent))

        extra = tuple(
            name
            for name in live
            if name not in PROPERTY_DEFINITION_BY_NAME
            and name not in LEGACY_PRESERVED_PROPERTIES
        )
        return SchemaDiff(
            missing=tuple(missing),
            type_mismatches=tuple(mismatches),
            missing_options=tuple(missing_options),
            extra=extra,
        )

    def ensure_schema(
        self, live: Mapping[str, Mapping[str, Any]] | None = None, *, apply: bool = False
    ) -> SchemaDiff:
        """Report or apply additive schema changes.

        Missing properties are created and missing options are appended. A type
        mismatch is never repaired automatically: that would discard data and is
        a human decision.
        """
        live = self.live_properties() if live is None else live
        diff = self.schema_diff(live)
        if diff.type_mismatches:
            raise SchemaMismatchError(
                "Refusing to modify a schema with type mismatches:\n"
                + diff.describe()
            )
        if not apply or diff.is_clean:
            return diff

        patch: dict[str, Any] = {}
        for name in diff.missing:
            definition = PROPERTY_DEFINITION_BY_NAME[name]
            patch[name] = definition.notion_schema()

        for name, absent in diff.missing_options:
            definition = PROPERTY_DEFINITION_BY_NAME[name]
            config = live.get(name, {}).get(definition.type) or {}
            existing = [
                {"name": option.get("name")}
                for option in config.get("options", [])
                if option.get("name")
            ]
            existing_names = {option["name"] for option in existing}
            for option in absent:
                if option not in existing_names:
                    existing.append({"name": option})
            patch[name] = {definition.type: {"options": existing}}

        if patch:
            self._request(
                "patch",
                "data_sources/{}".format(self.resolve_data_source()),
                {"properties": patch},
            )
        return diff

    # -- pages -------------------------------------------------------------

    def find_page(self, source_url: str) -> PageState | None:
        """Return the page whose ``Source URL`` matches, or ``None``."""
        if not source_url:
            return None
        response = self._request(
            "post",
            "data_sources/{}/query".format(self.resolve_data_source()),
            {
                "filter": {
                    "property": "Source URL",
                    "url": {"equals": source_url},
                },
                "page_size": 2,
            },
        )
        results = response.get("results") or []
        if not results:
            return None
        if len(results) > 1:
            raise PersistenceError(
                "{} pages share Source URL {!r}; refusing to guess".format(
                    len(results), source_url
                )
            )
        return parse_page_state(results[0])

    def upsert(
        self,
        job: JobProperties,
        *,
        authorization: Authorization | None = None,
        existing: PageState | None = None,
    ) -> PersistenceResult:
        """Create or update one page, keyed by ``Source URL``.

        In dry-run mode the decision is recorded and nothing is sent.
        """
        if not job.source_url:
            raise ValueError("A job needs a source_url to be persisted")

        if existing is None and not self.dry_run:
            existing = self.find_page(job.source_url)

        target_stage = job.stage
        if target_stage is None:
            if job.score is None:
                raise ValueError("Either stage or score must be provided")
            target_stage = initial_stage(
                job.score, eligible=job.eligibility_status
                not in ("NOT_ELIGIBLE", "CLOSED_OR_EXPIRED")
                if job.eligibility_status
                else True,
            )

        decision = resolve_stage(
            target_stage,
            current=existing.current_stage if existing else None,
            history=existing.effective_history if existing else (),
            authorization=authorization,
        )

        stage_history = decision.history
        properties = build_properties(
            JobProperties(
                source_url=job.source_url,
                company=job.company,
                job_title=job.job_title,
                location=job.location,
                score=job.score,
                eligibility_status=job.eligibility_status,
                stage=decision.stage,
                stage_history=stage_history,
                industry_sectors=job.industry_sectors,
                subsector=job.subsector,
                job_function=job.job_function,
                seniority=job.seniority,
                classification_confidence=job.classification_confidence,
                classification_evidence=job.classification_evidence,
                search_date=job.search_date,
                review_status=job.review_status,
                application_outcome=job.application_outcome,
                duplicate_group_id=job.duplicate_group_id,
            )
        )

        if existing is None:
            action = "create"
        else:
            action = "update"

        result = PersistenceResult(
            action=action,
            source_url=job.source_url,
            page_id=existing.page_id if existing else None,
            stage_before=existing.current_stage if existing else None,
            stage_after=decision.stage,
            stage_changed=decision.changed,
            dry_run=self.dry_run,
            blocked_reason=decision.blocked_reason,
            properties=properties,
        )

        if self.dry_run:
            self._record(result)
            return result

        if existing is None:
            page = self._request(
                "post",
                "pages",
                {
                    "parent": {"data_source_id": self.resolve_data_source()},
                    "properties": properties,
                },
            )
            result = _with_page_id(result, page.get("id"))
        else:
            # Section 7.5: update all properties on every run. The stage and
            # its history were already resolved above, so repeated runs write
            # identical values and never duplicate a stage entry.
            page = self._request(
                "patch", "pages/{}".format(existing.page_id), {"properties": properties}
            )
            result = _with_page_id(result, page.get("id") or existing.page_id)

        self._record(result)
        return result

    # -- logging -----------------------------------------------------------

    def _record(self, result: PersistenceResult) -> None:
        entry = result.summary()
        self.operations.append(entry)
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _with_page_id(result: PersistenceResult, page_id: str | None) -> PersistenceResult:
    if not page_id:
        return result
    return PersistenceResult(
        action=result.action,
        source_url=result.source_url,
        page_id=page_id,
        stage_before=result.stage_before,
        stage_after=result.stage_after,
        stage_changed=result.stage_changed,
        dry_run=result.dry_run,
        blocked_reason=result.blocked_reason,
        properties=result.properties,
    )


def _is_transient(error: BaseException) -> bool:
    """Whether *error* is worth retrying (Section 7.7)."""
    status = getattr(error, "status", None)
    if isinstance(status, int):
        return status in RETRYABLE_STATUSES
    return isinstance(error, (ConnectionError, TimeoutError, OSError)) and not (
        isinstance(error, (FileNotFoundError, PermissionError))
    )


# ---------------------------------------------------------------------------
# The single authoritative upsert entry point (Section 7.5)
# ---------------------------------------------------------------------------


def update_notion_job(
    source_url: str,
    company: str,
    job_title: str,
    location: str = "",
    score: float | None = None,
    eligibility_status: str | None = None,
    industry_sectors: Sequence[str] | None = None,
    classification_evidence: str | Iterable[str] | None = None,
    classification_confidence: float | None = None,
    search_date: date | datetime | str | None = None,
    stage_name: str | None = None,
    *,
    duplicate_group_id: str | None = None,
    stage_history: Sequence[str] = (),
    review_status: str | None = None,
    application_outcome: str | None = None,
    subsector: str | None = None,
    job_function: str | None = None,
    seniority: str | None = None,
    authorization: Authorization | None = None,
    persistence: NotionPersistence | None = None,
) -> PersistenceResult:
    """Create or update the page for one job.

    Kept as a function so the orchestrator and the legacy ``fit_engine`` shim
    share exactly one implementation.
    """
    service = persistence or NotionPersistence(
        dry_run=os.getenv("DRY_RUN", "").lower() in {"1", "true", "yes"}
    )
    job = JobProperties(
        source_url=source_url,
        company=company,
        job_title=job_title,
        location=location,
        score=score,
        eligibility_status=eligibility_status,
        stage=stage_name,
        stage_history=stage_history,
        industry_sectors=industry_sectors or (),
        classification_evidence=classification_evidence,
        classification_confidence=classification_confidence,
        search_date=search_date,
        review_status=review_status,
        application_outcome=application_outcome,
        duplicate_group_id=duplicate_group_id,
        subsector=subsector,
        job_function=job_function,
        seniority=seniority,
    )
    return service.upsert(job, authorization=authorization)


__all__ = [
    "DEFAULT_DATABASE_ID",
    "JobProperties",
    "LEGACY_PRESERVED_PROPERTIES",
    "NotionPersistence",
    "PROPERTY_DEFINITIONS",
    "PageState",
    "PersistenceError",
    "PersistenceResult",
    "PropertyDefinition",
    "REVIEW_STATUSES",
    "SchemaDiff",
    "SchemaMismatchError",
    "StageDecision",
    "build_properties",
    "date_payload",
    "multi_select_payload",
    "parse_page_state",
    "resolve_stage",
    "rich_text_payload",
    "title_payload",
    "update_notion_job",
    "validate_confidence",
    "validate_eligibility_status",
    "validate_industry_sectors",
    "validate_pipeline_stage",
    "validate_review_status",
]
