"""Unit tests for the single authoritative Notion persistence service.

No network. ``FakeNotion`` stands in for the client, and every dry-run test
asserts that not a single request was issued.
"""

from __future__ import annotations

import json
from datetime import date, datetime

import pytest

from pipeline.models import (
    STAGE_BELOW_80,
    STAGE_DISCOVERED,
    STAGE_DOC_90_PLUS,
    STAGE_PREPARED,
    STAGE_REVIEW_80_89,
    Authorization,
)
from pipeline.services.persistence import (
    DEFAULT_DATABASE_ID,
    LEGACY_PRESERVED_PROPERTIES,
    NotionPersistence,
    PageState,
    PersistenceError,
    PROPERTY_DEFINITIONS,
    REVIEW_STATUSES,
    SchemaMismatchError,
    build_properties,
    JobProperties,
    multi_select_payload,
    parse_page_state,
    resolve_stage,
    rich_text_payload,
    update_notion_job,
    validate_confidence,
    validate_industry_sectors,
    validate_review_status,
)

SPEC_PROPERTIES = {
    "Source URL",
    "Company",
    "Job Title",
    "Location",
    "Overall Score",
    "Eligibility Status",
    "Industry Sector",
    "Subsector",
    "Job Function",
    "Seniority",
    "Classification Confidence",
    "Classification Evidence",
    "Pipeline Stage",
    "Search Date",
    "Review Status",
    "Application Outcome",
    "Duplicate Group ID",
}


def _authorization(target: str) -> Authorization:
    return Authorization(
        target_stage=target,
        actor="jacob",
        reason="Reviewed the package",
        granted_at=datetime(2026, 11, 20, 10, 0),
    )


def _job(**overrides) -> JobProperties:
    values = {
        "source_url": "https://example.com/jobs/1",
        "company": "Example",
        "job_title": "Programme Manager",
        "location": "Lilongwe, Malawi",
        "score": 92,
        "eligibility_status": "ELIGIBLE_MALAWI",
    }
    values.update(overrides)
    return JobProperties(**values)


# ---------------------------------------------------------------------------
# Canonical schema
# ---------------------------------------------------------------------------


def test_canonical_schema_covers_every_spec_property_plus_history():
    names = {definition.name for definition in PROPERTY_DEFINITIONS}
    assert SPEC_PROPERTIES <= names
    assert names == SPEC_PROPERTIES | {"Stage History"}
    assert len(PROPERTY_DEFINITIONS) == 18


def test_every_property_name_is_unique():
    names = [definition.name for definition in PROPERTY_DEFINITIONS]
    assert len(names) == len(set(names))


def test_multi_select_properties_declare_their_options():
    for definition in PROPERTY_DEFINITIONS:
        if definition.type == "multi_select":
            assert definition.options, "{} has no options".format(definition.name)


def test_pipeline_stage_options_match_the_lifecycle_model():
    from pipeline.models import PIPELINE_STAGES

    definition = next(
        item for item in PROPERTY_DEFINITIONS if item.name == "Pipeline Stage"
    )
    assert definition.options == PIPELINE_STAGES


def test_eligibility_options_match_the_gate():
    from pipeline.eligibility.gate import ELIGIBILITY_STATUSES

    definition = next(
        item for item in PROPERTY_DEFINITIONS if item.name == "Eligibility Status"
    )
    assert definition.options == ELIGIBILITY_STATUSES


def test_review_status_options_match_the_spec():
    assert REVIEW_STATUSES == (
        "New",
        "Review",
        "Shortlisted",
        "Rejected",
        "Approved to Apply",
        "Applied",
    )


def test_classification_confidence_is_percent_formatted():
    definition = next(
        item
        for item in PROPERTY_DEFINITIONS
        if item.name == "Classification Confidence"
    )
    assert definition.number_format == "percent"


# ---------------------------------------------------------------------------
# Payload shapes
# ---------------------------------------------------------------------------


def test_rich_text_is_a_list_not_a_dict():
    # The legacy code wrote {"rich_text": {"content": ...}}, which Notion
    # rejects. This is a regression guard.
    payload = rich_text_payload("hello")
    assert payload == {
        "rich_text": [{"type": "text", "text": {"content": "hello"}}]
    }
    assert isinstance(payload["rich_text"], list)


def test_empty_rich_text_is_an_empty_list():
    assert rich_text_payload("") == {"rich_text": []}
    assert rich_text_payload(None) == {"rich_text": []}


def test_rich_text_is_truncated_to_the_notion_limit():
    payload = rich_text_payload("x" * 5000)
    content = payload["rich_text"][0]["text"]["content"]
    assert len(content) == 2000
    assert content.endswith("\u2026")


def test_multi_select_drops_duplicates_and_empties():
    assert multi_select_payload(["A", "", "A", "B"]) == {
        "multi_select": [{"name": "A"}, {"name": "B"}]
    }


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def test_unknown_eligibility_status_is_rejected():
    with pytest.raises(ValueError):
        build_properties(_job(eligibility_status="PROBABLY_FINE"))


def test_unknown_pipeline_stage_is_rejected():
    with pytest.raises(ValueError):
        build_properties(_job(stage="Applications archived"))


def test_unknown_review_status_is_rejected():
    with pytest.raises(ValueError):
        validate_review_status("Maybe")


def test_unknown_sector_is_rejected_to_prevent_schema_drift():
    with pytest.raises(ValueError):
        validate_industry_sectors(["Space Mining"])


def test_at_most_three_sectors_are_accepted():
    with pytest.raises(ValueError):
        validate_industry_sectors(
            [
                "Healthcare and Social Services",
                "Education and Research",
                "Financial Services and Insurance",
                "Public Administration and Government",
            ]
        )


@pytest.mark.parametrize("value", [-1, 100.1, 500])
def test_confidence_outside_zero_to_one_hundred_is_rejected(value):
    with pytest.raises(ValueError):
        validate_confidence(value)


@pytest.mark.parametrize("value", [0, 0.5, 87, 100, None])
def test_confidence_inside_range_is_accepted(value):
    assert validate_confidence(value) == value


# ---------------------------------------------------------------------------
# Property building
# ---------------------------------------------------------------------------


def test_pipeline_stage_always_holds_exactly_one_value():
    props = build_properties(_job(stage=STAGE_DOC_90_PLUS))
    assert len(props["Pipeline Stage"]["multi_select"]) == 1
    assert props["Pipeline Stage"]["multi_select"][0]["name"] == STAGE_DOC_90_PLUS


def test_stage_history_records_discovery_then_current():
    props = build_properties(_job(stage=STAGE_REVIEW_80_89, stage_history=(STAGE_DISCOVERED,)))
    history = [item["name"] for item in props["Stage History"]["multi_select"]]
    assert history == [STAGE_DISCOVERED, STAGE_REVIEW_80_89]


def test_stage_history_never_repeats_a_stage():
    props = build_properties(
        _job(
            stage=STAGE_REVIEW_80_89,
            stage_history=(STAGE_DISCOVERED, STAGE_REVIEW_80_89),
        )
    )
    history = [item["name"] for item in props["Stage History"]["multi_select"]]
    assert history == [STAGE_DISCOVERED, STAGE_REVIEW_80_89]


def test_optional_manual_fields_are_omitted_when_not_supplied():
    props = build_properties(_job())
    for name in (
        "Subsector",
        "Job Function",
        "Seniority",
        "Application Outcome",
        "Duplicate Group ID",
        "Review Status",
    ):
        assert name not in props


def test_manual_fields_are_written_when_supplied():
    props = build_properties(
        _job(
            subsector="Digital health",
            job_function="Programme management",
            seniority="Manager",
            application_outcome="Interview",
            duplicate_group_id="abc123",
            review_status="Review",
        )
    )
    assert props["Subsector"]["rich_text"][0]["text"]["content"] == "Digital health"
    assert props["Review Status"]["multi_select"] == [{"name": "Review"}]


def test_score_is_a_number_and_omitted_when_absent():
    assert build_properties(_job(score=87))["Overall Score"] == {"number": 87.0}
    assert "Overall Score" not in build_properties(_job(score=None))


def test_search_date_is_iso_formatted():
    assert build_properties(_job(search_date=date(2026, 11, 20)))["Search Date"] == {
        "date": {"start": "2026-11-20"}
    }


def test_classification_evidence_is_joined_from_a_list():
    props = build_properties(_job(classification_evidence=["dhis2", "merl"]))
    content = props["Classification Evidence"]["rich_text"][0]["text"]["content"]
    assert content == "dhis2, merl"


# ---------------------------------------------------------------------------
# Reading existing pages
# ---------------------------------------------------------------------------


def _page(stages, history=(), url="https://example.com/jobs/1"):
    return {
        "id": "page-1",
        "properties": {
            "Source URL": {"type": "url", "url": url},
            "Pipeline Stage": {
                "type": "multi_select",
                "multi_select": [{"name": stage} for stage in stages],
            },
            "Stage History": {
                "type": "multi_select",
                "multi_select": [{"name": stage} for stage in history],
            },
        },
    }


def test_page_state_reads_the_single_current_stage():
    state = parse_page_state(_page([STAGE_REVIEW_80_89]))
    assert state.current_stage == STAGE_REVIEW_80_89
    assert state.source_url == "https://example.com/jobs/1"


def test_page_state_picks_the_most_advanced_stage_if_legacy_data_has_several():
    state = parse_page_state(_page([STAGE_BELOW_80, STAGE_DOC_90_PLUS]))
    assert state.current_stage == STAGE_DOC_90_PLUS


def test_page_state_falls_back_to_current_when_history_is_absent():
    state = parse_page_state(_page([STAGE_BELOW_80]))
    assert state.stage_history == ()
    assert state.effective_history == (STAGE_BELOW_80,)


def test_unknown_stage_values_are_ignored():
    state = parse_page_state(_page(["Some legacy label"]))
    assert state.current_stage is None


# ---------------------------------------------------------------------------
# Stage resolution
# ---------------------------------------------------------------------------


def test_new_page_takes_the_target_and_records_discovery():
    decision = resolve_stage(STAGE_DOC_90_PLUS, current=None)
    assert decision.stage == STAGE_DOC_90_PLUS
    assert decision.changed
    assert decision.history == (STAGE_DISCOVERED, STAGE_DOC_90_PLUS)


def test_new_page_at_discovery_does_not_duplicate_it():
    decision = resolve_stage(STAGE_DISCOVERED, current=None)
    assert decision.history == (STAGE_DISCOVERED,)


def test_new_page_does_not_invent_discovery_for_an_unreachable_stage():
    decision = resolve_stage(STAGE_PREPARED, current=None)
    assert decision.history == (STAGE_PREPARED,)


def test_reapplying_the_same_stage_is_a_no_op():
    decision = resolve_stage(
        STAGE_BELOW_80,
        current=STAGE_BELOW_80,
        history=(STAGE_DISCOVERED, STAGE_BELOW_80),
    )
    assert not decision.changed
    assert decision.history == (STAGE_DISCOVERED, STAGE_BELOW_80)


def test_backward_move_is_blocked():
    decision = resolve_stage(
        STAGE_BELOW_80,
        current=STAGE_DOC_90_PLUS,
        history=(STAGE_DISCOVERED, STAGE_DOC_90_PLUS),
    )
    assert decision.stage == STAGE_DOC_90_PLUS
    assert not decision.changed
    assert "no permitted transition" in decision.blocked_reason


def test_human_gated_edge_is_blocked_without_authorization():
    decision = resolve_stage(
        STAGE_DOC_90_PLUS,
        current=STAGE_REVIEW_80_89,
        history=(STAGE_DISCOVERED, STAGE_REVIEW_80_89),
    )
    assert decision.stage == STAGE_REVIEW_80_89
    assert "requires human authorization" in decision.blocked_reason


def test_human_gated_edge_advances_with_authorization():
    decision = resolve_stage(
        STAGE_DOC_90_PLUS,
        current=STAGE_REVIEW_80_89,
        history=(STAGE_DISCOVERED, STAGE_REVIEW_80_89),
        authorization=_authorization(STAGE_DOC_90_PLUS),
    )
    assert decision.stage == STAGE_DOC_90_PLUS
    assert decision.changed
    assert decision.history == (
        STAGE_DISCOVERED,
        STAGE_REVIEW_80_89,
        STAGE_DOC_90_PLUS,
    )


def test_authorization_for_a_different_stage_is_rejected():
    decision = resolve_stage(
        STAGE_DOC_90_PLUS,
        current=STAGE_REVIEW_80_89,
        history=(STAGE_DISCOVERED, STAGE_REVIEW_80_89),
        authorization=_authorization(STAGE_PREPARED),
    )
    assert not decision.changed
    assert "authorization is for" in decision.blocked_reason


# ---------------------------------------------------------------------------
# Dry run
# ---------------------------------------------------------------------------


def test_dry_run_never_constructs_a_client():
    service = NotionPersistence(dry_run=True)
    with pytest.raises(PersistenceError):
        _ = service.client


def test_dry_run_issues_no_requests_and_logs_the_decision(tmp_path, fake_notion):
    log = tmp_path / "dry.jsonl"
    service = NotionPersistence(dry_run=True, log_path=log, client=fake_notion)

    result = service.upsert(_job())

    assert fake_notion.requests == []
    assert result.dry_run is True
    assert result.action == "create"
    assert result.page_id is None
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["source_url"] == "https://example.com/jobs/1"
    assert entry["stage_after"] == STAGE_DOC_90_PLUS


def test_dry_run_reports_a_blocked_transition(tmp_path):
    service = NotionPersistence(dry_run=True, log_path=tmp_path / "dry.jsonl")
    existing = PageState(
        page_id="page-1",
        source_url="https://example.com/jobs/1",
        current_stage=STAGE_DOC_90_PLUS,
        stage_history=(STAGE_DISCOVERED, STAGE_DOC_90_PLUS),
        review_status=(),
    )
    result = service.upsert(_job(score=40, stage=STAGE_BELOW_80), existing=existing)
    assert result.stage_after == STAGE_DOC_90_PLUS
    assert result.stage_changed is False
    assert result.blocked_reason


# ---------------------------------------------------------------------------
# Live path against FakeNotion
# ---------------------------------------------------------------------------


def test_create_writes_one_page_with_a_single_stage(fake_notion):
    service = NotionPersistence(client=fake_notion)
    result = service.upsert(_job())

    assert result.action == "create"
    assert result.page_id
    assert len(fake_notion.pages) == 1
    page = next(iter(fake_notion.pages.values()))
    stages = page["properties"]["Pipeline Stage"]["multi_select"]
    assert [item["name"] for item in stages] == [STAGE_DOC_90_PLUS]


def test_repeated_runs_update_one_page_without_duplicating_history(fake_notion):
    service = NotionPersistence(client=fake_notion)
    service.upsert(_job())
    second = service.upsert(_job())

    assert second.action == "update"
    assert len(fake_notion.pages) == 1
    page = next(iter(fake_notion.pages.values()))
    history = [item["name"] for item in page["properties"]["Stage History"]["multi_select"]]
    assert history == [STAGE_DISCOVERED, STAGE_DOC_90_PLUS]


def test_update_does_not_regress_a_stage(fake_notion):
    service = NotionPersistence(client=fake_notion)
    service.upsert(_job(score=95))
    result = service.upsert(_job(score=40))

    assert result.stage_after == STAGE_DOC_90_PLUS
    assert result.blocked_reason


def test_update_requires_authorization_for_a_human_gated_edge(fake_notion):
    service = NotionPersistence(client=fake_notion)
    service.upsert(_job(score=85))
    blocked = service.upsert(_job(score=95))
    assert blocked.stage_after == STAGE_REVIEW_80_89

    allowed = service.upsert(
        _job(score=95), authorization=_authorization(STAGE_DOC_90_PLUS)
    )
    assert allowed.stage_after == STAGE_DOC_90_PLUS


def test_duplicate_source_urls_are_never_created_twice(fake_notion):
    service = NotionPersistence(client=fake_notion)
    first = service.upsert(_job())
    second = service.upsert(_job(job_title="Programme Manager II"))
    assert first.page_id == second.page_id
    assert len(fake_notion.pages) == 1


def test_a_job_without_a_source_url_is_rejected(fake_notion):
    service = NotionPersistence(client=fake_notion)
    with pytest.raises(ValueError):
        service.upsert(_job(source_url=""))


# ---------------------------------------------------------------------------
# Retry behaviour
# ---------------------------------------------------------------------------


class Transient(Exception):
    status = 503


def test_transient_errors_are_retried_with_backoff(fake_notion):
    sleeps: list[float] = []
    fake_notion.faults = [Transient(), Transient()]
    service = NotionPersistence(client=fake_notion, clock=sleeps.append)

    assert service.resolve_data_source() == "ds-test"
    assert sleeps == [0.5, 1.0]


def test_non_transient_errors_are_not_retried(fake_notion):
    sleeps: list[float] = []
    fake_notion.faults = [RuntimeError("bad payload")]
    service = NotionPersistence(client=fake_notion, clock=sleeps.append)

    with pytest.raises(RuntimeError):
        service.resolve_data_source()
    assert sleeps == []


def test_retries_stop_after_the_configured_attempts(fake_notion):
    sleeps: list[float] = []
    fake_notion.faults = [Transient(), Transient(), Transient()]
    service = NotionPersistence(
        client=fake_notion, clock=sleeps.append, max_attempts=3
    )

    with pytest.raises(Transient):
        service.resolve_data_source()
    assert len(sleeps) == 2


# ---------------------------------------------------------------------------
# Schema diff and provisioning
# ---------------------------------------------------------------------------


def test_schema_diff_is_clean_for_the_canonical_schema(fake_notion):
    service = NotionPersistence(client=fake_notion)
    diff = service.schema_diff()
    assert diff.is_clean
    assert diff.extra == ()


def test_schema_diff_reports_missing_properties():
    service = NotionPersistence(client=None, dry_run=True)
    live = {definition.name: {} for definition in PROPERTY_DEFINITIONS}
    live.pop("Review Status")
    live.pop("Duplicate Group ID")
    diff = service.schema_diff(live)
    assert set(diff.missing) == {"Review Status", "Duplicate Group ID"}


def test_schema_diff_reports_a_type_mismatch():
    from tests.conftest import canonical_live_schema

    live = canonical_live_schema()
    live["Overall Score"] = {"type": "rich_text", "rich_text": {}}
    diff = NotionPersistence(dry_run=True).schema_diff(live)
    assert ("Overall Score", "number", "rich_text") in diff.type_mismatches


def test_schema_diff_reports_missing_options():
    from tests.conftest import canonical_live_schema

    live = canonical_live_schema()
    live["Review Status"]["multi_select"]["options"] = [{"name": "New"}]
    diff = NotionPersistence(dry_run=True).schema_diff(live)
    names = dict(diff.missing_options)
    assert "Review Status" in names
    assert "Applied" in names["Review Status"]


def test_extra_properties_are_preserved_and_reported():
    from tests.conftest import canonical_live_schema

    live = canonical_live_schema()
    live["My Custom Field"] = {"type": "rich_text", "rich_text": {}}
    diff = NotionPersistence(dry_run=True).schema_diff(live)
    assert diff.extra == ("My Custom Field",)
    assert "Archived" not in diff.extra


def test_provisioning_refuses_to_repair_a_type_mismatch():
    from tests.conftest import canonical_live_schema

    live = canonical_live_schema()
    live["Overall Score"] = {"type": "rich_text", "rich_text": {}}
    service = NotionPersistence(dry_run=True)
    with pytest.raises(SchemaMismatchError):
        service.ensure_schema(live, apply=True)


def test_provisioning_creates_missing_properties(fake_notion):
    from tests.conftest import canonical_live_schema

    fake_notion.schema = canonical_live_schema()
    for name in ("Review Status", "Application Outcome", "Duplicate Group ID", "Stage History"):
        fake_notion.schema.pop(name)

    service = NotionPersistence(client=fake_notion)
    diff = service.ensure_schema(apply=True)

    assert set(diff.missing) == {
        "Review Status",
        "Application Outcome",
        "Duplicate Group ID",
        "Stage History",
    }
    assert service.schema_diff().is_clean


def test_ensure_schema_without_apply_writes_nothing(fake_notion):
    from tests.conftest import canonical_live_schema

    fake_notion.schema = canonical_live_schema()
    fake_notion.schema.pop("Review Status")
    service = NotionPersistence(client=fake_notion)

    diff = service.ensure_schema()

    assert diff.missing == ("Review Status",)
    assert all(request["method"] != "patch" for request in fake_notion.requests)


# ---------------------------------------------------------------------------
# The single upsert entry point
# ---------------------------------------------------------------------------


def test_update_notion_job_uses_the_supplied_service(tmp_path):
    service = NotionPersistence(dry_run=True, log_path=tmp_path / "dry.jsonl")
    result = update_notion_job(
        source_url="https://example.com/jobs/1",
        company="Example",
        job_title="Programme Manager",
        location="Lilongwe",
        score=91,
        eligibility_status="ELIGIBLE_MALAWI",
        persistence=service,
    )
    assert result.dry_run
    assert result.stage_after == STAGE_DOC_90_PLUS
    assert service.operations


def test_update_notion_job_respects_dry_run_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("DRY_RUN", "1")
    monkeypatch.setenv("NOTION_DATABASE_ID", DEFAULT_DATABASE_ID)
    result = update_notion_job(
        source_url="https://example.com/jobs/2",
        company="Example",
        job_title="Analyst",
        score=70,
        eligibility_status="ELIGIBLE_AFRICA",
    )
    assert result.dry_run
    assert result.action == "create"


def test_default_database_id_matches_the_project_database():
    assert DEFAULT_DATABASE_ID == "41a777b9175f8059ac29dbc1ffddd5aa"


def test_legacy_property_is_declared_as_preserved():
    assert LEGACY_PRESERVED_PROPERTIES == ("Archived",)
