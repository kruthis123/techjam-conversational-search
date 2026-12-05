from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform
import shlex

import sklearn

from evaluator.local_evaluator import catalog_index
from experiments.m3_compare_routes import ROUTE_NAMES
from experiments.m4_compare_fusion_eligibility import (
    CANONICAL_TUNING_PATH,
    PreparedMessage,
    ScoringLabel,
    execute_routes,
    load_prepared_tuning,
    prepare_tuning_session,
)
from experiments.prepare_m4_split import sha256_file
from starter.constraint_comparison import assess_candidate_constraints
from starter.dense_retrieval import DenseRetriever
from starter.eligibility import (
    AssessmentState,
    EligibilityResult,
    partition_candidate_eligibility,
)
from starter.facet_retrieval import FacetRetriever
from starter.fusion import RRF_RANK_CONSTANT, apply_candidate_budget, fuse_candidates
from starter.intent import parse_intent
from starter.lexical_retrieval import LexicalRetriever
from starter.ranking import (
    RankingRecord,
    UncertaintyPolicy,
    build_ranking_records,
    order_ranking_records,
)
from starter.retrieval import build_retrieval_query


ROUTE_DEPTH = 100
CANDIDATE_CUTOFF = 300


def _policy(inferred: float, other: float, cap: float) -> UncertaintyPolicy:
    return UncertaintyPolicy(
        {
            AssessmentState.INFERRED: inferred,
            AssessmentState.UNKNOWN: other,
            AssessmentState.AMBIGUOUS: other,
            AssessmentState.UNRESOLVED: other,
        },
        cap,
    )


POLICIES = {
    "no_uncertainty": _policy(0.0, 0.0, 0.0),
    "light_uncertainty": _policy(0.02, 0.05, 0.10),
    "moderate_uncertainty": _policy(0.05, 0.10, 0.20),
}
POLICY_NAMES = ("fusion_order", *POLICIES)


def process_prepared_message(
    prepared: PreparedMessage,
    products: dict[str, dict],
    retrievers: dict[str, object],
) -> dict:
    """Build fixed retained candidates and policy records without target labels."""
    claims = parse_intent(prepared.message).claims
    query = build_retrieval_query(claims)
    route_hits = execute_routes(query, retrievers, ROUTE_DEPTH)
    candidates = apply_candidate_budget(fuse_candidates(route_hits), CANDIDATE_CUTOFF)
    results = tuple(
        assess_candidate_constraints(candidate, products[candidate.parent_asin], claims)
        for candidate in candidates
    )
    retained, _ = partition_candidate_eligibility(results)
    records_by_policy = {
        name: build_ranking_records(retained, products, claims, policy)
        for name, policy in POLICIES.items()
    }
    return {
        "sample_id": prepared.sample_id,
        "message": prepared.message,
        "query": query,
        "results": results,
        "retained": retained,
        "records_by_policy": records_by_policy,
    }


def _target_rank(target: str, identities: tuple[str, ...]) -> int | None:
    return identities.index(target) + 1 if target in identities else None


def _record_values(record: RankingRecord | None) -> dict | None:
    if record is None:
        return None
    return {
        "direct_relevance": record.direct_relevance,
        "uncertainty_penalty": record.uncertainty_penalty,
        "adjusted_relevance": record.direct_relevance - record.uncertainty_penalty,
        "retrieval_evidence": record.retrieval_evidence,
        "soft_preference": record.soft_preference,
        "popularity": record.popularity,
    }


def _rounded_order(records: tuple[RankingRecord, ...]) -> tuple[RankingRecord, ...]:
    return tuple(
        sorted(
            records,
            key=lambda record: (
                -round(record.direct_relevance - record.uncertainty_penalty, 2),
                -record.retrieval_evidence,
                -record.soft_preference,
                -record.popularity,
                record.parent_asin,
            ),
        )
    )


def summarize_policy(
    target: str,
    fusion_identities: tuple[str, ...],
    records: tuple[RankingRecord, ...],
) -> dict:
    ordered = order_ranking_records(records)
    rounded = _rounded_order(records)
    identities = tuple(record.parent_asin for record in ordered)
    rounded_identities = tuple(record.parent_asin for record in rounded)
    fusion_rank = _target_rank(target, fusion_identities)
    target_rank = _target_rank(target, identities)
    rounded_target_rank = _target_rank(target, rounded_identities)
    target_record = next(
        (record for record in records if record.parent_asin == target),
        None,
    )
    return {
        "target_rank": target_rank,
        "target_movement": (
            fusion_rank - target_rank
            if fusion_rank is not None and target_rank is not None
            else None
        ),
        "target_entered_top_ten": bool(
            (fusion_rank is None or fusion_rank > 10)
            and target_rank is not None
            and target_rank <= 10
        ),
        "target_left_top_ten": bool(
            fusion_rank is not None
            and fusion_rank <= 10
            and (target_rank is None or target_rank > 10)
        ),
        "top_ten": list(identities[:10]),
        "target_features": _record_values(target_record),
        "sensitivity": {
            "rounded_target_rank": rounded_target_rank,
            "rounded_top_ten": list(rounded_identities[:10]),
            "top_ten_changed": identities[:10] != rounded_identities[:10],
            "target_rank_changed": target_rank != rounded_target_rank,
        },
    }


def summarize_session(
    label: ScoringLabel,
    scenario_type: str,
    processed: dict,
) -> dict:
    """Add target evidence only after fixed candidate processing is complete."""
    target = label.target_parent_asin
    fusion_identities = tuple(
        result.candidate.parent_asin for result in processed["retained"]
    )
    fusion_rank = _target_rank(target, fusion_identities)
    target_result = next(
        (
            result
            for result in processed["results"]
            if result.candidate.parent_asin == target
        ),
        None,
    )
    no_uncertainty_record = next(
        (
            record
            for record in processed["records_by_policy"]["no_uncertainty"]
            if record.parent_asin == target
        ),
        None,
    )
    policies = {
        "fusion_order": {
            "target_rank": fusion_rank,
            "target_movement": 0 if fusion_rank is not None else None,
            "target_entered_top_ten": False,
            "target_left_top_ten": False,
            "top_ten": list(fusion_identities[:10]),
            "target_features": _record_values(no_uncertainty_record),
            "sensitivity": None,
        }
    }
    policies.update(
        {
            name: summarize_policy(target, fusion_identities, records)
            for name, records in processed["records_by_policy"].items()
        }
    )
    return {
        "sample_id": processed["sample_id"],
        "scenario_type": scenario_type,
        "message": processed["message"],
        "query": processed["query"],
        "target_parent_asin": target,
        "target_eligibility": {
            "present_at_cutoff": target_result is not None,
            "status": target_result.status.value if target_result else None,
        },
        "policies": policies,
    }


def _metrics(sessions: list[dict], policy_name: str) -> dict:
    ranks = [session["policies"][policy_name]["target_rank"] for session in sessions]
    count = len(ranks)
    return {
        "mrr": round(
            sum(1 / rank for rank in ranks if rank is not None and rank <= 10) / count,
            6,
        ) if count else 0.0,
        "hit_rate_at_10": round(
            sum(rank is not None and rank <= 10 for rank in ranks) / count,
            6,
        ) if count else 0.0,
        "targets_entered_top_ten": sum(
            session["policies"][policy_name]["target_entered_top_ten"]
            for session in sessions
        ),
        "targets_left_top_ten": sum(
            session["policies"][policy_name]["target_left_top_ten"]
            for session in sessions
        ),
    }


def build_report(sessions: list[dict], reproducibility: dict | None = None) -> dict:
    scenarios = sorted({session["scenario_type"] for session in sessions})
    policy_summaries = {}
    for policy_name in POLICY_NAMES:
        policy_summaries[policy_name] = {
            "overall": _metrics(sessions, policy_name),
            "by_scenario": {
                scenario: _metrics(
                    [
                        session
                        for session in sessions
                        if session["scenario_type"] == scenario
                    ],
                    policy_name,
                )
                for scenario in scenarios
            },
            "sensitivity": {
                "changed_top_ten_count": sum(
                    bool(session["policies"][policy_name]["sensitivity"])
                    and session["policies"][policy_name]["sensitivity"][
                        "top_ten_changed"
                    ]
                    for session in sessions
                ),
                "target_rank_change_count": sum(
                    bool(session["policies"][policy_name]["sensitivity"])
                    and session["policies"][policy_name]["sensitivity"][
                        "target_rank_changed"
                    ]
                    for session in sessions
                ),
            },
        }

    report = {
        "split": "tuning",
        "sample_count": len(sessions),
        "policies": policy_summaries,
        "sessions": sessions,
    }
    if reproducibility is not None:
        report["reproducibility"] = reproducibility
    return report


def build_reproducibility_manifest(
    split_manifest: dict,
    catalog_path: Path,
    command: str,
) -> dict:
    return {
        "split": {
            "split_id": split_manifest["split_id"],
            "method": split_manifest["method"],
            "seed_statement": split_manifest["seed_statement"],
            "source": split_manifest["source"],
            "partitions": split_manifest["partitions"],
        },
        "inputs": {
            "catalog": {"path": str(catalog_path), "sha256": sha256_file(catalog_path)},
            "tuning": {
                "path": str(CANONICAL_TUNING_PATH),
                "sha256": sha256_file(CANONICAL_TUNING_PATH),
            },
        },
        "command": command,
        "environment": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
        },
        "configuration": {
            "route_names": list(ROUTE_NAMES),
            "route_depth": ROUTE_DEPTH,
            "candidate_cutoff": CANDIDATE_CUTOFF,
            "fusion": "reciprocal_rank_fusion",
            "rrf_rank_constant": RRF_RANK_CONSTANT,
            "feature_definitions": {
                "direct_relevance": "mean required non-budget distinct-token coverage",
                "retrieval_evidence": "retained-set normalized fused RRF score",
                "soft_preference": "mean preferred non-budget distinct-token coverage",
                "uncertainty_penalty": "capped sum over uncertain hard assessments",
                "popularity": "catalog rating_number",
            },
            "policies": {
                name: {
                    "penalty_by_state": {
                        state.value: value
                        for state, value in policy.penalty_by_state.items()
                    },
                    "cap": policy.cap,
                }
                for name, policy in POLICIES.items()
            },
            "sensitivity": "round adjusted relevance to two decimals before tie groups",
        },
    }


def compare_ranking(
    samples: list[dict],
    products: dict[str, dict],
    categories: dict[str, list[str]],
) -> dict:
    retrievers = {
        "lexical": LexicalRetriever(products),
        "facet": FacetRetriever(products),
        "svd_256": DenseRetriever(products, dimensions=256),
    }
    sessions = []
    for sample in samples:
        prepared, label = prepare_tuning_session(sample, categories, products)
        processed = process_prepared_message(prepared, products, retrievers)
        sessions.append(
            summarize_session(label, str(sample["scenario_type"]), processed)
        )
    return build_report(sessions)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Prepare the tuning-only M5 ranking report from canonical "
            "data/m4_tuning.jsonl and data/m4_split_manifest.json; uses fixed "
            "cutoff 300, never evaluates holdout, and never selects a policy"
        )
    )
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--output", required=True)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        tuning, split_manifest = load_prepared_tuning()
    except (KeyError, ValueError, json.JSONDecodeError) as error:
        parser.error(str(error))

    _, categories, products = catalog_index(args.catalog)
    report = compare_ranking(tuning, products, categories)
    command = shlex.join(
        [
            "uv", "run", "--python", "3.12", "python", "-m",
            "experiments.m5_compare_ranking",
            "--catalog", args.catalog,
            "--output", args.output,
        ]
    )
    report["reproducibility"] = build_reproducibility_manifest(
        split_manifest,
        Path(args.catalog),
        command,
    )
    output = json.dumps(report, indent=2) + "\n"
    Path(args.output).write_text(output, encoding="utf-8")
    print(output, end="")


if __name__ == "__main__":
    main()
