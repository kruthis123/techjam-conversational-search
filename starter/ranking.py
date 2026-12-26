from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from starter.constraint_comparison import SEARCH_FIELDS, _tokens
from starter.eligibility import AssessmentState, EligibilityResult
from starter.intent import ObservedClaim


@dataclass(frozen=True)
class RankingRecord:
    parent_asin: str
    direct_relevance: float
    uncertainty_penalty: float
    retrieval_evidence: float
    soft_preference: float
    popularity: int


@dataclass(frozen=True)
class UncertaintyPolicy:
    penalty_by_state: Mapping[AssessmentState, float]
    cap: float


UNCERTAIN_STATES = {
    AssessmentState.INFERRED,
    AssessmentState.UNKNOWN,
    AssessmentState.AMBIGUOUS,
    AssessmentState.UNRESOLVED,
}


def _mean_token_coverage(
    claims: Sequence[ObservedClaim],
    catalog_tokens: set[str],
) -> float:
    scores = []
    for claim in claims:
        claim_tokens = set(_tokens(claim.value))
        if claim_tokens:
            scores.append(len(claim_tokens & catalog_tokens) / len(claim_tokens))
    return sum(scores) / len(scores) if scores else 0.0


def build_ranking_records(
    retained: Sequence[EligibilityResult],
    catalog: Mapping[str, dict[str, object]],
    claims: Sequence[ObservedClaim],
    uncertainty_policy: UncertaintyPolicy,
    *,
    catalog_tokens_by_asin: Mapping[str, set[str]] | None = None,
) -> tuple[RankingRecord, ...]:
    """Build one explicit ranking record per retained candidate."""
    if not retained:
        return ()

    required_claims = tuple(
        claim
        for claim in claims
        if claim.stance == "required" and claim.attribute != "budget"
    )
    preferred_claims = tuple(
        claim
        for claim in claims
        if claim.stance == "preferred" and claim.attribute != "budget"
    )
    maximum_fused_score = max(result.candidate.score for result in retained)
    records = []

    for result in retained:
        raw_record = catalog[result.candidate.parent_asin]
        if catalog_tokens_by_asin is None:
            catalog_tokens = {
                token
                for field in SEARCH_FIELDS
                for token in _tokens(raw_record.get(field))
            }
        else:
            catalog_tokens = catalog_tokens_by_asin[result.candidate.parent_asin]
        uncertainty_penalty = min(
            sum(
                uncertainty_policy.penalty_by_state[assessment.state]
                for assessment in result.assessments
                if assessment.state in UNCERTAIN_STATES
            ),
            uncertainty_policy.cap,
        )
        records.append(
            RankingRecord(
                parent_asin=result.candidate.parent_asin,
                direct_relevance=_mean_token_coverage(
                    required_claims,
                    catalog_tokens,
                ),
                uncertainty_penalty=uncertainty_penalty,
                retrieval_evidence=result.candidate.score / maximum_fused_score,
                soft_preference=_mean_token_coverage(
                    preferred_claims,
                    catalog_tokens,
                ),
                popularity=raw_record["rating_number"],
            )
        )

    return tuple(records)


def order_ranking_records(
    records: Sequence[RankingRecord],
) -> tuple[RankingRecord, ...]:
    """Order explicit ranking records by the accepted M5 policy."""
    return tuple(
        sorted(
            records,
            key=lambda record: (
                -(record.direct_relevance - record.uncertainty_penalty),
                -record.retrieval_evidence,
                -record.soft_preference,
                -record.popularity,
                record.parent_asin,
            ),
        )
    )
