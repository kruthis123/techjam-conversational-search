from __future__ import annotations

import unittest

from starter.eligibility import (
    AssessmentState,
    ConstraintAssessment,
    EligibilityResult,
    EligibilityStatus,
)
from starter.fusion import FusedCandidate
from starter.intent import ObservedClaim
from starter.ranking import (
    RankingRecord,
    UncertaintyPolicy,
    build_ranking_records,
    order_ranking_records,
)


class OrderRankingRecordsTest(unittest.TestCase):
    def test_adjusted_relevance_determines_order_before_lower_groups(self) -> None:
        more_relevant = RankingRecord("A", 0.9, 0.1, 0.0, 0.0, 0)
        less_relevant = RankingRecord("B", 0.7, 0.0, 1.0, 1.0, 100)

        ordered = order_ranking_records((less_relevant, more_relevant))

        self.assertEqual(ordered, (more_relevant, less_relevant))
        self.assertEqual(ordered[0].direct_relevance, 0.9)
        self.assertEqual(ordered[0].uncertainty_penalty, 0.1)

    def test_retrieval_then_soft_preference_resolve_higher_group_ties(self) -> None:
        stronger_retrieval = RankingRecord("A", 0.5, 0.0, 0.4, 0.1, 0)
        stronger_preference = RankingRecord("B", 0.5, 0.0, 0.3, 0.9, 0)
        weaker_preference = RankingRecord("C", 0.5, 0.0, 0.3, 0.8, 100)

        ordered = order_ranking_records(
            (weaker_preference, stronger_preference, stronger_retrieval)
        )

        self.assertEqual(
            tuple(record.parent_asin for record in ordered),
            ("A", "B", "C"),
        )

    def test_popularity_then_identity_resolve_complete_ties(self) -> None:
        less_popular = RankingRecord("A", 0.5, 0.0, 0.3, 0.2, 10)
        identity_second = RankingRecord("C", 0.5, 0.0, 0.3, 0.2, 20)
        identity_first = RankingRecord("B", 0.5, 0.0, 0.3, 0.2, 20)

        ordered = order_ranking_records(
            (less_popular, identity_second, identity_first)
        )

        self.assertEqual(
            tuple(record.parent_asin for record in ordered),
            ("B", "C", "A"),
        )

    def test_empty_input_returns_empty_tuple(self) -> None:
        self.assertEqual(order_ranking_records(()), ())


class BuildRankingRecordsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = UncertaintyPolicy(
            {
                AssessmentState.INFERRED: 0.1,
                AssessmentState.UNKNOWN: 0.2,
                AssessmentState.AMBIGUOUS: 0.3,
                AssessmentState.UNRESOLVED: 0.4,
            },
            cap=0.4,
        )

    def test_keeps_required_and_preferred_coverage_separate(self) -> None:
        retained = (self._result("A", 0.2),)
        catalog = {
            "A": {
                "title": "Red trail shoe",
                "rating_number": 17,
            }
        }
        claims = (
            ObservedClaim("feature", "red waterproof", "required"),
            ObservedClaim("style", "trail shoe", "preferred"),
            ObservedClaim("budget", "under 100", "required"),
        )

        records = build_ranking_records(retained, catalog, claims, self.policy)

        self.assertEqual(records[0].direct_relevance, 0.5)
        self.assertEqual(records[0].soft_preference, 1.0)
        self.assertEqual(records[0].popularity, 17)

    def test_normalizes_fused_scores_and_preserves_candidate_order(self) -> None:
        retained = (
            self._result("B", 0.2),
            self._result("A", 0.4),
        )
        catalog = {
            "A": {"rating_number": 10},
            "B": {"rating_number": 20},
        }

        records = build_ranking_records(retained, catalog, (), self.policy)

        self.assertEqual(
            tuple(record.parent_asin for record in records),
            ("B", "A"),
        )
        self.assertEqual(
            tuple(record.retrieval_evidence for record in records),
            (0.5, 1.0),
        )

    def test_accumulates_uncertainty_only_to_policy_cap(self) -> None:
        uncertain = self._result(
            "A",
            0.2,
            AssessmentState.UNKNOWN,
            AssessmentState.INFERRED,
            AssessmentState.CONFIRMED_MATCH,
        )
        confirmed = self._result("B", 0.1, AssessmentState.CONFIRMED_MATCH)
        catalog = {
            "A": {"rating_number": 10},
            "B": {"rating_number": 20},
        }

        records = build_ranking_records(
            (uncertain, confirmed),
            catalog,
            (),
            UncertaintyPolicy(self.policy.penalty_by_state, cap=0.25),
        )

        self.assertEqual(records[0].uncertainty_penalty, 0.25)
        self.assertEqual(records[1].uncertainty_penalty, 0.0)

    def test_empty_input_returns_empty_tuple(self) -> None:
        self.assertEqual(build_ranking_records((), {}, (), self.policy), ())

    @staticmethod
    def _result(
        parent_asin: str,
        fused_score: float,
        *states: AssessmentState,
    ) -> EligibilityResult:
        assessments = tuple(
            ConstraintAssessment("feature", state, "test") for state in states
        )
        status = (
            EligibilityStatus.CONFIRMED
            if all(state is AssessmentState.CONFIRMED_MATCH for state in states)
            else EligibilityStatus.PROVISIONAL
        )
        return EligibilityResult(
            FusedCandidate(parent_asin, fused_score, ()),
            status,
            assessments,
        )


if __name__ == "__main__":
    unittest.main()
