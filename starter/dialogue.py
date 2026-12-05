from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from starter.constraint_comparison import assess_candidate_constraints
from starter.eligibility import (
    AssessmentState,
    EligibilityResult,
    partition_candidate_eligibility,
)
from starter.intent import ObservedClaim, _classify
from starter.ranking import (
    UNCERTAIN_STATES,
    UncertaintyPolicy,
    build_ranking_records,
    order_ranking_records,
)
from starter.session_state import SessionState


LIGHT_UNCERTAINTY = UncertaintyPolicy(
    {
        AssessmentState.INFERRED: 0.02,
        AssessmentState.UNKNOWN: 0.05,
        AssessmentState.AMBIGUOUS: 0.05,
        AssessmentState.UNRESOLVED: 0.05,
    },
    cap=0.10,
)


@dataclass(frozen=True)
class BranchImpact:
    value: str | None  # None is the indifference branch.
    impact: tuple[int, int, int]


@dataclass(frozen=True)
class QuestionValue:
    attribute: str
    coverage: float
    branches: tuple[BranchImpact, ...]
    mean_impact: tuple[float, float, float]


@dataclass(frozen=True)
class DialogueDecision:
    ask_attribute: str | None
    question_values: tuple[QuestionValue, ...] = ()
    diagnostic: str | None = None


def asked_attributes(state: SessionState) -> set[str]:
    """Include unanswered and unresolved questions, not just resolved claims."""
    return {
        attribute
        for attribute in (
            *(record.ask_attribute for record in state.turns),
            state.pending_ask_attribute,
        )
        if attribute is not None
    }


def _top_ten(
    retained: Sequence[EligibilityResult],
    catalog: Mapping[str, dict[str, object]],
    claims: Sequence[ObservedClaim],
) -> tuple[str, ...]:
    records = build_ranking_records(retained, catalog, claims, LIGHT_UNCERTAINTY)
    return tuple(record.parent_asin for record in order_ranking_records(records)[:10])


def _uncertainty(results: Sequence[EligibilityResult]) -> int:
    return sum(
        assessment.state in UNCERTAIN_STATES
        for result in results
        for assessment in result.assessments
    )


def select_question(
    retained: Sequence[EligibilityResult],
    catalog: Mapping[str, dict[str, object]],
    claims: Sequence[ObservedClaim],
    already_asked: set[str],
    turn: int,
) -> DialogueDecision:
    """Compare equal-weight raw-catalog reply branches on one retained pool.

    Impact counts changed top-ten slots, changed eligibility statuses, then
    reductions in uncertain hard assessments. These are proxies, not predicted
    target gains. Preferred replies normally affect only ranking under M4.
    """
    if not retained:
        return DialogueDecision(None, diagnostic="No suitable match; investigate the empty retained pool.")
    if turn >= 10:
        return DialogueDecision(None)

    established = {
        claim.attribute for claim in claims
        if claim.stance not in {"inferred", "unresolved", "unknown"}
    }
    values_by_attribute: dict[str, set[str]] = {}
    covered_by_attribute: dict[str, set[str]] = {}
    for result in retained:
        asin = result.candidate.parent_asin
        record = catalog[asin]
        # Preserve whole feature strings and detail entries; do not select
        # hidden-card slots or derive values from titles or target labels.
        values = list(record.get("features") or [])
        values.extend(
            f"{key}: {value}" for key, value in (record.get("details") or {}).items()
        )
        for value in values:
            if not value.strip():
                continue
            attribute = _classify(value)
            if attribute in established or attribute in already_asked:
                continue
            values_by_attribute.setdefault(attribute, set()).add(value)
            covered_by_attribute.setdefault(attribute, set()).add(asin)

    baseline_top = _top_ten(retained, catalog, claims)
    baseline_uncertainty = _uncertainty(retained)
    questions = []
    for attribute, values in sorted(values_by_attribute.items()):
        if len(values) < 2:
            continue
        branches = []
        for value in (*sorted(values), None):
            reply = ObservedClaim(
                attribute, value, "indifferent" if value is None else "preferred"
            )
            branch_claims = tuple(
                claim for claim in claims if claim.attribute != attribute
            ) + (reply,)
            assessed = tuple(
                assess_candidate_constraints(
                    result.candidate, catalog[result.candidate.parent_asin], branch_claims
                )
                for result in retained
            )
            branch_retained, _ = partition_candidate_eligibility(assessed)
            branch_top = _top_ten(branch_retained, catalog, branch_claims)
            changed_positions = sum(
                (baseline_top[index] if index < len(baseline_top) else None)
                != (branch_top[index] if index < len(branch_top) else None)
                for index in range(max(len(baseline_top), len(branch_top)))
            )
            branches.append(BranchImpact(value, (
                changed_positions,
                sum(before.status != after.status for before, after in zip(retained, assessed)),
                baseline_uncertainty - _uncertainty(assessed),
            )))
        mean = tuple(
            sum(branch.impact[index] for branch in branches) / len(branches)
            for index in range(3)
        )
        questions.append(QuestionValue(
            attribute,
            len(covered_by_attribute[attribute]) / len(retained),
            tuple(branches),
            mean,
        ))

    # Alphabetical iteration preserves the attribute-name tie break.
    best = max(questions, key=lambda question: question.mean_impact, default=None)
    selected = best.attribute if best and best.mean_impact > (0, 0, 0) else None
    return DialogueDecision(selected, tuple(questions))
