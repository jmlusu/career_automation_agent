"""Unit tests for URL normalization, deduplication and stable job identity.

Acceptance criteria (Specification Section 10.J): source-URL primary key
behaviour, legacy fallback for records without URLs, and stable identity across
rediscovery.
"""

from __future__ import annotations

import hashlib
from datetime import datetime

import pytest

from pipeline.models import (
    Job,
    compute_dedup_key,
    compute_duplicate_group_id,
    compute_job_id,
    deduplicate,
    duplicate_groups,
    normalize_url,
    validate_job,
)


# ---------------------------------------------------------------------------
# URL normalization
# ---------------------------------------------------------------------------


def test_normalization_strips_tracking_and_fragment_but_keeps_case():
    raw = (
        "  https://Example.com/Jobs/ABC123/"
        "?utm_source=newsletter&dept=Health#apply  "
    )
    assert normalize_url(raw) == "https://Example.com/Jobs/ABC123?dept=Health"


def test_normalization_lowercases_scheme_only():
    assert normalize_url("HTTPS://Example.com/Jobs/ABC") == "https://Example.com/Jobs/ABC"


def test_normalization_removes_all_known_tracking_parameters():
    raw = (
        "https://example.com/jobs/1?utm_source=a&utm_medium=b&utm_campaign=c"
        "&utm_term=d&utm_content=e&gclid=f&fbclid=g&msclkid=h&dclid=i&job=42"
    )
    assert normalize_url(raw) == "https://example.com/jobs/1?job=42"


@pytest.mark.parametrize("value", ["", "   ", None])
def test_normalization_of_empty_values(value):
    assert normalize_url(value) == ""


def test_normalization_tolerates_root_path():
    assert normalize_url("https://example.com/") == "https://example.com"


# ---------------------------------------------------------------------------
# Dedup key priority
# ---------------------------------------------------------------------------


def test_source_url_is_the_primary_key():
    job = {
        "source_url": "https://aggregator.example/jobs/9/?utm_source=x",
        "original_employer_vacancy_url": "https://employer.example/careers/9",
        "company": "Employer",
        "title": "Engineer",
        "location": "Remote",
    }
    assert compute_dedup_key(job) == "https://aggregator.example/jobs/9"


def test_original_employer_url_is_the_fallback():
    job = {
        "source_url": None,
        "original_employer_vacancy_url": "https://employer.example/careers/9/",
        "company": "Employer",
        "title": "Engineer",
        "location": "Remote",
    }
    assert compute_dedup_key(job) == "https://employer.example/careers/9"


def test_legacy_key_is_used_when_no_url_exists():
    job = {
        "company": "  Employer ",
        "title": "Senior  Engineer",
        "location": "Lilongwe, Malawi",
    }
    assert compute_dedup_key(job) == "employer|senior  engineer|lilongwe, malawi"


# ---------------------------------------------------------------------------
# Stable identity
# ---------------------------------------------------------------------------


def test_job_id_is_stable_across_rediscovery():
    first = Job.from_dict(
        {
            "title": "Programme Manager",
            "company": "Example",
            "location": "Lilongwe",
            "source_url": "https://example.com/jobs/1/?utm_source=a",
            "discovery_timestamp": datetime(2026, 1, 1, 8, 0),
        }
    )
    second = Job.from_dict(
        {
            "title": "Programme Manager",
            "company": "Example",
            "location": "Lilongwe",
            "source_url": "https://example.com/jobs/1",
            "discovery_timestamp": datetime(2026, 11, 19, 17, 30),
        }
    )
    assert first.job_id == second.job_id


def test_job_id_is_url_sensitive():
    a = {"title": "A", "company": "C", "source_url": "https://example.com/jobs/1"}
    b = {"title": "A", "company": "C", "source_url": "https://example.com/jobs/2"}
    assert compute_job_id(a) != compute_job_id(b)


def test_job_id_is_sha256_of_normalized_url():
    url = "https://example.com/jobs/1"
    expected = hashlib.sha256(url.encode("utf-8")).hexdigest()
    assert compute_job_id({"title": "A", "company": "C", "source_url": url}) == expected


def test_job_id_exists_for_records_without_urls():
    job = {"title": "A", "company": "C", "location": "Remote"}
    assert len(compute_job_id(job)) == 64


# ---------------------------------------------------------------------------
# Duplicate groups
# ---------------------------------------------------------------------------


def test_canonical_representative_has_no_group_id():
    url = "https://employer.example/careers/9"
    job = {
        "title": "Engineer",
        "company": "Employer",
        "source_url": url + "/",
        "original_employer_vacancy_url": url,
    }
    assert compute_duplicate_group_id(job) is None


def test_aggregator_copy_gets_a_group_id():
    job = {
        "title": "Engineer",
        "company": "Employer",
        "source_url": "https://aggregator.example/jobs/9",
        "original_employer_vacancy_url": "https://employer.example/careers/9",
    }
    expected = hashlib.sha256(
        b"https://employer.example/careers/9"
    ).hexdigest()
    assert compute_duplicate_group_id(job) == expected


def test_group_id_absent_without_original_employer_url():
    job = {"title": "A", "company": "C", "source_url": "https://example.com/jobs/1"}
    assert compute_duplicate_group_id(job) is None


def test_mirrored_vacancies_share_a_group_without_being_merged(test_jobs):
    groups = duplicate_groups(test_jobs)
    mirrors = [
        group
        for group in groups.values()
        if {member.company for member in group} == {"Global Health Initiative"}
    ]
    assert mirrors, "expected the two mirrored postings to form a group"
    group = mirrors[0]
    assert len(group) == 2
    assert len({member.source_url for member in group}) == 2


# ---------------------------------------------------------------------------
# Deduplication pass
# ---------------------------------------------------------------------------


def test_repeated_url_with_different_tracking_is_dropped():
    jobs = [
        {"title": "A", "company": "C", "source_url": "https://example.com/jobs/1/?utm_source=x"},
        {"title": "A", "company": "C", "source_url": "https://example.com/jobs/1"},
    ]
    result = deduplicate(jobs)
    assert len(result.kept) == 1
    assert len(result.dropped) == 1
    assert result.ambiguous == ()


def test_distinct_urls_are_never_merged():
    jobs = [
        {"title": "A", "company": "C", "source_url": "https://a.example/jobs/1"},
        {"title": "A", "company": "C", "source_url": "https://b.example/jobs/1"},
    ]
    result = deduplicate(jobs)
    assert len(result.kept) == 2
    assert result.dropped == ()


def test_ambiguous_legacy_matches_are_preserved_and_flagged():
    jobs = [
        {"title": "Engineer", "company": "C", "location": "Remote"},
        {"title": "Engineer", "company": "C", "location": "Remote"},
    ]
    result = deduplicate(jobs)
    assert len(result.kept) == 2
    assert len(result.ambiguous) == 1
    left, right = result.ambiguous[0]
    assert left.job_id == right.job_id  # identical legacy identity


# ---------------------------------------------------------------------------
# Contract validation
# ---------------------------------------------------------------------------


def test_validate_job_accepts_a_complete_record():
    assert validate_job(
        {"title": "A", "company": "C", "source_url": "https://example.com/jobs/1"}
    ) == []


def test_validate_job_requires_title_and_company():
    problems = validate_job({"location": "Remote"})
    assert "title is required" in problems
    assert "company is required" in problems


def test_validate_job_requires_location_without_any_url():
    problems = validate_job({"title": "A", "company": "C"})
    assert any("location is required" in problem for problem in problems)


def test_job_from_dict_preserves_unknown_keys():
    job = Job.from_dict(
        {
            "title": "A",
            "company": "C",
            "source_url": "https://example.com/jobs/1",
            "classification_note": "keep me",
        }
    )
    assert job.to_dict()["classification_note"] == "keep me"


def test_job_round_trip_keeps_derived_identity():
    job = Job.from_dict(
        {
            "title": "A",
            "company": "C",
            "source_url": "https://example.com/jobs/1",
            "original_employer_vacancy_url": "https://employer.example/1",
        }
    )
    assert Job.from_dict(job.to_dict()).job_id == job.job_id
    assert Job.from_dict(job.to_dict()).duplicate_group_id == job.duplicate_group_id
