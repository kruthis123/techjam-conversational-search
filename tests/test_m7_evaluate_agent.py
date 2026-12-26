from __future__ import annotations

from contextlib import chdir
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from evaluator.local_evaluator import evaluate, metric_summary
from experiments import m7_evaluate_agent as runner
from experiments.prepare_m4_split import SPLIT_ID, sha256_file
from starter.retrieval import RetrievalHit


ROOT = Path(__file__).resolve().parents[1]


class M7EvaluateAgentTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.catalog = self.root / "catalog.jsonl"
        self.catalog.write_text(''.join(json.dumps(row) + '\n' for row in (
            {"parent_asin": "A", "title": "shoes", "categories": ["shoes"],
             "features": ["red"], "price": 20, "rating_number": 0},
            {"parent_asin": "B", "title": "shoes", "categories": ["shoes"],
             "features": ["blue"], "price": 40, "rating_number": 0},
        )))
        # Real integrated Agent; only expensive retrieval boundaries are faked.
        self.factories = []
        for name, hits in (
            ("LexicalRetriever", (RetrievalHit("A", 1, 1),)),
            ("FacetRetriever", ()), ("DenseRetriever", ()),
        ):
            patcher = patch(f"starter.agent.{name}")
            factory = patcher.start()
            self.addCleanup(patcher.stop)
            factory.return_value.search.return_value = hits
            self.factories.append(factory)
        self.samples = [self.sample("buying", "A"), self.sample("browsing", "B"),
                        self.sample("intent_override", "A"), self.sample("boundary", "B")]

    @staticmethod
    def sample(scenario, target):
        return {
            "sample_id": f"toy-{scenario}", "scenario_type": scenario,
            "user_profile": {}, "ground_truth": {"parent_asin": target},
            "intent_card": {"hard_constraints": ["red"], "soft_preferences": ["blue"]},
            "behavior": {"override": {"turn": 3, "old_value": "blue", "new_value": "red",
                         "message": "Actually, ignore my earlier preference. What I need is: red."}},
        }

    def test_official_semantics_metrics_and_operational_evidence(self):
        with patch.object(runner, "evaluate", wraps=evaluate) as official:
            run = runner.run_repeat(self.samples, self.catalog)
        self.assertEqual(official.call_count, 4)
        self.assertTrue(all(len(call.args[1]) == 1 for call in official.call_args_list))
        self.assertEqual(len({id(call.args[0]) for call in official.call_args_list}), 1)
        for factory in self.factories:
            factory.assert_called_once()
        outcomes = [session["official"] for session in run["sessions"]]
        self.assertEqual({key: run["overall"][key] for key in metric_summary(outcomes)}, metric_summary(outcomes))
        self.assertEqual(run["overall"]["hit_count"], 2)
        self.assertEqual(run["overall"]["miss_count"], 2)
        self.assertEqual(run["overall"]["mttc"], 6.5)  # 1, 11, 3, 11.
        self.assertEqual(run["overall"]["recommended_technical_score"], 0.49)
        self.assertEqual(run["scenario_metrics"]["buying"]["hit_count"], 1)
        self.assertEqual(run["scenario_metrics"]["boundary"]["miss_count"], 1)
        self.assertEqual(run["reported_token_usage"]["total_tokens"], 0)
        override = run["sessions"][2]
        self.assertEqual(override["official"]["first_hit_turn"], 3)
        self.assertTrue(override["turns"][0]["pre_override_target_emitted"])
        self.assertFalse(override["turns"][0]["official_conversion"])
        self.assertTrue(override["turns"][2]["official_conversion"])
        diagnostic = override["turns"][0]["diagnostic"]
        self.assertNotIn("target", diagnostic)
        self.assertEqual(override["turns"][0]["target"]["ranks"]["routes"]["lexical"], 1)
        self.assertGreaterEqual(run["initialization_seconds"], 0)
        self.assertGreaterEqual(run["run_seconds"], run["initialization_seconds"])
        self.assertGreater(run["peak_rss"]["value"], 0)
        self.assertIn(run["peak_rss"]["unit"], ("bytes", "KiB", "platform native"))
        self.assertGreaterEqual(run["sessions"][0]["calls"][0]["latency_seconds"], 0)
        self.assertTrue(diagnostic["timings"])
        self.assertTrue(run["signals"]["unresolved_turns"])
        self.assertTrue(run["signals"]["stagnant_turns"])
        self.assertTrue(run["valid_for_acceptance"])

    def test_masked_exception_invalidates_even_later_official_hit(self):
        self.factories[0].return_value.search.side_effect = [ValueError("bad response"), (RetrievalHit("A", 1, 1),)]
        run = runner.run_repeat([self.samples[0]], self.catalog)
        session = run["sessions"][0]
        self.assertTrue(session["official"]["hit"])
        self.assertEqual(session["official"]["first_hit_turn"], 2)
        self.assertFalse(run["valid_for_acceptance"])
        self.assertEqual(session["guardrails"]["call_errors"][0]["error"]["type"], "ValueError")
        self.assertEqual(session["turns"][0]["diagnostic"]["error"]["stage"], "lexical")
        self.assertEqual(session["turns"][0]["diagnostic"]["query"], "shoes red")
        self.assertNotIn("union", session["turns"][0]["target"]["ranks"])

    def test_validation_exception_and_initialization_failure_are_explicit(self):
        with patch("starter.response.validate_response", side_effect=ValueError("contract failure")):
            run = runner.run_repeat([self.samples[0]], self.catalog)
        self.assertFalse(run["valid_for_acceptance"])
        self.assertEqual(len(run["sessions"][0]["guardrails"]["call_errors"]), 10)
        self.assertEqual(run["sessions"][0]["turns"][0]["diagnostic"]["error"]["stage"], "response")
        with patch.object(runner, "Agent", side_effect=RuntimeError("cannot initialize")):
            failed = runner.run_repeat(self.samples, self.catalog)
        self.assertEqual(failed["initialization_error"], {"type": "RuntimeError", "message": "cannot initialize"})
        self.assertFalse(failed["valid_for_acceptance"])
        self.assertEqual(failed["overall"]["sample_count"], 0)
        self.assertIsNone(failed["overall"]["mttc"])
        self.assertNotIn("recommended_technical_score", failed["overall"])

    def test_posthoc_losses_contradiction_guardrail_and_preserved_evidence(self):
        run = runner.run_repeat([self.samples[0]], self.catalog)
        original = run["sessions"][0]["turns"][0]["diagnostic"]
        diagnostic = deepcopy(original)
        diagnostic["eligibility"][0]["assessments"][0]["state"] = "confirmed_contradiction"
        session = runner.annotate_session(self.samples[0], run["sessions"][0]["official"], [diagnostic], run["sessions"][0]["calls"], {})
        self.assertFalse(session["valid_for_acceptance"])
        self.assertEqual(session["guardrails"]["retained_contradictions"], [{"turn": 1, "parent_asin": "A"}])
        self.assertEqual(session["turns"][0]["diagnostic"], diagnostic)
        for key, expected in (("cutoff_ids", "union_to_cutoff"), ("eligibility", "cutoff_to_eligibility"),
                              ("ranking", "eligibility_to_ranking"), ("top_ten", "ranking_to_emission")):
            changed = deepcopy(original)
            changed[key] = []
            observed = runner.target_observation(changed, "A")
            self.assertIn(expected, observed["observed_loss_boundaries"])
        self.assertIn("absent_from_route_union", runner.target_observation(original, "B")["observed_loss_boundaries"])
        missing = runner.annotate_session(self.samples[0], run["sessions"][0]["official"], [], run["sessions"][0]["calls"], {})
        self.assertFalse(missing["valid_for_acceptance"])

    def test_question_observations_mark_override_and_indifference_without_causality(self):
        # Equal RRF scores permit the actual M6 color question to change ranks.
        self.factories[0].return_value.search.return_value = (RetrievalHit("A", 1, 2), RetrievalHit("B", 2, 1))
        self.factories[1].return_value.search.return_value = (RetrievalHit("B", 1, 2), RetrievalHit("A", 2, 1))
        boundary = self.sample("boundary", "B")
        # Ask over A/C while B remains absent, forcing a real Boundary reply.
        with self.catalog.open("a") as handle:
            handle.write(json.dumps({"parent_asin": "C", "title": "shoes", "categories": ["shoes"],
                                     "features": ["blue"], "rating_number": 0}) + "\n")
        for factory, ids in zip(self.factories[:2], (("A", "C"), ("C", "A"))):
            factory.return_value.search.return_value = tuple(RetrievalHit(asin, index, 1) for index, asin in enumerate(ids, 1))
        boundary_run = runner.run_repeat([boundary], self.catalog)
        observation = boundary_run["sessions"][0]["question_observations"][0]
        self.assertIn("I don't have a preference for color", observation["reply"])
        self.assertTrue(observation["claims_changed"])
        self.assertFalse(observation["override_delivered"])
        for factory, ids in zip(self.factories[:2], (("A", "B"), ("B", "A"))):
            factory.return_value.search.return_value = tuple(RetrievalHit(asin, index, 1) for index, asin in enumerate(ids, 1))
        # Override forces continuation even when B is emitted before turn three.
        override = self.sample("intent_override", "B")
        override["behavior"]["override"]["old_value"] = "some preference"
        run = runner.run_repeat([override], self.catalog)
        questions = run["sessions"][0]["question_observations"]
        self.assertTrue(questions)
        self.assertEqual(questions[0]["attribute"], "color")
        self.assertFalse(questions[0]["override_delivered"])
        self.assertTrue(questions[0]["claims_changed"])
        # A synthetic next-turn observation can coincide with the official override.
        turns = [deepcopy(item["diagnostic"]) for item in run["sessions"][0]["turns"]]
        turns[1]["output"]["ask_attribute"] = "material"
        session = runner.annotate_session(override, run["sessions"][0]["official"], turns, run["sessions"][0]["calls"], {})
        self.assertTrue(session["question_observations"][-1]["override_delivered"])
        self.assertNotIn("causal_improvement", session)

    def test_repeatability_ignores_uuid_and_measurements_but_detects_behavior(self):
        first = runner.run_repeat(self.samples, self.catalog)
        second = runner.run_repeat(self.samples, self.catalog)
        self.assertNotEqual(first["sessions"][0]["session_id"], second["sessions"][0]["session_id"])
        self.assertTrue(runner.compare_repeats([first, second])["behavior_equal"])
        second["run_seconds"] += 999
        second["peak_rss"]["value"] += 999
        second["sessions"][0]["calls"][0]["latency_seconds"] += 999
        second["sessions"][0]["turns"][0]["diagnostic"]["timings"]["query"] += 999
        comparison = runner.compare_repeats([first, second])
        self.assertTrue(comparison["outcomes_equal"])
        self.assertTrue(comparison["behavior_equal"])
        second["sessions"][0]["turns"][0]["diagnostic"]["query"] = "changed"
        self.assertFalse(runner.compare_repeats([first, second])["behavior_equal"])
        self.assertIsNone(runner.compare_repeats([first])["outcomes_equal"])

    def prepared_fixture(self):
        (self.root / "data").mkdir()
        tuning = self.root / "data/m4_tuning.jsonl"
        tuning.write_text(''.join(json.dumps(sample) + '\n' for sample in self.samples))
        manifest = {
            "split_id": SPLIT_ID, "method": "synthetic fixture", "seed_statement": "deterministic",
            "source": {"path": "data/public_set.jsonl", "sha256": "source"},
            "partitions": {
                "tuning": {"path": "data/m4_tuning.jsonl", "sha256": sha256_file(tuning),
                           "sample_count": len(self.samples), "sample_ids": [item["sample_id"] for item in self.samples]},
                "holdout": {"path": "secure/m4_holdout.jsonl", "sha256": "holdout", "sample_ids": ["protected"]},
            },
        }
        (self.root / "data/m4_split_manifest.json").write_text(json.dumps(manifest))
        return manifest

    def test_canonical_validation_precedes_initialization_without_holdout_reads(self):
        manifest = self.prepared_fixture()
        # Neither source nor holdout exists; validation must use their manifest metadata only.
        with chdir(self.root), patch.object(runner, "Agent") as agent:
            samples, loaded = runner.load_prepared_tuning()
            self.assertEqual(samples, self.samples)
            self.assertEqual(loaded, manifest)
            for mutation in ("hash", "ids", "path"):
                altered = deepcopy(manifest)
                if mutation == "hash":
                    altered["partitions"]["tuning"]["sha256"] = "wrong"
                elif mutation == "ids":
                    altered["partitions"]["tuning"]["sample_ids"] = ["wrong"]
                else:
                    altered["partitions"]["holdout"]["path"] = "data/other.jsonl"
                Path("data/m4_split_manifest.json").write_text(json.dumps(altered))
                with patch.object(sys, "argv", ["m7", "--catalog", str(self.catalog), "--output", "out.json"]):
                    with self.assertRaises(ValueError):
                        runner.main()
                agent.assert_not_called()

    def test_manifest_and_main_default_two_repeats_with_synthetic_inputs(self):
        split = self.prepared_fixture()
        # Hash real source files, but substitute only the synthetic prepared input paths.
        with (
            patch.object(runner, "CANONICAL_TUNING_PATH", self.root / "data/m4_tuning.jsonl"),
            patch.object(runner, "CANONICAL_MANIFEST_PATH", self.root / "data/m4_split_manifest.json"),
        ):
            metadata = runner.reproducibility_manifest(split, self.catalog, "exact synthetic command")
        self.assertEqual(metadata["inputs"]["catalog"]["sha256"], sha256_file(self.catalog))
        self.assertEqual(metadata["command"], "exact synthetic command")
        self.assertEqual(metadata["source_hashes"]["starter/agent.py"], sha256_file(ROOT / "starter/agent.py"))
        self.assertEqual(metadata["configuration"]["candidate_cutoff"], 300)
        self.assertEqual(metadata["randomness"]["svd_random_state"], 0)
        self.assertIn("numpy", metadata["environment"]["dependencies"])
        output = self.root / "report.json"
        with (
            patch.object(runner, "load_prepared_tuning", return_value=(self.samples, split)),
            patch.object(runner, "reproducibility_manifest", return_value=metadata),
            patch.object(sys, "argv", ["m7", "--catalog", str(self.catalog), "--output", str(output)]),
            patch("builtins.print") as progress,
        ):
            runner.main()
        messages = [call.args[0] for call in progress.call_args_list if call.kwargs.get("flush")]
        self.assertIn("Repeat 1/2 starting", messages)
        self.assertIn("Repeat 2/2 completed", messages)
        self.assertEqual(messages.count("Initializing agent and catalog..."), 2)
        self.assertEqual(sum(message.startswith("Initialization finished") for message in messages), 2)
        self.assertEqual(sum(message.startswith("Session ") and "starting:" in message for message in messages), 8)
        self.assertEqual(sum(message.startswith("Session ") and "completed:" in message for message in messages), 8)
        report = json.loads(output.read_text())
        self.assertEqual(report["repeat_count"], 2)
        self.assertTrue(report["valid_for_acceptance"])
        self.assertTrue(report["repeatability"]["checked"])
        self.assertEqual(report["reproducibility"], json.loads(json.dumps(metadata)))
        self.assertTrue(any("No hard timeout" in limit for limit in report["limits"]))

    def test_cli_help_has_no_dataset_override(self):
        result = subprocess.run([sys.executable, "-m", "experiments.m7_evaluate_agent", "--help"],
                                cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertIn("--repeats", result.stdout)
        self.assertIn("default: 2", result.stdout)
        self.assertIn("no holdout or dataset override", result.stdout)
        self.assertNotIn("--dataset", result.stdout)


if __name__ == "__main__":
    unittest.main()
