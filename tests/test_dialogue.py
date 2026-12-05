from __future__ import annotations

from copy import deepcopy
import unittest
from unittest.mock import patch

from starter.constraint_comparison import assess_candidate_constraints
from starter.dialogue import asked_attributes, select_question
from starter.eligibility import AssessmentState, EligibilityStatus
from starter.fusion import FusedCandidate
from starter.intent import ObservedClaim
from starter.ranking import build_ranking_records
from starter.session_state import SessionState, TurnRecord


def retained_pool(catalog, claims=(), scores=None):
    return tuple(
        assess_candidate_constraints(
            FusedCandidate(asin, scores[index] if scores else 1.0, ()),
            record,
            claims,
        )
        for index, (asin, record) in enumerate(catalog.items())
    )


class SelectQuestionTest(unittest.TestCase):
    def setUp(self):
        self.catalog = {
            "A": {"features": ["red", "red"], "details": {"Material": "cotton"}, "rating_number": 0},
            "B": {"features": ["blue"], "details": {"Material": "nylon"}, "rating_number": 0},
            "C": {"rating_number": 0},
        }
        self.retained = retained_pool(self.catalog)

    def test_distinct_raw_branches_equal_mean_indifference_and_name_tie(self):
        decision = select_question(self.retained, self.catalog, (), set(), 1)

        self.assertEqual(decision.ask_attribute, "color")
        color, material = decision.question_values
        self.assertEqual(color.attribute, "color")
        self.assertEqual(color.coverage, 2 / 3)
        self.assertEqual(tuple(branch.value for branch in color.branches), ("blue", "red", None))
        self.assertEqual(tuple(branch.impact for branch in color.branches), ((2, 0, 0), (0, 0, 0), (0, 0, 0)))
        self.assertEqual(color.mean_impact, (2 / 3, 0, 0))
        self.assertEqual(tuple(branch.value for branch in material.branches), ("Material: cotton", "Material: nylon", None))
        self.assertEqual(material.mean_impact, color.mean_impact)
        # Input iteration order does not decide a tie.
        reversed_pool = tuple(reversed(self.retained))
        self.assertEqual(select_question(reversed_pool, self.catalog, (), set(), 1), decision)

    def test_known_stances_are_excluded_but_unresolved_is_available(self):
        for stance in ("required", "preferred", "excluded", "acceptable", "indifferent"):
            with self.subTest(stance=stance):
                claims = (ObservedClaim("color", "red", stance),)
                retained = retained_pool(self.catalog, claims)
                decision = select_question(retained, self.catalog, claims, set(), 1)
                self.assertNotIn("color", [question.attribute for question in decision.question_values])
        for stance in ("unknown", "inferred", "unresolved"):
            with self.subTest(stance=stance):
                claims = (ObservedClaim("color", None, stance),)
                decision = select_question(self.retained, self.catalog, claims, set(), 1)
                self.assertEqual(decision.ask_attribute, "color")

    def test_highest_mean_wins_and_changes_below_top_ten_have_no_value(self):
        self.catalog["C"]["details"] = {"Material": "wool"}
        decision = select_question(self.retained, self.catalog, (), set(), 1)
        color, material = decision.question_values
        self.assertEqual(color.mean_impact, (2 / 3, 0, 0))
        self.assertEqual(material.mean_impact, (5 / 4, 0, 0))
        self.assertEqual(decision.ask_attribute, "material")

        catalog = {f"P{index:02}": {"rating_number": 0} for index in range(12)}
        catalog["P10"]["features"] = ["red"]
        catalog["P11"]["features"] = ["blue"]
        retained = retained_pool(catalog, scores=[2.0] * 10 + [1.0] * 2)
        decision = select_question(retained, catalog, (), set(), 1)
        self.assertIsNone(decision.ask_attribute)
        self.assertEqual(decision.question_values[0].mean_impact, (0, 0, 0))

    def test_history_pending_and_unresolved_questions_are_not_repeated(self):
        state = SessionState(
            turns=(TurnRecord(2, "", "color", True),),
            pending_ask_attribute="material",
        )
        asked = asked_attributes(state)
        self.assertEqual(asked, {"color", "material"})
        self.assertIsNone(select_question(self.retained, self.catalog, (), asked, 3).ask_attribute)

    def test_no_effect_and_final_turn_abstain(self):
        # Retrieval evidence outranks soft preferences: no branch changes order.
        retained = retained_pool(self.catalog, scores=(3.0, 2.0, 1.0))
        decision = select_question(retained, self.catalog, (), set(), 1)
        self.assertIsNone(decision.ask_attribute)
        self.assertTrue(decision.question_values)
        self.assertTrue(all(question.mean_impact == (0, 0, 0) for question in decision.question_values))
        final = select_question(self.retained, self.catalog, (), set(), 10)
        self.assertIsNone(final.ask_attribute)
        self.assertEqual(final.question_values, ())

    def test_missing_and_single_value_coverage_abstain(self):
        catalog = {
            "A": {"features": ["red", "red"], "rating_number": 0},
            "B": {"features": ["", "red"], "rating_number": 0},
        }
        decision = select_question(retained_pool(catalog), catalog, (), set(), 1)
        self.assertIsNone(decision.ask_attribute)
        self.assertEqual(decision.question_values, ())

    def test_provisional_pool_preserved_and_empty_pool_diagnostic(self):
        claims = (ObservedClaim("feature", "waterproof", "required"),)
        retained = retained_pool(self.catalog, claims)
        self.assertTrue(all(result.status is EligibilityStatus.PROVISIONAL for result in retained))
        decision = select_question(retained, self.catalog, claims, set(), 1)
        self.assertEqual(decision.ask_attribute, "color")
        self.assertTrue(all(result.status is EligibilityStatus.PROVISIONAL for result in retained))
        empty = select_question((), {}, (), set(), 1)
        self.assertIsNone(empty.ask_attribute)
        self.assertIn("investigate", empty.diagnostic)

    def test_fixed_pool_m4_m5_light_policy_and_inputs_unchanged(self):
        claims = [ObservedClaim("color", "stale value", "unresolved")]
        original = deepcopy((self.catalog, claims, self.retained))
        with (
            patch("starter.dialogue.assess_candidate_constraints", wraps=assess_candidate_constraints) as assess,
            patch("starter.dialogue.build_ranking_records", wraps=build_ranking_records) as rank,
        ):
            select_question(self.retained, self.catalog, claims, set(), 1)

        self.assertEqual((self.catalog, claims, self.retained), original)
        # Six branches, each assessing exactly the original three candidates.
        self.assertEqual(assess.call_count, 18)
        for offset in range(0, assess.call_count, 3):
            calls = assess.call_args_list[offset:offset + 3]
            self.assertEqual(tuple(call.args[0] for call in calls), tuple(result.candidate for result in self.retained))
        self.assertEqual(rank.call_count, 7)  # Baseline plus six branches.
        for call in rank.call_args_list:
            policy = call.args[3]
            self.assertEqual(policy.cap, 0.10)
            self.assertEqual(policy.penalty_by_state[AssessmentState.INFERRED], 0.02)
            for state in (AssessmentState.UNKNOWN, AssessmentState.AMBIGUOUS, AssessmentState.UNRESOLVED):
                self.assertEqual(policy.penalty_by_state[state], 0.05)
        color_claims = assess.call_args_list[0].args[2]
        self.assertEqual(color_claims, (ObservedClaim("color", "blue", "preferred"),))

    def test_raw_classifier_does_not_split_or_reclassify_hidden_slots(self):
        catalog = {
            "A": {"features": ["blue cotton"], "rating_number": 0},
            "B": {"features": ["red nylon"], "rating_number": 0},
        }
        decision = select_question(retained_pool(catalog), catalog, (), set(), 1)
        self.assertEqual(decision.ask_attribute, "material")
        self.assertEqual(len(decision.question_values), 1)
        self.assertEqual(tuple(branch.value for branch in decision.question_values[0].branches), ("blue cotton", "red nylon", None))


if __name__ == "__main__":
    unittest.main()
