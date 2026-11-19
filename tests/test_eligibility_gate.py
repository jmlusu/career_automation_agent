"""Unit tests for the single authoritative eligibility gate.

Acceptance criteria (Specification Section 10.J): every trigger phrase for all
8 statuses is covered, and negative cases return ``ELIGIBILITY_UNCLEAR``.
"""

from __future__ import annotations

import pytest

from pipeline.eligibility.gate import (
    ELIGIBILITY_STATUSES,
    REJECTING_STATUSES,
    STATUS_KEYWORDS,
    evidence_for,
    is_eligible,
    parse_eligibility_from_description,
)

ALL_PHRASES = [
    (status, keyword)
    for status, keywords in STATUS_KEYWORDS.items()
    for keyword in keywords
]


def test_all_eight_statuses_are_accounted_for():
    assert len(ELIGIBILITY_STATUSES) == 8
    assert set(ELIGIBILITY_STATUSES) == set(STATUS_KEYWORDS) | {"ELIGIBILITY_UNCLEAR"}


def test_every_status_has_trigger_phrases():
    for status, keywords in STATUS_KEYWORDS.items():
        assert keywords, "{} has no trigger phrases".format(status)


@pytest.mark.parametrize("status,keyword", ALL_PHRASES, ids=lambda v: str(v))
def test_every_trigger_phrase_maps_to_its_status(status: str, keyword: str):
    found, evidence = parse_eligibility_from_description(
        "This vacancy notice states: {}.".format(keyword)
    )
    assert found == status
    assert keyword.lower() in [item.lower() for item in evidence]


@pytest.mark.parametrize("status,keyword", ALL_PHRASES, ids=lambda v: str(v))
def test_evidence_helper_agrees_with_parser(status: str, keyword: str):
    description = "This vacancy notice states: {}.".format(keyword)
    assert keyword.lower() in [item.lower() for item in evidence_for(description, status)]


def test_closure_takes_absolute_precedence_over_positive_wording():
    description = (
        "This vacancy is closed. Malawian citizens encouraged to apply. "
        "Worldwide applicants welcome. Visa sponsorship available."
    )
    status, evidence = parse_eligibility_from_description(description)
    assert status == "CLOSED_OR_EXPIRED"
    assert evidence


def test_exclusion_beats_positive_wording():
    description = (
        "Malawi residents only; international applicants will not be considered. "
        "Malawian citizens encouraged to apply."
    )
    status, _ = parse_eligibility_from_description(description)
    assert status == "NOT_ELIGIBLE"


def test_exclusion_phrase_is_not_read_as_a_positive_match():
    # "malawi residents only" contains "malawi resident" as a substring.
    status, _ = parse_eligibility_from_description("Malawi residents only.")
    assert status == "NOT_ELIGIBLE"


@pytest.mark.parametrize(
    "description",
    [
        "",
        "   ",
        "We are hiring a Programme Coordinator for a regional portfolio.",
        "The role reports to the Country Director and is based in Nairobi.",
        "We maintain closed-loop control systems and enclosed hardware.",
    ],
)
def test_negative_cases_are_unclear(description: str):
    status, evidence = parse_eligibility_from_description(description)
    assert status == "ELIGIBILITY_UNCLEAR"
    assert evidence == []


def test_matching_is_case_insensitive():
    status, _ = parse_eligibility_from_description("MALAWIAN CITIZENS ENCOURAGED TO APPLY")
    assert status == "ELIGIBLE_MALAWI"


def test_rejecting_statuses_are_the_two_that_halt_scoring():
    assert REJECTING_STATUSES == {"NOT_ELIGIBLE", "CLOSED_OR_EXPIRED"}
    for status in ELIGIBILITY_STATUSES:
        assert is_eligible(status) is (status not in REJECTING_STATUSES)


def test_unknown_status_is_rejected_by_evidence_helper():
    with pytest.raises(ValueError):
        evidence_for("some text", "NOT_A_STATUS")
