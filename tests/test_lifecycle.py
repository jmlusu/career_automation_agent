"""Unit tests for the lifecycle state model and transition rules.

Covers the 9-stage model, the score and eligibility routing, automatic versus
human-gated edges, idempotent re-processing, and history deduplication
(Specification Sections 7.2 - 7.5).
"""

from __future__ import annotations

from datetime import datetime

import pytest

from pipeline.models import (
    AUTOMATIC,
    HUMAN,
    PIPELINE_STAGES,
    STAGE_AWAITING_APPROVAL,
    STAGE_BELOW_80,
    STAGE_DISCOVERED,
    STAGE_DOCUMENTS_READY,
    STAGE_DOC_90_PLUS,
    STAGE_PREPARED,
    STAGE_REJECTED,
    STAGE_REVIEW_80_89,
    STAGE_SUBMITTED,
    TRANSITION_RULES,
    Authorization,
    AuthorizationRequired,
    InvalidTransition,
    LifecycleState,
    allowed_transitions,
    initial_stage,
    stage_for_score,
    stage_index,
    transition_rule,
)


def _authorization(target: str) -> Authorization:
    return Authorization(
        target_stage=target,
        actor="jacob",
        reason="Reviewed the package and approved",
        granted_at=datetime(2026, 11, 19, 12, 0),
    )


# ---------------------------------------------------------------------------
# Stage table
# ---------------------------------------------------------------------------


def test_nine_stages_are_defined_in_order():
    assert len(PIPELINE_STAGES) == 9
    assert PIPELINE_STAGES[0] == STAGE_DISCOVERED
    assert PIPELINE_STAGES[-1] == STAGE_SUBMITTED
    assert [stage_index(stage) for stage in PIPELINE_STAGES] == list(range(1, 10))


def test_unknown_stage_is_rejected():
    with pytest.raises(ValueError):
        stage_index("Applications archived")


def test_every_rule_references_known_stages():
    for rule in TRANSITION_RULES:
        assert rule.source in PIPELINE_STAGES
        assert rule.target in PIPELINE_STAGES
        assert rule.authorization in (AUTOMATIC, HUMAN)


def test_every_stage_is_reachable_from_discovery():
    reached = {STAGE_DISCOVERED}
    frontier = [STAGE_DISCOVERED]
    while frontier:
        current = frontier.pop()
        for target in allowed_transitions(current):
            if target not in reached:
                reached.add(target)
                frontier.append(target)
    assert reached == set(PIPELINE_STAGES)


def test_allowed_transitions_are_ordered_by_lifecycle_position():
    targets = allowed_transitions(STAGE_DISCOVERED)
    assert targets == tuple(sorted(targets, key=stage_index))


# ---------------------------------------------------------------------------
# Routing from score and eligibility
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "score,expected",
    [
        (0, STAGE_BELOW_80),
        (79, STAGE_BELOW_80),
        (80, STAGE_REVIEW_80_89),
        (89, STAGE_REVIEW_80_89),
        (90, STAGE_DOC_90_PLUS),
        (100, STAGE_DOC_90_PLUS),
    ],
)
def test_stage_for_score_boundaries(score, expected):
    assert stage_for_score(score) == expected


def test_ineligible_job_is_routed_to_rejected():
    assert initial_stage(95, eligible=False) == STAGE_REJECTED


@pytest.mark.parametrize(
    "score,expected",
    [(10, STAGE_BELOW_80), (85, STAGE_REVIEW_80_89), (95, STAGE_DOC_90_PLUS)],
)
def test_eligible_job_is_routed_by_score(score, expected):
    assert initial_stage(score, eligible=True) == expected


# ---------------------------------------------------------------------------
# Automatic transitions
# ---------------------------------------------------------------------------


def test_new_job_starts_at_discovery():
    state = LifecycleState.start(datetime(2026, 11, 19, 9, 0))
    assert state.current_stage == STAGE_DISCOVERED
    assert state.history == (STAGE_DISCOVERED,)


def test_unrecorded_job_can_only_enter_at_discovery():
    with pytest.raises(InvalidTransition):
        LifecycleState().advance(STAGE_BELOW_80)


@pytest.mark.parametrize(
    "target",
    [STAGE_REJECTED, STAGE_BELOW_80, STAGE_REVIEW_80_89, STAGE_DOC_90_PLUS],
)
def test_evaluation_routes_are_automatic(target):
    state = LifecycleState.start().advance(target)
    assert state.current_stage == target


def test_document_pipeline_advances_without_human_input():
    state = LifecycleState.start()
    for target in (STAGE_DOC_90_PLUS, STAGE_DOCUMENTS_READY, STAGE_AWAITING_APPROVAL):
        state = state.advance(target)
    assert state.current_stage == STAGE_AWAITING_APPROVAL


# ---------------------------------------------------------------------------
# Human-gated transitions
# ---------------------------------------------------------------------------


def test_advancing_to_document_generation_requires_authorization():
    state = LifecycleState.start().advance(STAGE_REVIEW_80_89)
    with pytest.raises(AuthorizationRequired):
        state.advance(STAGE_DOC_90_PLUS)

    authorized = state.advance(
        STAGE_DOC_90_PLUS, authorization=_authorization(STAGE_DOC_90_PLUS)
    )
    assert authorized.current_stage == STAGE_DOC_90_PLUS


def test_authorization_for_a_different_stage_is_rejected():
    state = LifecycleState.start().advance(STAGE_REVIEW_80_89)
    with pytest.raises(AuthorizationRequired):
        state.advance(
            STAGE_DOC_90_PLUS, authorization=_authorization(STAGE_AWAITING_APPROVAL)
        )


def test_preparing_an_application_requires_authorization():
    state = LifecycleState.restore(
        [STAGE_DOC_90_PLUS, STAGE_DOCUMENTS_READY, STAGE_AWAITING_APPROVAL]
    )
    with pytest.raises(AuthorizationRequired):
        state.advance(STAGE_PREPARED)


def test_submission_requires_explicit_authorization():
    state = LifecycleState.restore(
        [
            STAGE_DOC_90_PLUS,
            STAGE_DOCUMENTS_READY,
            STAGE_AWAITING_APPROVAL,
            STAGE_PREPARED,
        ]
    )
    with pytest.raises(AuthorizationRequired):
        state.advance(STAGE_SUBMITTED)

    submitted = state.advance(
        STAGE_SUBMITTED, authorization=_authorization(STAGE_SUBMITTED)
    )
    assert submitted.current_stage == STAGE_SUBMITTED


def test_rejected_job_cannot_jump_to_submitted():
    state = LifecycleState.start().advance(STAGE_REJECTED)
    with pytest.raises(InvalidTransition):
        state.advance(STAGE_SUBMITTED, authorization=_authorization(STAGE_SUBMITTED))


def test_rejected_job_can_be_reviewed_by_a_human():
    state = LifecycleState.start().advance(STAGE_REJECTED)
    reviewed = state.advance(
        STAGE_AWAITING_APPROVAL, authorization=_authorization(STAGE_AWAITING_APPROVAL)
    )
    assert reviewed.current_stage == STAGE_AWAITING_APPROVAL


def test_backward_transition_is_not_permitted():
    state = LifecycleState.restore([STAGE_REVIEW_80_89])
    with pytest.raises(InvalidTransition):
        state.advance(STAGE_BELOW_80)


def test_transition_rules_mark_human_edges():
    assert transition_rule(STAGE_REVIEW_80_89, STAGE_DOC_90_PLUS).requires_human
    assert not transition_rule(STAGE_DOC_90_PLUS, STAGE_DOCUMENTS_READY).requires_human
    assert transition_rule(STAGE_AWAITING_APPROVAL, STAGE_PREPARED).requires_human
    assert transition_rule(STAGE_PREPARED, STAGE_SUBMITTED).requires_human


# ---------------------------------------------------------------------------
# Idempotency and history
# ---------------------------------------------------------------------------


def test_reapplying_the_current_stage_is_a_no_op():
    state = LifecycleState.restore([STAGE_BELOW_80])
    assert state.advance(STAGE_BELOW_80) is state


def test_history_never_repeats_a_stage():
    state = LifecycleState.start()
    state = state.advance(STAGE_BELOW_80)
    state = state.advance(STAGE_BELOW_80)
    state = state.advance(
        STAGE_REVIEW_80_89, authorization=_authorization(STAGE_REVIEW_80_89)
    )
    assert state.history == (STAGE_DISCOVERED, STAGE_BELOW_80, STAGE_REVIEW_80_89)
    assert len(set(state.history)) == len(state.history)


def test_restore_uses_the_last_stage_as_current():
    state = LifecycleState.restore([STAGE_DOC_90_PLUS, STAGE_DOCUMENTS_READY])
    assert state.current_stage == STAGE_DOCUMENTS_READY


def test_restore_of_empty_history_is_unrecorded():
    state = LifecycleState.restore([])
    assert state.current_stage is None
    assert state.history == ()


def test_inconsistent_history_is_rejected():
    with pytest.raises(ValueError):
        LifecycleState(
            current_stage=STAGE_DOC_90_PLUS,
            history=(STAGE_DOCUMENTS_READY,),
        )


def test_duplicate_history_is_rejected():
    with pytest.raises(ValueError):
        LifecycleState.restore([STAGE_BELOW_80, STAGE_BELOW_80])


def test_state_without_stage_cannot_have_history():
    with pytest.raises(ValueError):
        LifecycleState(current_stage=None, history=(STAGE_DISCOVERED,))


# ---------------------------------------------------------------------------
# Authorization record
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("actor,reason", [("", "ok"), ("jacob", "  ")])
def test_authorization_requires_actor_and_reason(actor, reason):
    with pytest.raises(ValueError):
        Authorization(
            target_stage=STAGE_PREPARED,
            actor=actor,
            reason=reason,
            granted_at=datetime(2026, 11, 19),
        )


def test_authorization_rejects_unknown_stage():
    with pytest.raises(ValueError):
        Authorization(
            target_stage="Applications archived",
            actor="jacob",
            reason="cleanup",
            granted_at=datetime(2026, 11, 19),
        )
