"""User-run fixed tuning evaluation; labels are attached only after evaluate."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import resource
import shlex
import sys
from time import perf_counter

from evaluator.local_evaluator import (
    catalog_index, evaluate, materialize_hidden_fields, metric_summary,
)
from experiments.m4_compare_fusion_eligibility import (
    CANONICAL_MANIFEST_PATH, CANONICAL_TUNING_PATH, load_prepared_tuning,
)
from experiments.prepare_m4_split import sha256_file
from starter.agent import Agent
from starter.dialogue import LIGHT_UNCERTAINTY


def error_record(error: Exception) -> dict:
    return {"type": type(error).__name__, "message": str(error)}


class MeasuredAgent:
    """Observe official calls without changing responses or simulator control."""

    def __init__(self, agent):
        self.agent = agent
        self.calls = []
        self.session_id = None

    def reset(self, session_id, user_profile):
        self.session_id = session_id
        self.calls = []
        self.agent.reset(session_id, user_profile)

    def respond(self, session_id, user_message, turn, top_k):
        call = {"turn": turn, "error": None}
        self.calls.append(call)
        started = perf_counter()
        try:
            return self.agent.respond(session_id, user_message, turn, top_k)
        except Exception as error:
            call["error"] = error_record(error)
            raise
        finally:
            call["latency_seconds"] = perf_counter() - started


def target_observation(diagnostic: dict, target: str) -> dict:
    """Missing stage keys mean unavailable evidence, not an observed absence."""
    def rank(identities):
        return identities.index(target) + 1 if target in identities else None

    ranks = {}
    if "route_hits" in diagnostic:
        ranks["routes"] = {
            name: rank([hit["parent_asin"] for hit in hits])
            for name, hits in diagnostic["route_hits"].items()
        }
    for field, stage in (("fused_ids", "union"), ("cutoff_ids", "cutoff")):
        if field in diagnostic:
            ranks[stage] = rank(diagnostic[field])
    if "eligibility" in diagnostic:
        ranks["eligibility"] = rank([
            item["candidate"]["parent_asin"] for item in diagnostic["eligibility"]
            if item["status"] != "ineligible"
        ])
    if "ranking" in diagnostic:
        ranks["ranking"] = rank([item["parent_asin"] for item in diagnostic["ranking"]])
    if "top_ten" in diagnostic:
        ranks["emission"] = rank(diagnostic["top_ten"])
    stages = ("union", "cutoff", "eligibility", "ranking", "emission")
    losses = [
        f"{before}_to_{after}"
        for before, after in zip(stages, stages[1:])
        if ranks.get(before) is not None and after in ranks and ranks[after] is None
    ]
    if "union" in ranks and ranks["union"] is None:
        losses.insert(0, "absent_from_route_union")
    return {"ranks": ranks, "observed_loss_boundaries": losses}


def summarize_metrics(outcomes: list[dict]) -> dict:
    summary = metric_summary(outcomes)
    summary["hit_count"] = sum(item["hit"] for item in outcomes)
    summary["miss_count"] = len(outcomes) - summary["hit_count"]
    if outcomes:
        efficiency = max(0.0, min(1.0, (11.0 - summary["mttc"]) / 10.0))
        score = 0.50 * summary["hit_rate_at_10"] + 0.30 * summary["mrr"] + 0.20 * efficiency
        summary.update(efficiency=round(efficiency, 6), recommended_technical_score=round(score, 6))
    return summary


def annotate_session(sample: dict, outcome: dict, diagnostics: list, calls: list, products: dict) -> dict:
    target = str(sample["ground_truth"]["parent_asin"])
    # The official helper supplies the same override boundary after evaluation.
    _, behavior = materialize_hidden_fields(sample, products)
    override_turn = (behavior.get("override") or {}).get("turn") if sample["scenario_type"] == "intent_override" else None
    turns = []
    for diagnostic in diagnostics:
        observation = target_observation(diagnostic, target)
        before_override = override_turn is not None and diagnostic["turn"] < int(override_turn)
        turns.append({
            "diagnostic": diagnostic, "target": observation,
            "pre_override_target_emitted": before_override and observation["ranks"].get("emission") is not None,
            "official_conversion": outcome["first_hit_turn"] == diagnostic["turn"],
        })
    questions = []
    for before, after in zip(turns, turns[1:]):
        previous, current = before["diagnostic"], after["diagnostic"]
        attribute = previous.get("output", {}).get("ask_attribute")
        if attribute is not None:
            questions.append({
                "asked_turn": previous["turn"], "attribute": attribute,
                "reply": current["message"],
                "override_delivered": override_turn is not None and current["turn"] == int(override_turn),
                "claims_changed": previous.get("active_claims") != current.get("active_claims"),
                "top_ten_changed": previous.get("top_ten") != current.get("top_ten"),
                "target_rank_before": before["target"]["ranks"].get("emission"),
                "target_rank_after": after["target"]["ranks"].get("emission"),
            })
    contradictions = [
        {"turn": diagnostic["turn"], "parent_asin": item["candidate"]["parent_asin"]}
        for diagnostic in diagnostics for item in diagnostic.get("eligibility", [])
        if (item["status"] != "ineligible"
            or item["candidate"]["parent_asin"] in diagnostic.get("top_ten", [])
            or any(record["parent_asin"] == item["candidate"]["parent_asin"]
                   for record in diagnostic.get("ranking", [])))
        and any(assessment["state"] == "confirmed_contradiction" for assessment in item["assessments"])
    ]
    errors = [call for call in calls if call["error"] is not None]
    recorded_errors = [item["error"] for item in diagnostics if item.get("error")]
    missing_evidence = len(calls) != len(diagnostics) or any(
        not item.get("error") and "output" not in item for item in diagnostics
    )
    return {
        "official": outcome, "target_parent_asin": target, "turns": turns,
        "calls": calls, "question_observations": questions,
        "guardrails": {
            "call_errors": errors, "recorded_errors": recorded_errors,
            "retained_contradictions": contradictions, "missing_turn_evidence": missing_evidence,
        },
        "valid_for_acceptance": not (errors or recorded_errors or contradictions or missing_evidence),
    }


def run_repeat(samples: list[dict], catalog_path: Path) -> dict:
    started = perf_counter()
    result = {"sessions": [], "initialization_error": None, "evaluation_error": None,
              "reported_token_usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}
    print("Initializing agent and catalog...", flush=True)
    try:
        agent = MeasuredAgent(Agent(catalog_path))
        catalog = catalog_index(catalog_path)
    except Exception as error:
        result["initialization_error"] = error_record(error)
    result["initialization_seconds"] = perf_counter() - started
    print(f"Initialization finished in {result['initialization_seconds']:.3f}s; "
          f"error={result['initialization_error']}", flush=True)
    if result["initialization_error"] is None:
        for index, sample in enumerate(samples, 1):
            print(f"Session {index}/{len(samples)} starting: {sample['sample_id']}", flush=True)
            try:
                official = evaluate(agent, [sample], *catalog)
            except Exception as error:
                result["evaluation_error"] = {"sample_id": sample["sample_id"], **error_record(error)}
                break
            for key, value in official["reported_token_usage"].items():
                result["reported_token_usage"][key] += value
            diagnostics = deepcopy(agent.agent.diagnostics.get(agent.session_id, []))
            session = annotate_session(sample, official["sessions"][0], diagnostics, deepcopy(agent.calls), catalog[2])
            session["session_id"] = agent.session_id
            result["sessions"].append(session)
            print(f"Session {index}/{len(samples)} completed: {sample['sample_id']}; "
                  f"valid_for_acceptance={session['valid_for_acceptance']}", flush=True)
    outcomes = [session["official"] for session in result["sessions"]]
    result["overall"] = summarize_metrics(outcomes)
    result["scenario_metrics"] = {
        scenario: summarize_metrics([item for item in outcomes if item["scenario_type"] == scenario])
        for scenario in sorted({item["scenario_type"] for item in outcomes})
    }
    diagnostics = [turn["diagnostic"] for session in result["sessions"] for turn in session["turns"]]
    result["signals"] = {
        "unresolved_turns": sum(bool(item.get("unresolved")) for item in diagnostics),
        "empty_pool_turns": sum(item.get("cutoff_ids") == [] or item.get("ranking") == [] for item in diagnostics),
        "stagnant_turns": sum(bool(item.get("stagnation")) for item in diagnostics),
        "loss_boundaries": dict(Counter(
            boundary for session in result["sessions"] for turn in session["turns"]
            for boundary in turn["target"]["observed_loss_boundaries"]
        )),
    }
    result["run_seconds"] = perf_counter() - started
    result["peak_rss"] = {"value": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                          "unit": "bytes" if sys.platform == "darwin" else "KiB" if sys.platform.startswith("linux") else "platform native"}
    result["valid_for_acceptance"] = (
        result["initialization_error"] is None and result["evaluation_error"] is None
        and len(outcomes) == len(samples) and bool(outcomes)
        and all(session["valid_for_acceptance"] for session in result["sessions"])
    )
    return result


def compare_repeats(runs: list[dict]) -> dict:
    outcomes = [[session["official"] for session in run["sessions"]] for run in runs]
    behaviors = [
        [[{key: value for key, value in turn["diagnostic"].items() if key != "timings"}
          for turn in session["turns"]] for session in run["sessions"]]
        for run in runs
    ]
    checked = len(runs) >= 2
    return {
        "checked": checked,
        "outcomes_equal": all(items == outcomes[0] for items in outcomes[1:]) if checked else None,
        "behavior_equal": all(items == behaviors[0] for items in behaviors[1:]) if checked else None,
        "ignored": ["session_id", "stage/turn/initialization/run timings", "process peak RSS"],
    }


def reproducibility_manifest(split: dict, catalog_path: Path, command: str) -> dict:
    sources = sorted({
        *Path("starter").glob("*.py"), *Path("experiments").glob("*.py"),
        Path("evaluator/local_evaluator.py"), Path("pyproject.toml"), Path("uv.lock"),
        Path("docs/agent_api_contract.json"), Path("docs/evaluation_config.json"),
    })
    return {
        "command": command, "split": split,
        "inputs": {name: {"path": str(path), "sha256": sha256_file(path) if path.is_file() else None} for name, path in (
            ("catalog", catalog_path), ("tuning", CANONICAL_TUNING_PATH), ("manifest", CANONICAL_MANIFEST_PATH),
        )},
        "source_hashes": {str(path): sha256_file(path) for path in sources},
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "dependencies": {name: version(name) for name in ("scikit-learn", "numpy", "scipy")},
                        "execution_environment": {key: os.environ.get(key) for key in (
                            "PYTHONHASHSEED", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "UV_CACHE_DIR",
                        )}},
        "configuration": {
            "routes": ["lexical", "facet", "svd_256"], "route_depth": 100,
            "svd_dimensions": 256, "rrf_rank_constant": 60, "candidate_cutoff": 300,
            "uncertainty": asdict(LIGHT_UNCERTAINTY), "ranking": "exact lexicographic comparison",
            "questions": "M6 equal-weight branch impact with safeguards", "profile": "ignored",
            "top_k": 10, "max_turns": 10, "llm": None,
        },
        "randomness": {"svd_random_state": 0,
                       "evaluator": "random.Random(sample_id + NUL + scenario_type); UUID session IDs only",
                       "split": split["seed_statement"]},
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(
        "Fixed M7 evaluation of canonical data/m4_tuning.jsonl with data/m4_split_manifest.json. "
        "User-run only; no holdout or dataset override; no hard timeout."
    ))
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--repeats", type=int, default=2, help="independent runs (default: 2)")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    # Fixed loader validates canonical paths, hashes and IDs before initialization.
    samples, split = load_prepared_tuning()
    manifest = reproducibility_manifest(split, Path(args.catalog), shlex.join(sys.orig_argv))
    runs = []
    for repeat in range(1, args.repeats + 1):
        print(f"Repeat {repeat}/{args.repeats} starting", flush=True)
        runs.append(run_repeat(samples, Path(args.catalog)))
        print(f"Repeat {repeat}/{args.repeats} completed", flush=True)
    repeatability = compare_repeats(runs)
    report = {
        "reproducibility": manifest, "repeat_count": args.repeats, "runs": runs,
        "repeatability": repeatability,
        "valid_for_acceptance": all(run["valid_for_acceptance"] for run in runs)
        and repeatability["checked"] and repeatability["outcomes_equal"] and repeatability["behavior_equal"],
        "limits": ["No hard timeout enforced.", "RSS is a process lifetime high-water mark, cumulative across repeats.",
                   "Stage timings include diagnostic serialization; turn times wrap Agent.respond.",
                   "Target loss boundaries and question observations do not prove intent/policy causes or causal improvements."],
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output}; valid_for_acceptance={report['valid_for_acceptance']}")


if __name__ == "__main__":
    main()
