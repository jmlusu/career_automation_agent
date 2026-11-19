"""End-to-end tests for the orchestrator in dry-run mode.

Verifies the whole chain -- discovery -> dedup -> eligibility -> scoring ->
classification -> stage -> persistence decision -- without any network call.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline.models import (
    PIPELINE_STAGES,
    STAGE_DISCOVERED,
    STAGE_REJECTED,
    stage_index,
)
from pipeline.run_pipeline import (
    JOB_SOURCES,
    build_parser,
    discover_jobs,
    evaluate_job,
    load_jobs,
    main,
    run_pipeline,
)
from pipeline.services.persistence import NotionPersistence

TEST_JOBS = Path(__file__).parent / "test_job_data" / "jobs.json"


@pytest.fixture(scope="module")
def dataset_jobs():
    return load_jobs(TEST_JOBS)


@pytest.fixture(scope="module")
def summary(dataset_jobs, tmp_path_factory):
    log = tmp_path_factory.mktemp("dry") / "run.jsonl"
    return run_pipeline(dataset_jobs, dry_run=True, log_path=log)


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------


def test_curated_source_directory_is_preserved():
    assert len(JOB_SOURCES) == 9
    assert all("source_url" in source for source in JOB_SOURCES)
    assert len({source["source_url"] for source in JOB_SOURCES}) == 9


def test_discovery_produces_canonical_jobs():
    jobs = discover_jobs()
    assert len(jobs) == len(JOB_SOURCES)
    for job in jobs:
        assert job.source_url
        assert len(job.job_id) == 64


# ---------------------------------------------------------------------------
# Run behaviour
# ---------------------------------------------------------------------------


def test_dry_run_issues_no_notion_requests(dataset_jobs, tmp_path):
    from tests.conftest import FakeNotion

    fake = FakeNotion()
    service = NotionPersistence(dry_run=True, log_path=tmp_path / "log.jsonl", client=fake)

    run_pipeline(dataset_jobs, persistence=service, dry_run=True)

    assert fake.requests == []


def test_every_job_is_evaluated_exactly_once(summary, dataset_jobs):
    assert summary.discovered == len(dataset_jobs)
    assert len(summary.evaluations) == len(dataset_jobs)
    assert len(summary.results) == len(dataset_jobs)


def test_every_job_receives_a_valid_stage(summary):
    for evaluation in summary.evaluations:
        assert evaluation.stage in PIPELINE_STAGES


def test_rejected_jobs_are_not_scored(summary):
    for evaluation in summary.evaluations:
        if evaluation.eligibility_status in ("NOT_ELIGIBLE", "CLOSED_OR_EXPIRED"):
            assert evaluation.score is None
            assert evaluation.stage == STAGE_REJECTED


def test_eligible_jobs_are_scored_and_routed_by_score(summary):
    for evaluation in summary.evaluations:
        if evaluation.eligible:
            assert evaluation.score is not None
            assert 0 <= evaluation.score <= 100
            if evaluation.score < 80:
                assert stage_index(evaluation.stage) == 3
            elif evaluation.score < 90:
                assert stage_index(evaluation.stage) == 4
            else:
                assert stage_index(evaluation.stage) == 5


def test_classification_runs_for_every_job(summary):
    for evaluation in summary.evaluations:
        assert 0 <= evaluation.classification_confidence <= 100
        assert len(evaluation.industry_sectors) <= 3


def test_history_starts_at_discovery_for_new_pages(summary):
    for result in summary.results:
        history = [
            item["name"] for item in result.properties["Stage History"]["multi_select"]
        ]
        if result.stage_after == STAGE_DISCOVERED:
            assert history == [STAGE_DISCOVERED]
        else:
            assert history[0] == STAGE_DISCOVERED
            assert history[-1] == result.stage_after


def test_master_resume_is_unchanged(summary):
    assert summary.master_resume_hash_before
    assert summary.master_resume_unchanged


def test_dry_run_log_has_one_line_per_job(summary):
    lines = Path(summary.log_path).read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(summary.evaluations)
    assert all(json.loads(line)["dry_run"] for line in lines)


def test_summary_serialises_to_json(summary):
    payload = summary.as_dict()
    assert payload["dry_run"] is True
    assert payload["master_resume_unchanged"] is True
    assert len(payload["evaluations"]) == len(summary.evaluations)
    json.dumps(payload)


# ---------------------------------------------------------------------------
# Idempotency
# ---------------------------------------------------------------------------


def test_two_runs_produce_the_same_stage_for_every_job(dataset_jobs, tmp_path):
    first = run_pipeline(dataset_jobs, dry_run=True, log_path=tmp_path / "a.jsonl")
    second = run_pipeline(dataset_jobs, dry_run=True, log_path=tmp_path / "b.jsonl")

    def by_url(summary):
        return {evaluation.job.source_url: evaluation.stage for evaluation in summary.evaluations}

    assert by_url(first) == by_url(second)
    assert first.scores == second.scores


def test_evaluation_of_one_job_is_deterministic():
    job = discover_jobs()[0]
    assert evaluate_job(job).as_dict() == evaluate_job(job).as_dict()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def test_parser_defaults_to_dry_run():
    args = build_parser().parse_args([])
    assert args.apply is False


def test_cli_runs_a_dry_run_and_returns_zero(tmp_path, capsys):
    log = tmp_path / "cli.jsonl"
    exit_code = main(["--jobs-json", str(TEST_JOBS), "--log", str(log), "--json"])
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert payload["discovered"] == 12


def test_cli_limit_caps_the_number_of_jobs(tmp_path, capsys):
    exit_code = main(
        [
            "--jobs-json",
            str(TEST_JOBS),
            "--log",
            str(tmp_path / "limit.jsonl"),
            "--limit",
            "3",
            "--json",
        ]
    )
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["discovered"] == 3
    assert len(payload["evaluations"]) == 3
