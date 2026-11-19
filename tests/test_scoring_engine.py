"""Unit tests for the single authoritative resume-fit scoring engine.

Acceptance criteria (Specification Section 10.J): reproducible scores across
repeated runs, correct threshold behaviour, required-vs-preferred handling, and
a mandatory-failure cap that cannot be overridden by keyword volume.
"""

from __future__ import annotations

import hashlib

import pytest

from pipeline.eligibility.gate import parse_eligibility_from_description
from pipeline.models import (
    QUALIFICATION_BELOW_THRESHOLD,
    QUALIFICATION_MARGINAL,
    QUALIFICATION_STRONG,
    qualification_category,
)
from pipeline.scoring.engine import (
    MANDATORY_FAILURE_CAP,
    MAX_POINTS,
    calculate_resume_fit,
    load_vocabulary,
)

BAND_LABELS = {
    "<80": QUALIFICATION_BELOW_THRESHOLD,
    "80-89": QUALIFICATION_MARGINAL,
    "90+": QUALIFICATION_STRONG,
}

STRONG_DESCRIPTION = (
    "Lead digital health programmes for a PEPFAR-funded portfolio. DHIS2, iCHIS, "
    "MERL, data governance and project management expertise required. "
    "Malawian citizens encouraged to apply."
)

IRRELEVANT_DESCRIPTION = (
    "Operate and maintain Kubernetes clusters for a high-frequency trading venue. "
    "Must have Kubernetes and Terraform experience. Required: Rust systems programming."
)


@pytest.fixture(scope="module")
def strong_result(master_resume_path):
    return calculate_resume_fit(
        STRONG_DESCRIPTION, "Lilongwe, Malawi", job_title="Program Manager"
    )


@pytest.fixture(scope="module")
def irrelevant_result(master_resume_path):
    return calculate_resume_fit(
        IRRELEVANT_DESCRIPTION, "London, UK", job_title="Platform Engineer"
    )


# ---------------------------------------------------------------------------
# Shape, bounds and reproducibility
# ---------------------------------------------------------------------------


def test_breakdown_covers_every_component_and_sums_to_raw_score(strong_result):
    assert set(strong_result.score_breakdown) == set(MAX_POINTS)
    assert sum(strong_result.score_breakdown.values()) == strong_result.raw_score
    assert all(
        point <= MAX_POINTS[component]
        for component, point in strong_result.score_breakdown.items()
    )


def test_weights_sum_to_one_hundred():
    assert sum(MAX_POINTS.values()) == 100


def test_score_is_an_integer_in_range(strong_result, irrelevant_result):
    for result in (strong_result, irrelevant_result):
        assert isinstance(result.score, int)
        assert 0 <= result.score <= 100
        assert result.raw_score >= result.score


def test_scoring_is_reproducible_across_runs(master_resume_path):
    runs = [
        calculate_resume_fit(
            STRONG_DESCRIPTION, "Lilongwe, Malawi", job_title="Program Manager"
        ).as_dict()
        for _ in range(3)
    ]
    assert runs[0] == runs[1] == runs[2]


def test_scoring_does_not_modify_the_master_resume(master_resume_path):
    before = hashlib.sha256(master_resume_path.read_bytes()).hexdigest()
    calculate_resume_fit(STRONG_DESCRIPTION, job_title="Program Manager")
    after = hashlib.sha256(master_resume_path.read_bytes()).hexdigest()
    assert before == after


# ---------------------------------------------------------------------------
# Threshold mapping
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "score,expected",
    [
        (0, QUALIFICATION_BELOW_THRESHOLD),
        (79, QUALIFICATION_BELOW_THRESHOLD),
        (80, QUALIFICATION_MARGINAL),
        (89, QUALIFICATION_MARGINAL),
        (90, QUALIFICATION_STRONG),
        (100, QUALIFICATION_STRONG),
    ],
)
def test_qualification_category_boundaries(score, expected):
    assert qualification_category(score) == expected


def test_qualification_category_handles_missing_score():
    assert qualification_category(None) is None


def test_strong_fit_reaches_the_top_band(strong_result):
    assert strong_result.score >= 80
    assert strong_result.qualification_category == QUALIFICATION_STRONG


def test_unrelated_fit_stays_below_threshold(irrelevant_result):
    assert irrelevant_result.score < 80
    assert irrelevant_result.qualification_category == QUALIFICATION_BELOW_THRESHOLD


# ---------------------------------------------------------------------------
# Competency output
# ---------------------------------------------------------------------------


def test_matched_competencies_are_present_in_the_job_text(strong_result):
    assert "dhis2" in strong_result.matched_competencies
    assert "merl" in strong_result.matched_competencies


def test_missing_competencies_are_resume_terms_absent_from_the_job(strong_result):
    vocabulary = set(load_vocabulary())
    assert set(strong_result.missing_competencies) <= vocabulary
    assert not set(strong_result.matched_competencies) & set(
        strong_result.missing_competencies
    )
    assert "dhis2" not in strong_result.missing_competencies
    assert "agribusiness" in strong_result.missing_competencies
    assert strong_result.missing_competencies


def test_competency_lists_are_sorted_and_unique(strong_result):
    assert list(strong_result.matched_competencies) == sorted(
        set(strong_result.matched_competencies)
    )
    assert list(strong_result.missing_competencies) == sorted(
        set(strong_result.missing_competencies)
    )


# ---------------------------------------------------------------------------
# Required vs preferred qualifications
# ---------------------------------------------------------------------------


def test_confirmed_mandatory_failure_caps_the_score_at_79(master_resume_path):
    resume_text = master_resume_path.read_text(encoding="utf-8")
    result = calculate_resume_fit(
        resume_text,
        job_title="Executive AI Strategy Director",
        required_qualifications=["Kubernetes and Terraform platform engineering"],
    )
    assert result.required_failures
    assert result.mandatory_failure_applied is True
    assert result.raw_score > MANDATORY_FAILURE_CAP
    assert result.score == MANDATORY_FAILURE_CAP


def test_high_keyword_volume_cannot_override_a_mandatory_failure(master_resume_path):
    resume_text = master_resume_path.read_text(encoding="utf-8")
    result = calculate_resume_fit(
        resume_text,
        job_title="Executive AI Strategy Director",
        required_qualifications=["Kubernetes and Terraform platform engineering"],
    )
    assert result.score <= MANDATORY_FAILURE_CAP


def test_evidenced_requirement_is_not_a_failure(strong_result):
    result = calculate_resume_fit(
        STRONG_DESCRIPTION,
        job_title="Program Manager",
        required_qualifications=["DHIS2 and MERL programme experience"],
    )
    assert result.required_failures == ()
    assert result.mandatory_failure_applied is False


def test_eligibility_wording_is_not_treated_as_a_qualification():
    result = calculate_resume_fit(
        STRONG_DESCRIPTION,
        job_title="Program Manager",
        required_qualifications=["Relocation required", "Visa sponsorship available"],
    )
    assert result.required_failures == ()


def test_preferred_qualifications_are_counted_without_blocking():
    result = calculate_resume_fit(
        STRONG_DESCRIPTION,
        job_title="Program Manager",
        preferred_qualifications=[
            "Master degree preferred",
            "Fluency in Mandarin Chinese desirable",
        ],
    )
    assert result.preferred_matches == 1
    assert result.mandatory_failure_applied is False


# ---------------------------------------------------------------------------
# Robustness
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("description", ["", "   ", "Generic role with no detail."])
def test_sparse_input_is_handled(description):
    result = calculate_resume_fit(description)
    assert 0 <= result.score <= 100
    assert result.mandatory_failure_applied is False


def test_unknown_components_are_not_silently_invented(strong_result):
    assert "ats_score" not in strong_result.as_dict()
    assert set(strong_result.as_dict()) == {
        "score",
        "matched_competencies",
        "missing_competencies",
        "required_failures",
        "preferred_matches",
        "score_breakdown",
        "raw_score",
        "mandatory_failure_applied",
        "qualification_category",
    }


# ---------------------------------------------------------------------------
# Dataset behaviour
# ---------------------------------------------------------------------------


def test_every_dataset_job_gets_the_expected_eligibility(test_jobs):
    for job in test_jobs:
        status, _ = parse_eligibility_from_description(job["description"])
        assert status == job["_expected_eligibility"], job["title"]


def test_eligible_dataset_jobs_land_in_the_expected_band(test_jobs):
    for job in test_jobs:
        if job["_expected_eligibility"] in ("NOT_ELIGIBLE", "CLOSED_OR_EXPIRED"):
            continue
        result = calculate_resume_fit(
            job["description"], job["location"], job_title=job["title"]
        )
        assert result.qualification_category == BAND_LABELS[job["_expected_band"]], (
            "{} scored {} ({})".format(job["title"], result.score, result.score_breakdown)
        )
