from __future__ import annotations

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments.m4_compare_fusion_eligibility import PreparedMessage, ScoringLabel
from experiments.m5_compare_ranking import (
    POLICIES,
    build_report,
    build_reproducibility_manifest,
    process_prepared_message,
    summarize_policy,
    summarize_session,
)
from experiments.prepare_m4_split import sha256_file
from starter.eligibility import EligibilityResult, EligibilityStatus
from starter.fusion import FusedCandidate
from starter.ranking import RankingRecord
from starter.retrieval import RetrievalHit


ROOT = Path(__file__).resolve().parents[1]


class FakeRetriever:
    def __init__(self, hits: tuple[RetrievalHit, ...]) -> None:
        self.hits = hits
        self.calls = []

    def search(self, query: str, depth: int) -> tuple[RetrievalHit, ...]:
        self.calls.append((query, depth))
        return self.hits


class M5CompareRankingTest(unittest.TestCase):
    def test_processing_has_no_target_and_shares_retained_ranking_inputs(self) -> None:
        products = {
            "A": {"title": "hiking shoes", "rating_number": 10},
            "B": {"title": "hiking boots", "rating_number": 20},
        }
        retrievers = {
            name: FakeRetriever(
                (
                    RetrievalHit("A", 1, 2.0),
                    RetrievalHit("B", 2, 1.0),
                )
            )
            for name in ("lexical", "facet", "svd_256")
        }

        processed = process_prepared_message(
            PreparedMessage(
                "s1",
                "I'm looking for hiking shoes, but I'm still exploring.",
            ),
            products,
            retrievers,
        )

        self.assertNotIn("target_parent_asin", processed)
        self.assertEqual(
            tuple(result.candidate.parent_asin for result in processed["retained"]),
            ("A", "B"),
        )
        for retriever in retrievers.values():
            self.assertEqual(retriever.calls, [("hiking shoes", 100)])
        records = tuple(processed["records_by_policy"].values())
        shared_inputs = {
            tuple(
                (
                    record.parent_asin,
                    record.direct_relevance,
                    record.retrieval_evidence,
                    record.soft_preference,
                    record.popularity,
                )
                for record in policy_records
            )
            for policy_records in records
        }
        self.assertEqual(len(shared_inputs), 1)
        first_policy = records[0]
        self.assertEqual(first_policy[0].direct_relevance, 1.0)
        self.assertEqual(first_policy[1].direct_relevance, 0.5)
        self.assertAlmostEqual(first_policy[1].retrieval_evidence, 61 / 62)

    def test_session_records_policy_movement_top_ten_and_target_features(self) -> None:
        retained = tuple(self._result(f"P{index}", 1 / index) for index in range(1, 11))
        retained += (self._result("TARGET", 0.01),)
        ordinary = tuple(
            RankingRecord(f"P{index}", 0.8, 0.0, 1 / index, 0.0, 0)
            for index in range(1, 11)
        )
        records_by_policy = {
            "no_uncertainty": ordinary
            + (RankingRecord("TARGET", 0.9, 0.0, 0.01, 0.0, 0),),
            "light_uncertainty": ordinary
            + (RankingRecord("TARGET", 0.9, 0.1, 0.01, 0.0, 0),),
            "moderate_uncertainty": ordinary
            + (RankingRecord("TARGET", 0.9, 0.2, 0.01, 0.0, 0),),
        }

        session = summarize_session(
            ScoringLabel("s1", "TARGET"),
            "buying",
            {
                "sample_id": "s1",
                "message": "message",
                "query": "query",
                "results": retained,
                "retained": retained,
                "records_by_policy": records_by_policy,
            },
        )

        self.assertEqual(session["policies"]["fusion_order"]["target_rank"], 11)
        no_uncertainty = session["policies"]["no_uncertainty"]
        self.assertEqual(no_uncertainty["target_rank"], 1)
        self.assertEqual(no_uncertainty["target_movement"], 10)
        self.assertTrue(no_uncertainty["target_entered_top_ten"])
        self.assertEqual(no_uncertainty["top_ten"][0], "TARGET")
        self.assertEqual(no_uncertainty["target_features"]["direct_relevance"], 0.9)
        self.assertEqual(
            session["policies"]["moderate_uncertainty"]["target_rank"],
            11,
        )
        report = build_report([session])
        self.assertEqual(
            report["policies"]["no_uncertainty"]["overall"][
                "targets_entered_top_ten"
            ],
            1,
        )
        self.assertEqual(
            report["policies"]["moderate_uncertainty"]["overall"][
                "targets_entered_top_ten"
            ],
            0,
        )

    def test_report_aggregates_overall_and_scenario_metrics(self) -> None:
        buying = self._session_with_ranks("buying", 1)
        browsing = self._session_with_ranks("browsing", None)

        report = build_report([buying, browsing])

        for policy_name in ("fusion_order", *POLICIES):
            summary = report["policies"][policy_name]
            self.assertEqual(summary["overall"]["mrr"], 0.5)
            self.assertEqual(summary["overall"]["hit_rate_at_10"], 0.5)
            self.assertEqual(summary["by_scenario"]["buying"]["mrr"], 1.0)
            self.assertEqual(
                summary["by_scenario"]["browsing"]["hit_rate_at_10"],
                0.0,
            )

    def test_sensitivity_records_rounded_top_ten_and_target_rank_change(self) -> None:
        leaders = tuple(
            RankingRecord(f"P{index}", 0.9, 0.0, 1.0, 0.0, 0)
            for index in range(1, 10)
        )
        records = leaders + (
            RankingRecord("TARGET", 0.501, 0.0, 0.1, 0.0, 0),
            RankingRecord("OUT", 0.500, 0.0, 0.9, 0.0, 0),
        )
        fusion_ids = tuple(record.parent_asin for record in records)

        summary = summarize_policy("TARGET", fusion_ids, records)

        self.assertEqual(summary["target_rank"], 10)
        self.assertEqual(summary["sensitivity"]["rounded_target_rank"], 11)
        self.assertTrue(summary["sensitivity"]["top_ten_changed"])
        self.assertTrue(summary["sensitivity"]["target_rank_changed"])
        session = self._session_with_ranks("buying", 10)
        session["policies"]["no_uncertainty"] = summary
        report = build_report([session])
        sensitivity = report["policies"]["no_uncertainty"]["sensitivity"]
        self.assertEqual(sensitivity["changed_top_ten_count"], 1)
        self.assertEqual(sensitivity["target_rank_change_count"], 1)

    def test_reproducibility_manifest_records_fixed_configuration(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            tuning = root / "m4_tuning.jsonl"
            catalog = root / "catalog.jsonl"
            tuning.write_text('{"sample_id":"s1"}\n', encoding="utf-8")
            catalog.write_text('{"parent_asin":"A"}\n', encoding="utf-8")
            split_manifest = {
                "split_id": "split-v1",
                "method": "fixed method",
                "seed_statement": "No random seed.",
                "source": {"path": "source.jsonl", "sha256": "source-hash"},
                "partitions": {
                    "tuning": {"sample_ids": ["s1"], "sha256": sha256_file(tuning)},
                    "holdout": {"sample_ids": ["s2"], "sha256": "holdout-hash"},
                },
            }

            with patch(
                "experiments.m5_compare_ranking.CANONICAL_TUNING_PATH",
                tuning,
            ), patch("platform.python_version", return_value="3.12.test"), patch(
                "sklearn.__version__", "1.test"
            ):
                manifest = build_reproducibility_manifest(
                    split_manifest,
                    catalog,
                    "exact command",
                )

        configuration = manifest["configuration"]
        self.assertEqual(configuration["route_depth"], 100)
        self.assertEqual(configuration["candidate_cutoff"], 300)
        self.assertEqual(configuration["rrf_rank_constant"], 60)
        self.assertEqual(set(configuration["policies"]), set(POLICIES))
        self.assertIn("feature_definitions", configuration)
        self.assertEqual(manifest["command"], "exact command")
        self.assertEqual(manifest["environment"]["python"], "3.12.test")

    def test_cli_help_documents_fixed_tuning_only_boundary(self) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "experiments.m5_compare_ranking", "--help"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        help_text = " ".join(result.stdout.split())
        self.assertIn("tuning-only", help_text)
        self.assertIn("data/m4_tuning.jsonl", help_text)
        self.assertIn("data/m4_split_manifest.json", help_text)
        self.assertIn("cutoff 300", help_text)
        self.assertIn("never evaluates holdout", help_text)
        self.assertIn("--catalog", result.stdout)
        self.assertIn("--output", result.stdout)
        self.assertNotIn("--tuning", result.stdout)
        self.assertNotIn("--manifest", result.stdout)

    @staticmethod
    def _result(parent_asin: str, score: float) -> EligibilityResult:
        return EligibilityResult(
            FusedCandidate(parent_asin, score, ()),
            EligibilityStatus.CONFIRMED,
            (),
        )

    @staticmethod
    def _session_with_ranks(scenario: str, rank: int | None) -> dict:
        policies = {}
        for policy_name in ("fusion_order", *POLICIES):
            policies[policy_name] = {
                "target_rank": rank,
                "target_entered_top_ten": False,
                "target_left_top_ten": False,
                "sensitivity": None,
            }
        return {"scenario_type": scenario, "policies": policies}


if __name__ == "__main__":
    unittest.main()
