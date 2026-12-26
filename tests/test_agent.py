from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from starter.agent import Agent
from starter.dialogue import LIGHT_UNCERTAINTY
from starter.fusion import apply_candidate_budget
from starter.ranking import build_ranking_records
from starter.retrieval import RetrievalHit


BROWSING = "I'm looking for shoes, but I'm still exploring."


class AgentTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "catalog.jsonl"
        self.products = [
            {"parent_asin": "A", "title": "shoes", "categories": ["shoes"],
             "features": ["red"], "price": 20, "rating_number": 0},
            {"parent_asin": "B", "title": "shoes", "categories": ["shoes"],
             "features": ["blue"], "price": 40, "rating_number": 0},
        ]
        self.path.write_text("".join(json.dumps(row) + "\n" for row in self.products))
        self.factories = {}
        for name in ("LexicalRetriever", "FacetRetriever", "DenseRetriever"):
            patcher = patch(f"starter.agent.{name}")
            self.factories[name] = patcher.start()
            self.addCleanup(patcher.stop)
        self.factories["LexicalRetriever"].return_value.search.return_value = (
            RetrievalHit("A", 1, 2.0), RetrievalHit("B", 2, 1.0),
        )
        self.factories["FacetRetriever"].return_value.search.return_value = (
            RetrievalHit("B", 1, 2.0), RetrievalHit("A", 2, 1.0),
        )
        self.factories["DenseRetriever"].return_value.search.return_value = ()
        self.agent = Agent(self.path)
        self.agent.reset("s", {})

    def respond(self, message=BROWSING, turn=1, session="s"):
        return self.agent.respond(session, message, turn, 10)

    def test_fixed_pipeline_evidence_and_configuration(self):
        with (
            patch("starter.agent.apply_candidate_budget", wraps=apply_candidate_budget) as budget,
            patch("starter.agent.build_ranking_records", wraps=build_ranking_records) as rank,
        ):
            response = self.respond()
        diagnostic = self.agent.diagnostics["s"][0]
        self.assertEqual(list(diagnostic["timings"]), [
            "intent", "query", "lexical", "facet", "svd_256", "fusion", "cutoff",
            "eligibility", "ranking", "question", "response", "pending_question",
        ])
        self.assertTrue(all(value >= 0 for value in diagnostic["timings"].values()))
        for factory in self.factories.values():
            factory.assert_called_once()
            factory.return_value.search.assert_called_once_with("shoes", 100)
        self.factories["DenseRetriever"].assert_called_once_with(self.agent.catalog, dimensions=256)
        self.assertEqual(budget.call_args.args[1], 300)
        self.assertEqual(rank.call_args.args[3], LIGHT_UNCERTAINTY)
        self.assertEqual(response, {
            "message": "Here are some possible options.", "ask_attribute": "color",
            "recommendations": [{"parent_asin": "A"}, {"parent_asin": "B"}],
        })
        self.assertEqual(diagnostic["query"], "shoes")
        self.assertEqual(diagnostic["active_claims"], [
            {"attribute": "category", "value": "shoes", "stance": "required"},
        ])
        self.assertFalse(diagnostic["unresolved"])
        self.assertEqual(diagnostic["route_hits"]["lexical"][0],
                         {"parent_asin": "A", "rank": 1, "score": 2.0})
        self.assertEqual(diagnostic["fused_ids"], ["A", "B"])
        self.assertEqual(diagnostic["cutoff_ids"], ["A", "B"])
        self.assertEqual(diagnostic["excluded_ids"], [])
        self.assertEqual(diagnostic["eligibility"][0]["assessments"][0]["state"], "confirmed_match")
        self.assertEqual([record["parent_asin"] for record in diagnostic["ranking"]], diagnostic["top_ten"])
        self.assertEqual(diagnostic["question"]["ask_attribute"], "color")
        self.assertTrue(diagnostic["question"]["question_values"])
        self.assertEqual(diagnostic["output"], response)
        self.assertIsNone(diagnostic["error"])
        self.assertEqual(self.agent.sessions.get("s").pending_ask_attribute, "color")
        json.dumps(diagnostic)

    def test_linked_answer_indifference_and_override_rebuild_search(self):
        for reply, expected_value in (
            ("For that, what matters is: blue.", "blue"),
            ("I don't have a preference for color; please use your judgment.", None),
        ):
            with self.subTest(reply=reply):
                self.agent.reset("s", {})
                self.respond()
                response = self.respond(reply, 2)
                state = self.agent.sessions.get("s")
                self.assertEqual([(claim.attribute, claim.value) for claim in state.active_claims],
                                 [("category", "shoes"), ("color", expected_value)])
                self.assertIsNone(response["ask_attribute"])
                if expected_value:
                    self.assertEqual(response["recommendations"][0]["parent_asin"], "B")
                query = "shoes blue" if expected_value else "shoes"
                for route in self.agent.routes.values():
                    route.search.assert_called_with(query, 100)
                self.respond("Actually, ignore my earlier preference. What I need is: red.", 3)
                self.assertEqual(self.agent.diagnostics["s"][-1]["query"], "shoes red")
                self.assertEqual(self.agent.sessions.get("s").active_claims[0].value, "shoes")

    def test_new_route_results_replace_prior_candidates(self):
        self.respond()
        for route in self.agent.routes.values():
            route.search.return_value = (RetrievalHit("B", 1, 1.0),)
        response = self.respond("For that, what matters is: blue.", 2)
        self.assertEqual(response["recommendations"], [{"parent_asin": "B"}])
        self.assertEqual(self.agent.diagnostics["s"][-1]["fused_ids"], ["B"])

    def test_session_reset_isolation_and_profile_ignored(self):
        first = self.respond()
        saved = deepcopy(self.agent.diagnostics["s"])
        state = self.agent.sessions.get("s")
        self.agent.reset("other", {"preference_tags": ["blue"], "summary": "anything"})
        self.assertEqual(self.respond(session="other"), first)
        self.assertEqual(self.agent.sessions.get("s"), state)
        self.assertEqual(self.agent.diagnostics["s"], saved)
        other = deepcopy(self.agent.diagnostics["other"])
        self.agent.reset("s", {"summary": "red"})
        self.assertEqual(self.agent.diagnostics["s"], [])
        self.assertEqual(asdict(self.agent.sessions.get("s"))["active_claims"], ())
        self.assertEqual(self.agent.diagnostics["other"], other)
        self.assertEqual(self.respond(), first)
        for factory in self.factories.values():
            factory.assert_called_once()  # Reset/turns reuse the indexes.

    def test_unresolved_and_stagnation_are_diagnostic_only(self):
        for turn, message in enumerate((BROWSING, "", "", ""), 1):
            self.respond(message, turn)
        history = self.agent.diagnostics["s"]
        self.assertEqual([item["stagnation"] for item in history], [False, False, True, True])
        self.assertTrue(history[1]["unresolved"])
        self.assertEqual(history[0]["active_claims"], history[1]["active_claims"])
        for route in self.agent.routes.values():
            self.assertEqual(route.search.call_count, 4)
            self.assertTrue(all(call.args == ("shoes", 100) for call in route.search.call_args_list))

    def test_empty_provisional_excluded_and_final_turn(self):
        response = self.respond("I'm looking for shoes. A key requirement is: waterproof.")
        diagnostic = self.agent.diagnostics["s"][-1]
        self.assertTrue(all(item["status"] == "provisional" for item in diagnostic["eligibility"]))
        self.assertEqual(diagnostic["ranking"][0]["uncertainty_penalty"], 0.05)
        self.assertEqual(len(response["recommendations"]), 2)
        self.agent.reset("s", {})
        final = self.respond(turn=10)
        self.assertIsNone(final["ask_attribute"])
        self.assertIsNone(self.agent.sessions.get("s").pending_ask_attribute)
        self.agent.reset("s", {})
        response = self.respond("I'm looking for shoes. A key requirement is: under $30.")
        self.assertEqual(response["recommendations"], [{"parent_asin": "A"}])
        self.assertEqual(self.agent.diagnostics["s"][-1]["excluded_ids"], ["B"])
        self.agent.reset("s", {})
        response = self.respond("I'm looking for shoes. A key requirement is: under $10.")
        self.assertEqual(response, {"message": "No suitable match found.",
                                    "ask_attribute": None, "recommendations": []})
        self.assertIn("investigate", self.agent.diagnostics["s"][-1]["question"]["diagnostic"])

    def test_failure_records_completed_evidence_and_rethrows_same_error(self):
        error = RuntimeError("index failure")
        self.agent.routes["facet"].search.side_effect = error
        with self.assertRaises(RuntimeError) as caught:
            self.respond()
        self.assertIs(caught.exception, error)
        diagnostic = self.agent.diagnostics["s"][-1]
        self.assertEqual(diagnostic["error"], {"stage": "facet", "type": "RuntimeError", "message": "index failure"})
        self.assertEqual(diagnostic["query"], "shoes")
        self.assertTrue(diagnostic["route_hits"]["lexical"])
        self.assertIn("facet", diagnostic["timings"])
        self.assertNotIn("fused_ids", diagnostic)
        self.agent.routes["svd_256"].search.assert_not_called()

    def test_response_validation_failure_propagates_with_question_evidence(self):
        error = ValueError("invalid response")
        with patch("starter.response.validate_response", side_effect=error):
            with self.assertRaises(ValueError) as caught:
                self.respond()
        self.assertIs(caught.exception, error)
        diagnostic = self.agent.diagnostics["s"][-1]
        self.assertEqual(diagnostic["error"]["stage"], "response")
        self.assertTrue(diagnostic["ranking"])
        self.assertEqual(diagnostic["question"]["ask_attribute"], "color")
        self.assertNotIn("output", diagnostic)
        self.assertIsNone(self.agent.sessions.get("s").pending_ask_attribute)

    def test_official_interface_requires_reset_and_rejects_label_arguments(self):
        with self.assertRaisesRegex(RuntimeError, "reset"):
            self.respond(session="missing")
        for name in ("ground_truth", "scenario_type", "intent_card"):
            with self.subTest(name=name), self.assertRaises(TypeError):
                self.agent.respond("s", BROWSING, 1, 10, **{name: {}})

    def test_official_evaluator_synthetic_scenarios_smoke(self):
        # Only this test owns synthetic labels; runtime receives official inputs.
        from evaluator.local_evaluator import catalog_index, evaluate

        samples = [
            {"sample_id": f"toy-{scenario}", "scenario_type": scenario,
             "user_profile": {}, "ground_truth": {"parent_asin": "B"}}
            for scenario in ("buying", "browsing", "intent_override", "boundary")
        ]
        result = evaluate(self.agent, samples, *catalog_index(self.path))
        self.assertEqual(result["sample_count"], 4)
        self.assertEqual(result["hit_rate_at_10"], 1.0)
        self.assertEqual(len(self.agent.diagnostics), 5)  # Includes unused setUp session.
        turns = [item for history in self.agent.diagnostics.values() for item in history]
        self.assertTrue(turns)
        self.assertTrue(all(item["error"] is None for item in turns))
        self.assertTrue(all("output" in item for item in turns))
        self.assertTrue(all(not {"ground_truth", "scenario_type", "intent_card"} & item.keys() for item in turns))


if __name__ == "__main__":
    unittest.main()
