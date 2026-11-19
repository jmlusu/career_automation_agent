"""Core foundation integration test.

Exercises the Phase 1 chain as the orchestrator will use it:

    raw job dicts -> dedup -> eligibility -> score -> stage routing -> lifecycle

No Notion client, no network, no document generation.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline.eligibility.gate import is_eligible, parse_eligibility_from_description
from pipeline.models import (
    HUMAN,
    STAGE_DOC_90_PLUS,
    STAGE_PREPARED,
    STAGE_REJECTED,
    STAGE_SUBMITTED,
    TRANSITION_RULES,
    LifecycleState,
    compute_dedup_key,
    compute_duplicate_group_id,
    compute_job_id,
    deduplicate,
    initial_stage,
    transition_rule,
)
from pipeline.scoring.engine import calculate_resume_fit


@pytest.fixture(scope="module")
def processed(test_jobs):
    """Run every test job through the core chain."""
    deduped = deduplicate(test_jobs)
    outcomes = []
    for job in deduped.kept:
        status, evidence = parse_eligibility_from_description(job.description)
        eligible = is_eligible(status)
        if eligible:
            result = calculate_resume_fit(
                job.description, job.location, job_title=job.title
            )
            score = result.score
        else:
            score = 0
        stage = initial_stage(score, eligible=eligible)
        state = LifecycleState.start().advance(stage)
        outcomes.append(
            {
                "job": job,
                "status": status,
                "evidence": evidence,
                "score": score,
                "stage": stage,
                "state": state,
            }
        )
    return deduped, outcomes


def test_no_job_is_lost_or_merged_during_deduplication(processed, test_jobs):
    deduped, outcomes = processed
    assert len(deduped.kept) == len(test_jobs)
    assert deduped.dropped == ()
    assert deduped.ambiguous == ()


def test_every_job_gets_exactly_one_current_stage(processed):
    _, outcomes = processed
    for outcome in outcomes:
        state = outcome["state"]
        assert state.current_stage == outcome["stage"]
        assert state.history[-1] == outcome["stage"]
        assert len(set(state.history)) == len(state.history)


def test_rejected_jobs_are_never_scored(processed):
    _, outcomes = processed
    for outcome in outcomes:
        if outcome["status"] in ("NOT_ELIGIBLE", "CLOSED_OR_EXPIRED"):
            assert outcome["score"] == 0
            assert outcome["stage"] == STAGE_REJECTED


def test_all_eight_eligibility_statuses_are_exercised_by_the_dataset():
    records = json.loads(
        (Path(__file__).parent / "test_job_data" / "jobs.json").read_text(
            encoding="utf-8"
        )
    )
    statuses = {record["expected_eligibility"] for record in records}
    assert len(statuses) == 8


def test_identity_is_stable_across_rediscovery(processed, test_jobs):
    _, outcomes = processed
    first = {outcome["job"].source_url: outcome["job"].job_id for outcome in outcomes}
    again = deduplicate(test_jobs).kept
    second = {job.source_url: compute_job_id(job) for job in again}
    assert first == second


def test_dedup_keys_and_group_ids_are_stable(processed):
    _, outcomes = processed
    for outcome in outcomes:
        job = outcome["job"]
        assert compute_dedup_key(job) == compute_dedup_key(job.to_dict())
        assert compute_duplicate_group_id(job) == compute_duplicate_group_id(
            job.to_dict()
        )


def test_no_path_to_prepared_or_submitted_is_automatic(processed):
    _, outcomes = processed
    for outcome in outcomes:
        for gated in (STAGE_PREPARED, STAGE_SUBMITTED):
            rule = transition_rule(outcome["state"].current_stage, gated)
            assert rule is None or rule.requires_human

    for rule in TRANSITION_RULES:
        if rule.target in (STAGE_PREPARED, STAGE_SUBMITTED):
            assert rule.authorization == HUMAN, (
                "{} -> {} must require human authorization".format(
                    rule.source, rule.target
                )
            )


def test_document_generation_stage_requires_a_qualifying_score(processed):
    _, outcomes = processed
    for outcome in outcomes:
        if outcome["stage"] == STAGE_DOC_90_PLUS:
            assert outcome["score"] >= 90
            assert outcome["status"] not in ("NOT_ELIGIBLE", "CLOSED_OR_EXPIRED")
