from __future__ import annotations

from copy import deepcopy
import random
import unittest
from unittest.mock import patch

from starter.constraint_comparison import assess_candidate_constraints
from starter.dialogue import (
    LIGHT_UNCERTAINTY, BranchImpact, DialogueDecision, QuestionValue,
    asked_attributes, select_question,
)
from starter.eligibility import AssessmentState, EligibilityStatus, partition_candidate_eligibility
from starter.fusion import FusedCandidate
from starter.intent import ObservedClaim, _classify
from starter.ranking import UNCERTAIN_STATES, build_ranking_records, order_ranking_records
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


def _top_ten(
    retained: Sequence[EligibilityResult],
    catalog: Mapping[str, dict[str, object]],
    claims: Sequence[ObservedClaim],
) -> tuple[str, ...]:
    records = build_ranking_records(retained, catalog, claims, LIGHT_UNCERTAINTY)
    return tuple(record.parent_asin for record in order_ranking_records(records)[:10])


def _uncertainty(results: Sequence[EligibilityResult]) -> int:
    return sum(
        assessment.state in UNCERTAIN_STATES
        for result in results
        for assessment in result.assessments
    )


def reference_select_question(
    retained: Sequence[EligibilityResult],
    catalog: Mapping[str, dict[str, object]],
    claims: Sequence[ObservedClaim],
    already_asked: set[str],
    turn: int,
) -> DialogueDecision:
    """Compare equal-weight raw-catalog reply branches on one retained pool.

    Impact counts changed top-ten slots, changed eligibility statuses, then
    reductions in uncertain hard assessments. These are proxies, not predicted
    target gains. Preferred replies normally affect only ranking under M4.
    """
    if not retained:
        return DialogueDecision(None, diagnostic="No suitable match; investigate the empty retained pool.")
    if turn >= 10:
        return DialogueDecision(None)

    established = {
        claim.attribute for claim in claims
        if claim.stance not in {"inferred", "unresolved", "unknown"}
    }
    values_by_attribute: dict[str, set[str]] = {}
    covered_by_attribute: dict[str, set[str]] = {}
    for result in retained:
        asin = result.candidate.parent_asin
        record = catalog[asin]
        # Preserve whole feature strings and detail entries; do not select
        # hidden-card slots or derive values from titles or target labels.
        values = list(record.get("features") or [])
        values.extend(
            f"{key}: {value}" for key, value in (record.get("details") or {}).items()
        )
        for value in values:
            if not value.strip():
                continue
            attribute = _classify(value)
            if attribute in established or attribute in already_asked:
                continue
            values_by_attribute.setdefault(attribute, set()).add(value)
            covered_by_attribute.setdefault(attribute, set()).add(asin)

    baseline_top = _top_ten(retained, catalog, claims)
    baseline_uncertainty = _uncertainty(retained)
    questions = []
    for attribute, values in sorted(values_by_attribute.items()):
        if len(values) < 2:
            continue
        branches = []
        for value in (*sorted(values), None):
            reply = ObservedClaim(
                attribute, value, "indifferent" if value is None else "preferred"
            )
            branch_claims = tuple(
                claim for claim in claims if claim.attribute != attribute
            ) + (reply,)
            assessed = tuple(
                assess_candidate_constraints(
                    result.candidate, catalog[result.candidate.parent_asin], branch_claims
                )
                for result in retained
            )
            branch_retained, _ = partition_candidate_eligibility(assessed)
            branch_top = _top_ten(branch_retained, catalog, branch_claims)
            changed_positions = sum(
                (baseline_top[index] if index < len(baseline_top) else None)
                != (branch_top[index] if index < len(branch_top) else None)
                for index in range(max(len(baseline_top), len(branch_top)))
            )
            branches.append(BranchImpact(value, (
                changed_positions,
                sum(before.status != after.status for before, after in zip(retained, assessed)),
                baseline_uncertainty - _uncertainty(assessed),
            )))
        mean = tuple(
            sum(branch.impact[index] for branch in branches) / len(branches)
            for index in range(3)
        )
        questions.append(QuestionValue(
            attribute,
            len(covered_by_attribute[attribute]) / len(retained),
            tuple(branches),
            mean,
        ))

    # Alphabetical iteration preserves the attribute-name tie break.
    best = max(questions, key=lambda question: question.mean_impact, default=None)
    selected = best.attribute if best and best.mean_impact > (0, 0, 0) else None
    return DialogueDecision(selected, tuple(questions))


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
        # Hard assessments and ranking are independent of the six replies.
        self.assertEqual(assess.call_count, len(self.retained))
        self.assertEqual(rank.call_count, 1)
        self.assertEqual(rank.call_args.args[3], LIGHT_UNCERTAINTY)
        self.assertEqual(
            tuple(call.args[0] for call in assess.call_args_list),
            tuple(result.candidate for result in self.retained),
        )
        self.assertEqual(
            select_question(self.retained, self.catalog, claims, set(), 1),
            reference_select_question(self.retained, self.catalog, claims, set(), 1),
        )

    def test_complete_decisions_and_ranking_records_match_original(self):
        rng = random.Random(36)
        for case in range(80):
            catalog = {}
            for index in range(rng.randrange(2, 22)):
                catalog[f"P{index:02}"] = {
                    "parent_asin": f"P{index:02}",
                    "title": rng.choice(["shoes", "bag", None]),
                    "features": rng.sample(["red", "blue", "cotton", "nylon", "under $30", "up to $50"], rng.randrange(5)),
                    "details": rng.choice([{}, {"Style": "casual"}, {"Style": "formal"}]),
                    "price": rng.choice([None, 20, 40]),
                    "rating_number": rng.randrange(5),
                }
            # Include ordered fractions such as 1/3 and 1/7, empty values,
            # required budgets, and non-established claims eligible for replacement.
            claims = (
                ObservedClaim("category", rng.choice(["shoes", "bag", None]), "required"),
                ObservedClaim("budget", "under $50", rng.choice(["required", "unknown", "preferred"])),
                ObservedClaim("color", rng.choice(["red", None]), rng.choice(["unknown", "inferred", "unresolved", "indifferent"])),
                ObservedClaim("feature", "red blue cotton", "preferred"),
                ObservedClaim("other", "red blue cotton nylon shoes bag casual", "preferred"),
                ObservedClaim("size", None, "preferred"),
            )
            pool, _ = partition_candidate_eligibility(retained_pool(
                catalog, claims, [rng.choice([1.0, 1.0, 2.0]) for _ in catalog],
            ))
            asked = rng.choice([set(), {"material"}, {"color", "style"}])
            turn = rng.choice([1, 3, 9, 10])
            with self.subTest(case=case):
                with patch("tests.test_dialogue.order_ranking_records", wraps=order_ranking_records) as reference_order:
                    expected = reference_select_question(pool, catalog, claims, asked, turn)
                with patch("starter.dialogue.order_ranking_records", wraps=order_ranking_records) as optimized_order:
                    actual = select_question(pool, catalog, claims, asked, turn)
                self.assertEqual(actual, expected)
                reference_calls = reference_order.call_args_list
                optimized_calls = optimized_order.call_args_list
                if optimized_calls:
                    self.assertEqual(optimized_calls[0].args[0], reference_calls[0].args[0])
                # Normal-path records retain exact floats and order within the
                # invariant prefix. The fast path emits no branch ranking calls.
                if len(optimized_calls) > 1:
                    self.assertEqual(len(optimized_calls), len(reference_calls))
                    for actual_call, expected_call in zip(optimized_calls[1:], reference_calls[1:]):
                        expected_records = {record.parent_asin: record for record in expected_call.args[0]}
                        for record in actual_call.args[0]:
                            self.assertEqual(record, expected_records[record.parent_asin])

    def test_unique_top_keys_skip_soft_scoring_with_secondary_impacts(self):
        catalog = {
            f"P{index:02}": {"features": ["red" if index % 2 else "blue"], "rating_number": 0}
            for index in range(13)
        }
        # Ties below the boundary do not affect unique top-ten positions.
        scores = list(range(30, 20, -1)) + [1.0] * 3
        pool = retained_pool(catalog, scores=scores)
        for claims in ((), (ObservedClaim("feature", None, "required"),)):
            with self.subTest(claims=claims):
                expected = reference_select_question(pool, catalog, claims, set(), 1)
                with (
                    patch("starter.dialogue.replace") as score_branch,
                    patch("starter.dialogue.order_ranking_records", wraps=order_ranking_records) as order,
                ):
                    actual = select_question(pool, catalog, claims, set(), 1)
                self.assertEqual(actual, expected)
                score_branch.assert_not_called()
                self.assertEqual(order.call_count, 2 if claims else 1)
                self.assertEqual(len(actual.question_values[0].branches), 3)
                self.assertEqual(actual.question_values[0].mean_impact, (0, 13, -13) if claims else (0, 0, 0))

    def test_tenth_eleventh_tie_scores_entire_exact_prefix(self):
        catalog = {
            f"P{index:02}": {"features": ["red" if index == 10 else "blue"], "rating_number": 0}
            for index in range(15)
        }
        scores = list(range(20, 11, -1)) + [5.0, 5.0] + [1.0] * 4
        pool = retained_pool(catalog, scores=scores)
        expected = reference_select_question(pool, catalog, (), set(), 1)
        from dataclasses import replace
        with (
            patch("starter.dialogue.replace", wraps=replace) as score_branch,
            patch("starter.dialogue.order_ranking_records", wraps=order_ranking_records) as order,
        ):
            actual = select_question(pool, catalog, (), set(), 1)
        self.assertEqual(actual, expected)
        self.assertEqual(actual.question_values[0].branches[1].value, "red")
        self.assertEqual(actual.question_values[0].branches[1].impact, (1, 0, 0))
        self.assertEqual(score_branch.call_count, 11 * 3)
        for call in order.call_args_list[1:]:
            self.assertEqual({record.parent_asin for record in call.args[0]}, {f"P{i:02}" for i in range(11)})

    def test_product_and_branch_tokens_are_reused(self):
        from starter.constraint_comparison import _tokens

        catalog = {
            f"P{index:02}": {"title": f"unique product {index}",
                            "features": [f"red shade {index}"], "rating_number": 0}
            for index in range(15)
        }
        pool = retained_pool(catalog)
        with patch("starter.dialogue._tokens", wraps=_tokens) as tokenize:
            actual = select_question(pool, catalog, (), set(), 1)
        self.assertEqual(actual, reference_select_question(pool, catalog, (), set(), 1))
        arguments = [call.args[0] for call in tokenize.call_args_list]
        for record in catalog.values():
            self.assertEqual(arguments.count(record["title"]), 1)
            self.assertEqual(arguments.count(record["features"][0]), 1)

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
