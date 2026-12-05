"""User-run synthetic dialogue capability trace; no dataset or Agent execution."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path

from evaluator.local_evaluator import customer_reply
from starter.constraint_comparison import assess_candidate_constraints
from starter.dialogue import DialogueDecision, LIGHT_UNCERTAINTY, asked_attributes, select_question
from starter.eligibility import partition_candidate_eligibility
from starter.fusion import FusedCandidate
from starter.intent import ObservedClaim
from starter.ranking import build_ranking_records, order_ranking_records
from starter.response import assemble_response, validate_response
from starter.session_state import SessionStateStore


POLICIES = ("recommend_only", "branch_impact")


@dataclass(frozen=True)
class ToyFixture:
    name: str
    distinct_scores: bool = False
    scenario: str = "browsing"
    initial_message: str = "I'm looking for bags, but I'm still exploring."
    prior_attribute: str | None = None
    inject_empty_reply: bool = False
    empty_pool: bool = False
    turn: int = 1
    invalid_response_probe: bool = False


def fixtures() -> tuple[ToyFixture, ...]:
    return (
        ToyFixture("useful_question"),
        ToyFixture("no_effect", distinct_scores=True),
        ToyFixture("no_preference", scenario="boundary"),
        ToyFixture("already_asked", prior_attribute="color", turn=3),
        ToyFixture("unresolved_reply", inject_empty_reply=True),
        ToyFixture("provisional_only", initial_message="I'm looking for bags. A key requirement is: waterproof."),
        ToyFixture("empty_pool", empty_pool=True),
        ToyFixture("final_turn", turn=10),
        ToyFixture("invalid_response", invalid_response_probe=True),
    )


def toy_inputs(fixture: ToyFixture):
    catalog = {
        "TOY-A": {"title": "bags", "features": ["red"], "details": {}, "rating_number": 0},
        "TOY-B": {"title": "bags", "features": ["blue"], "details": {}, "rating_number": 0},
    }
    pool = () if fixture.empty_pool else (
        FusedCandidate("TOY-A", 2.0 if fixture.distinct_scores else 1.0, ()),
        FusedCandidate("TOY-B", 1.0, ()),
    )
    return catalog, pool


def evaluate(pool, catalog, claims):
    assessed = tuple(
        assess_candidate_constraints(candidate, catalog[candidate.parent_asin], claims)
        for candidate in pool
    )
    retained, _ = partition_candidate_eligibility(assessed)
    ranked = order_ranking_records(
        build_ranking_records(retained, catalog, claims, LIGHT_UNCERTAINTY)
    )
    return assessed, retained, ranked


def snapshot(pool, catalog, state):
    assessed, retained, ranked = evaluate(pool, catalog, state.active_claims)
    return {
        "state": asdict(state),
        "already_asked": sorted(asked_attributes(state)),
        "assessments": [asdict(result) for result in assessed],
        "retained_ids": [result.candidate.parent_asin for result in retained],
        "ranking": [asdict(record) for record in ranked],
    }, retained, ranked


def branch_records(decision, pool, catalog, claims):
    records = []
    for question in decision.question_values:
        record = asdict(question)
        for branch, detail in zip(question.branches, record["branches"]):
            branch_claims = tuple(
                claim for claim in claims if claim.attribute != question.attribute
            ) + (ObservedClaim(
                question.attribute, branch.value,
                "indifferent" if branch.value is None else "preferred",
            ),)
            assessed, retained, ranked = evaluate(pool, catalog, branch_claims)
            detail.update({
                "claims": [asdict(claim) for claim in branch_claims],
                "assessments": [asdict(result) for result in assessed],
                "retained_ids": [result.candidate.parent_asin for result in retained],
                "ranking": [asdict(item) for item in ranked],
            })
        records.append(record)
    return records


def target_rank(ranked, target):
    return next((index for index, record in enumerate(ranked, 1) if record.parent_asin == target), None)


def trace_fixture(fixture: ToyFixture, policy: str) -> dict:
    if policy not in POLICIES:
        raise ValueError(f"Unknown policy: {policy}")
    catalog, pool = toy_inputs(fixture)
    # Explicit synthetic card, never reconstructed from a target's catalog row.
    sample = {
        "scenario_type": fixture.scenario,
        "intent_card": {"hard_constraints": [], "soft_preferences": ["blue"]},
    }
    disclosed = set()
    boundary_used = False
    store = SessionStateStore()
    store.reset("toy")
    store.receive("toy", 1, fixture.initial_message)
    prior_reply = None
    if fixture.prior_attribute:
        prior_reply, boundary_used = customer_reply(
            sample, fixture.prior_attribute, disclosed, boundary_used
        )
        store.record_ask_attribute("toy", fixture.prior_attribute)
        store.receive("toy", fixture.turn - 1, prior_reply)
    before_state = store.get("toy")
    before, retained, ranked = snapshot(pool, catalog, before_state)
    decision = (
        select_question(retained, catalog, before_state.active_claims, asked_attributes(before_state), fixture.turn)
        if policy == "branch_impact" else DialogueDecision(None)
    )
    response = assemble_response(ranked, decision, catalog, fixture.turn)
    trace = {
        "fixture": asdict(fixture), "policy": policy,
        "catalog": catalog, "candidate_pool": [asdict(candidate) for candidate in pool],
        "before": before, "decision": asdict(decision),
        "question_records": branch_records(
            decision, tuple(result.candidate for result in retained), catalog, before_state.active_claims
        ),
        "response": response, "response_valid": True,
        "prior_simulator_reply": prior_reply,
        "simulator_reply": None, "consumed_reply": None,
        "reply_source": "not_consumed_final_turn" if fixture.turn == 10 else "official_customer_reply",
        "invalid_response_probe": None,
    }
    if fixture.turn < 10:
        reply, boundary_used = customer_reply(sample, decision.ask_attribute, disclosed, boundary_used)
        consumed = "" if fixture.inject_empty_reply else reply
        trace.update({
            "simulator_reply": reply, "boundary_used": boundary_used,
            "consumed_reply": consumed,
            "reply_source": (
                ("injected_empty_linked_reply_parser_failure_probe" if decision.ask_attribute
                 else "injected_empty_unlinked_control_probe")
                if fixture.inject_empty_reply else "official_customer_reply"
            ),
        })
        store.record_ask_attribute("toy", decision.ask_attribute)
        store.receive("toy", fixture.turn + 1, consumed)
    after_state = store.get("toy")
    after, next_retained, next_ranked = snapshot(pool, catalog, after_state)
    next_decision = (
        select_question(next_retained, catalog, after_state.active_claims, asked_attributes(after_state), fixture.turn + 1)
        if policy == "branch_impact" and fixture.turn < 10 else DialogueDecision(None)
    )
    next_response = assemble_response(next_ranked, next_decision, catalog, min(fixture.turn + 1, 10))
    trace.update({"after": after, "next_decision": asdict(next_decision),
                  "next_response": next_response, "next_response_valid": True})
    if fixture.invalid_response_probe:
        invalid = {**response, "recommendations": [{"parent_asin": "NOT-IN-TOY-CATALOG"}]}
        try:
            validate_response(invalid, ranked, decision, catalog, fixture.turn)
        except ValueError as error:
            trace["invalid_response_probe"] = {
                "label": "deliberately_invalid_response", "response": invalid,
                "valid": False, "caught_error": str(error),
            }
        else:
            raise AssertionError("Deliberately invalid response was accepted")
    # Target is used only for post-processing, after all runtime calls.
    trace["simulator_setup"] = sample
    trace["target_annotation"] = {
        "parent_asin": "TOY-B", "rank_before": target_rank(ranked, "TOY-B"),
        "rank_after": target_rank(next_ranked, "TOY-B"),
    }
    return trace


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Synthetic M6 toy comparison only; no dataset, holdout or Agent integration.")
    parser.add_argument("--output", type=Path, required=True, help="JSON trace output path")
    parser.add_argument("--policy", choices=(*POLICIES, "both"), default="both")
    args = parser.parse_args(argv)
    policies = POLICIES if args.policy == "both" else (args.policy,)
    report = {
        "scope": "Synthetic capability exercise; not official evaluator metrics or policy adoption.",
        "traces": [trace_fixture(fixture, policy) for fixture in fixtures() for policy in policies],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
