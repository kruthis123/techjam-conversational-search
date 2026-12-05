from __future__ import annotations

from copy import deepcopy
import unittest

from starter.constraint_comparison import assess_candidate_constraints
from starter.dialogue import DialogueDecision, LIGHT_UNCERTAINTY
from starter.eligibility import EligibilityStatus
from starter.fusion import FusedCandidate
from starter.intent import ObservedClaim
from starter.ranking import RankingRecord, build_ranking_records, order_ranking_records
from starter.response import assemble_response, validate_response


class ResponseTest(unittest.TestCase):
    def setUp(self):
        self.ranked = tuple(
            RankingRecord(f"P{index:02}", 0.0, 0.0, 1.0, 0.0, 0)
            for index in reversed(range(12))
        )
        self.catalog = {record.parent_asin: {} for record in self.ranked}
        self.decision = DialogueDecision("material")

    def test_first_ten_preserve_order_decision_and_inputs(self):
        original = deepcopy((self.ranked, self.catalog, self.decision))
        response = assemble_response(self.ranked, self.decision, self.catalog, 1)

        self.assertEqual(response, {
            "message": "Here are some possible options.",
            "ask_attribute": "material",
            "recommendations": [
                {"parent_asin": record.parent_asin} for record in self.ranked[:10]
            ],
        })
        self.assertEqual((self.ranked, self.catalog, self.decision), original)
        self.assertNotIn("usage", response)

    def test_final_turn_requires_null_without_silent_correction(self):
        response = assemble_response(self.ranked, DialogueDecision(None), self.catalog, 10)
        self.assertIsNone(response["ask_attribute"])
        with self.assertRaisesRegex(ValueError, "turn ten.*investigate"):
            assemble_response(self.ranked, self.decision, self.catalog, 10)

    def test_empty_pool_returns_no_match_and_null(self):
        response = assemble_response((), self.decision, self.catalog, 1)
        self.assertEqual(response, {
            "message": "No suitable match found.",
            "ask_attribute": None,
            "recommendations": [],
        })

    def test_provisional_only_ranking_is_emitted_as_possible_options(self):
        catalog = {"A": {"rating_number": 0}, "B": {"rating_number": 0}}
        claims = (ObservedClaim("feature", "waterproof", "required"),)
        retained = tuple(
            assess_candidate_constraints(FusedCandidate(asin, 1.0, ()), raw, claims)
            for asin, raw in catalog.items()
        )
        self.assertTrue(all(result.status is EligibilityStatus.PROVISIONAL for result in retained))
        ranked = order_ranking_records(build_ranking_records(retained, catalog, claims, LIGHT_UNCERTAINTY))
        response = assemble_response(ranked, DialogueDecision(None), catalog, 2)
        self.assertEqual(response["recommendations"], [{"parent_asin": "A"}, {"parent_asin": "B"}])
        self.assertEqual(response["message"], "Here are some possible options.")

    def test_invalid_emitted_ids_duplicates_and_attributes_raise(self):
        cases = (
            ((RankingRecord("missing", 0, 0, 0, 0, 0),), self.decision, "catalog identity"),
            ((self.ranked[0], self.ranked[0]), self.decision, "duplicate"),
            (self.ranked, DialogueDecision("unsupported"), "allowed attribute"),
        )
        for ranked, decision, reason in cases:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason + ".*investigate"):
                assemble_response(ranked, decision, self.catalog, 1)
        # Only emitted records are validated; the eleventh record is truncated.
        ranked = self.ranked[:10] + (RankingRecord("missing", 0, 0, 0, 0, 0),)
        self.assertEqual(len(assemble_response(ranked, self.decision, self.catalog, 1)["recommendations"]), 10)

    def test_validator_rejects_malformed_baseline_shape_and_changed_order(self):
        valid = assemble_response(self.ranked, self.decision, self.catalog, 1)
        malformed = [None]
        for field in valid:
            response = deepcopy(valid)
            del response[field]
            malformed.append(response)
        for field, value in (
            ("message", None),
            ("usage", {"prompt_tokens": 0, "completion_tokens": 0}),
            ("ask_attribute", []),
            ("ask_attribute", "color"),
            ("recommendations", ()),
            ("recommendations", ["P11"]),
            ("recommendations", [{}]),
            ("recommendations", [{"parent_asin": []}]),
            ("recommendations", [{"parent_asin": ""}]),
            ("recommendations", [{"parent_asin": "P11", "score": 1.0}]),
            ("recommendations", list(reversed(valid["recommendations"]))),
            ("recommendations", valid["recommendations"][:-1]),
            ("recommendations", valid["recommendations"] + [{"parent_asin": "P01"}]),
        ):
            response = deepcopy(valid)
            response[field] = value
            malformed.append(response)
        for response in malformed:
            with self.subTest(response=response), self.assertRaisesRegex(ValueError, "Invalid response:.*investigate and rerun"):
                validate_response(response, self.ranked, self.decision, self.catalog, 1)


if __name__ == "__main__":
    unittest.main()
