"""Unit tests for the single authoritative industry classifier.

Acceptance criteria (Specification Section 9.5): known descriptions produce the
expected top-3 sectors, confidence scores are bounded, and classification is
deterministic.
"""

from __future__ import annotations

import pytest

from pipeline.classification.engine import (
    MAX_SECTORS,
    classify_industry_from_description,
)
from pipeline.classification.taxonomy import INDUSTRY_SECTORS


def test_taxonomy_has_twenty_sectors():
    assert len(INDUSTRY_SECTORS) == 20
    assert len(set(INDUSTRY_SECTORS)) == 20


def test_classification_returns_at_most_three_sectors():
    text = " ".join(INDUSTRY_SECTORS)
    result = classify_industry_from_description(text)
    assert len(result.sectors) <= MAX_SECTORS


def test_empty_description_matches_nothing():
    result = classify_industry_from_description("")
    assert result.sectors == ()
    assert result.top_sectors == ()
    assert result.avg_confidence == 0.0


def test_health_description_selects_healthcare():
    result = classify_industry_from_description(
        "Lead digital health programmes for a hospital network and clinical "
        "health information systems."
    )
    assert "Healthcare and Social Services" in result.top_sectors


def test_humanitarian_description_selects_development():
    result = classify_industry_from_description(
        "Humanitarian response and international development programmes for "
        "refugees and donor-funded relief operations."
    )
    assert "International Development and Humanitarian Services" in result.top_sectors


def test_matching_is_token_based_not_substring():
    # "really" must not fire "Real Estate", "enclosed" must not fire
    # "closed", and "minimum" must not fire "Mining".
    result = classify_industry_from_description(
        "A really enclosed programme with a minimum wage and no sector vocabulary."
    )
    assert result.sectors == ()


def test_sector_aliases_recognise_everyday_wording():
    result = classify_industry_from_description("hospital clinic nursing")
    assert "Healthcare and Social Services" in result.top_sectors


def test_confidence_is_bounded_and_reported():
    result = classify_industry_from_description(
        "Healthcare hospitals clinics medicine nursing patients social services"
    )
    assert result.sectors
    for match in result.sectors:
        assert 0 <= match.confidence <= 100
    assert 0 <= result.avg_confidence <= 100


def test_avg_confidence_is_the_mean_of_the_top_sectors():
    result = classify_industry_from_description(
        "Healthcare hospitals clinics and education schools universities"
    )
    expected = round(
        sum(match.confidence for match in result.sectors) / len(result.sectors), 1
    )
    assert result.avg_confidence == expected


def test_evidence_keywords_come_from_the_matched_sectors():
    result = classify_industry_from_description(
        "Healthcare hospitals clinics medicine"
    )
    assert result.evidence_keywords
    allowed = set()
    for match in result.sectors:
        allowed.update(match.evidence)
    assert set(result.evidence_keywords) <= allowed


def test_classification_is_deterministic():
    text = "Financial banking insurance and information technology software data"
    first = classify_industry_from_description(text)
    second = classify_industry_from_description(text)
    assert first.as_dict() == second.as_dict()


def test_ties_are_broken_by_taxonomy_order():
    # One matching word for each of two sectors -> equal score.
    result = classify_industry_from_description("healthcare mining")
    assert len(result.sectors) == 2
    positions = [INDUSTRY_SECTORS.index(match.name) for match in result.sectors]
    assert positions == sorted(positions)


def test_all_matches_records_every_scored_sector():
    result = classify_industry_from_description(
        "Healthcare hospitals, education schools, financial banking insurance."
    )
    assert len(result.all_matches) >= len(result.sectors)


def test_missing_sector_vocabulary_yields_no_match():
    result = classify_industry_from_description(
        "Plan, coordinate and report on quarterly deliverables."
    )
    assert result.sectors == ()


@pytest.mark.parametrize("value", [None, ""])
def test_missing_description_is_handled(value):
    result = classify_industry_from_description(value)
    assert result.sectors == ()
