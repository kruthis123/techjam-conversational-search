from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from typing import Mapping, Sequence

from starter.constraint_comparison import SEARCH_FIELDS, _tokens, assess_candidate_constraints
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

    catalog_tokens = {
        result.candidate.parent_asin: {
            token for field in SEARCH_FIELDS
            for token in _tokens(catalog[result.candidate.parent_asin].get(field))
        }
        for result in retained
    }
    records = build_ranking_records(
        retained, catalog, claims, LIGHT_UNCERTAINTY,
        catalog_tokens_by_asin=catalog_tokens,
    )
    baseline_ordered = order_ranking_records(records)
    baseline_top = tuple(record.parent_asin for record in baseline_ordered[:10])
    baseline_uncertainty = _uncertainty(retained)
    # Branches replace only non-required claims, so all hard evidence is fixed.
    assessed = tuple(
        assess_candidate_constraints(result.candidate, catalog[result.candidate.parent_asin], claims)
        for result in retained
    )
    branch_retained, _ = partition_candidate_eligibility(assessed)
    branch_records = records if assessed == tuple(retained) else build_ranking_records(
        branch_retained, catalog, claims, LIGHT_UNCERTAINTY,
        catalog_tokens_by_asin=catalog_tokens,
    )
    branch_ordered = baseline_ordered if branch_records is records else order_ranking_records(branch_records)
    fixed_top = tuple(record.parent_asin for record in branch_ordered[:10])

    def higher_priority_key(record):
        return (record.direct_relevance - record.uncertainty_penalty, record.retrieval_evidence)

    key_counts = Counter(higher_priority_key(record) for record in branch_records)
    fixed_positions = all(key_counts[higher_priority_key(record)] == 1 for record in branch_ordered[:10])
    # Include every boundary tie: even rank eleven may enter after a soft reply.
    prefix = branch_ordered
    if branch_ordered:
        boundary_key = higher_priority_key(branch_ordered[:10][-1])
        prefix = tuple(record for record in branch_ordered if higher_priority_key(record) >= boundary_key)
    changed_statuses = sum(before.status != after.status for before, after in zip(retained, assessed))
    uncertainty_reduction = baseline_uncertainty - _uncertainty(assessed)
    preferred_tokens = tuple(
        set(_tokens(claim.value)) for claim in claims
        if claim.stance == "preferred" and claim.attribute != "budget"
    )
    preferred_tokens = tuple(tokens for tokens in preferred_tokens if tokens)
    questions = []
    for attribute, values in sorted(values_by_attribute.items()):
        if len(values) < 2:
            continue
        branches = []
        for value in (*sorted(values), None):
            branch_top = fixed_top
            if not fixed_positions:
                tokens = set(_tokens(value)) if attribute != "budget" else set()
                # Preserve M5's score order and sum exactly; adding to a cached sum
                # can round differently. Budget and empty token sets do not count.
                branch_tokens = preferred_tokens + ((tokens,) if tokens else ())
                ranked = []
                for record in prefix:
                    product_tokens = catalog_tokens[record.parent_asin]
                    scores = [len(tokens & product_tokens) / len(tokens) for tokens in branch_tokens]
                    ranked.append(replace(
                        record, soft_preference=sum(scores) / len(scores) if scores else 0.0,
                    ))
                branch_top = tuple(record.parent_asin for record in order_ranking_records(ranked)[:10])
            changed_positions = sum(
                (baseline_top[index] if index < len(baseline_top) else None)
                != (branch_top[index] if index < len(branch_top) else None)
                for index in range(max(len(baseline_top), len(branch_top)))
            )
            branches.append(BranchImpact(value, (
                changed_positions,
                changed_statuses,
                uncertainty_reduction,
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
