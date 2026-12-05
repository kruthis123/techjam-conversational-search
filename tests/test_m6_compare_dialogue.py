from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from experiments.m6_compare_dialogue import ToyFixture, main, trace_fixture


class M6DialogueTraceTest(unittest.TestCase):
    def test_useful_fixture_has_identical_start_and_inspectable_branch_results(self):
        fixture = ToyFixture("useful_question")
        baseline = trace_fixture(fixture, "recommend_only")
        question = trace_fixture(fixture, "branch_impact")
        self.assertEqual(baseline["candidate_pool"], question["candidate_pool"])
        self.assertEqual(baseline["before"], question["before"])
        self.assertEqual(baseline["target_annotation"]["rank_after"], 2)
        self.assertEqual(question["target_annotation"], {"parent_asin": "TOY-B", "rank_before": 2, "rank_after": 1})
        self.assertEqual(question["simulator_reply"], "For that, what matters is: blue.")
        self.assertEqual(question["after"]["state"]["turns"][-1]["ask_attribute"], "color")
        self.assertEqual(question["after"]["state"]["active_claims"][-1], {"attribute": "color", "value": "blue", "stance": "preferred"})
        record = question["question_records"][0]
        self.assertEqual(record["coverage"], 1.0)
        self.assertEqual(record["mean_impact"], (2 / 3, 0, 0))
        self.assertEqual([branch["value"] for branch in record["branches"]], ["blue", "red", None])
        self.assertEqual(record["branches"][0]["impact"], (2, 0, 0))
        self.assertEqual(record["branches"][0]["ranking"][0]["parent_asin"], "TOY-B")
        self.assertEqual(len(record["branches"][0]["assessments"]), 2)
        self.assertEqual(record["branches"][-1]["claims"][-1]["stance"], "indifferent")
        self.assertIsNone(question["next_decision"]["ask_attribute"])
        self.assertTrue(question["response_valid"] and question["next_response_valid"])
        json.dumps(question)  # All nested state, assessments and branches serialize.

    def test_no_effect_fixture_abstains_and_preserves_rank(self):
        trace = trace_fixture(ToyFixture("no_effect", distinct_scores=True), "branch_impact")
        self.assertIsNone(trace["decision"]["ask_attribute"])
        self.assertEqual(trace["question_records"][0]["mean_impact"], (0, 0, 0))
        self.assertEqual(trace["target_annotation"]["rank_after"], 2)

    def test_official_indifference_and_prior_linked_question_are_not_repeated(self):
        trace = trace_fixture(ToyFixture("no_preference", scenario="boundary"), "branch_impact")
        self.assertEqual(trace["reply_source"], "official_customer_reply")
        self.assertEqual(trace["simulator_reply"], "I don't have a preference for color; please use your judgment.")
        self.assertEqual(trace["after"]["state"]["active_claims"][-1]["stance"], "indifferent")
        self.assertIsNone(trace["next_decision"]["ask_attribute"])
        prior = trace_fixture(ToyFixture("already_asked", prior_attribute="color", turn=3), "branch_impact")
        self.assertEqual(prior["prior_simulator_reply"], "For that, what matters is: blue.")
        self.assertEqual(prior["before"]["state"]["turns"][-1]["ask_attribute"], "color")
        self.assertEqual(prior["before"]["already_asked"], ["color"])
        self.assertIsNone(prior["decision"]["ask_attribute"])
        self.assertEqual(prior["after"]["already_asked"], ["color"])
        self.assertIsNone(prior["next_decision"]["ask_attribute"])

    def test_injected_unresolved_probe_is_separate_from_actual_simulator_reply(self):
        trace = trace_fixture(ToyFixture("unresolved_reply", inject_empty_reply=True), "branch_impact")
        self.assertEqual(trace["simulator_reply"], "For that, what matters is: blue.")
        self.assertEqual(trace["consumed_reply"], "")
        self.assertEqual(trace["reply_source"], "injected_empty_linked_reply_parser_failure_probe")
        self.assertEqual(trace["before"]["state"]["active_claims"], trace["after"]["state"]["active_claims"])
        unresolved = trace["after"]["state"]["unresolved_turns"][-1]
        self.assertEqual(unresolved["ask_attribute"], "color")
        self.assertTrue(unresolved["unresolved"])
        self.assertIsNone(trace["next_decision"]["ask_attribute"])

    def test_provisional_empty_and_final_subcases(self):
        provisional = trace_fixture(ToyFixture("provisional_only", initial_message="I'm looking for bags. A key requirement is: waterproof."), "branch_impact")
        self.assertTrue(all(result["status"] == "provisional" for result in provisional["before"]["assessments"]))
        self.assertEqual(len(provisional["response"]["recommendations"]), 2)
        empty = trace_fixture(ToyFixture("empty_pool", empty_pool=True), "branch_impact")
        self.assertEqual(empty["response"]["recommendations"], [])
        self.assertIn("investigate", empty["decision"]["diagnostic"])
        with patch("experiments.m6_compare_dialogue.customer_reply") as reply:
            final = trace_fixture(ToyFixture("final_turn", turn=10), "branch_impact")
        reply.assert_not_called()
        self.assertIsNone(final["response"]["ask_attribute"])
        self.assertEqual(final["before"], final["after"])

    def test_invalid_response_probe_catches_error(self):
        trace = trace_fixture(ToyFixture("invalid_response", invalid_response_probe=True), "branch_impact")
        probe = trace["invalid_response_probe"]
        self.assertFalse(probe["valid"])
        self.assertIn("investigate", probe["caught_error"])
        self.assertTrue(trace["response_valid"])

    def test_cli_help_documents_scope_and_required_output_without_execution(self):
        output = StringIO()
        with patch("experiments.m6_compare_dialogue.trace_fixture") as trace:
            with redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
                main(["--help"])
        self.assertEqual(stopped.exception.code, 0)
        trace.assert_not_called()
        self.assertIn("--output OUTPUT", output.getvalue())
        self.assertIn("no dataset, holdout or Agent", output.getvalue())


if __name__ == "__main__":
    unittest.main()
