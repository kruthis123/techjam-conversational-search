# TASK-028: Order explicit ranking records

- Status: `Verified`
- Owner: `implementer`
- Roadmap milestone: `M5 — Ranking baseline`
- Related accepted ADRs: `ADR-015`

## Goal

Order retained candidate ranking records deterministically according to the
accepted M5 lexicographic policy.

## Inputs and outputs

Input: a sequence of ranking records containing candidate identity, direct
relevance, uncertainty penalty, retrieval evidence, soft-preference evidence,
and popularity.

Output: the same records ordered by adjusted relevance, retrieval evidence,
soft preference, popularity, and deterministic identity.

## Allowed files

- `starter/ranking.py`
- `tests/test_ranking.py`
- `docs/tasks/TASK-028-order-ranking-records.md`
- `docs/PROJECT_STATE.md`

## Non-goals

- Deriving feature values from catalog records, intent claims, route evidence,
  or eligibility assessments.
- Selecting uncertainty penalties or their cap.
- Running the M5 comparison experiment.
- Adding tolerance bands, learned ranking, diversity, or scenario-specific
  behavior.

## Acceptance criteria

- Given records with different adjusted relevance, when ranked, then adjusted
  relevance alone determines their order.
- Given equal adjusted relevance, when ranked, then retrieval evidence and then
  soft preference determine order lexicographically.
- Given records tied on the three ranking groups, when ranked, then higher
  popularity comes first and `parent_asin` ascending resolves a complete tie.
- Given a record with a bounded uncertainty penalty, when ranked, then the
  original direct relevance and uncertainty penalty remain separately
  inspectable.
- Given an empty input, when ranked, then the result is empty.

## Test cases

- A more relevant provisional-style record outranks a less relevant record.
- Retrieval and soft preference resolve higher-group ties in sequence.
- Popularity and identity provide deterministic final ties.
- Empty input.

## Verification commands

```bash
unset VIRTUAL_ENV && uv run --python 3.12 python -m unittest tests.test_ranking -v
unset VIRTUAL_ENV && uv run --python 3.12 python -m unittest discover -v
```

## Risks or assumptions

- This task deliberately accepts explicit feature values so the ordering rule
  can be understood and verified before feature extraction is added.
- Numeric values are assumed to be finite outputs of the later deterministic
  feature builder; broad input validation is outside this learning task.

## Approval record

Approved under the user's explicit instruction to proceed to M5 on
`2026-10-20`.

## Implementation evidence

- Adjusted relevance: `test_adjusted_relevance_determines_order_before_lower_groups`
  shows that a record with higher `direct_relevance - uncertainty_penalty`
  outranks stronger values in every lower-priority group.
- Retrieval evidence and soft preference:
  `test_retrieval_then_soft_preference_resolve_higher_group_ties` shows that
  retrieval evidence resolves an adjusted-relevance tie before soft preference,
  and soft preference resolves the remaining tie.
- Popularity and deterministic identity:
  `test_popularity_then_identity_resolve_complete_ties` shows that popularity
  resolves a three-group tie before ascending `parent_asin` resolves a complete
  tie.
- Inspectable relevance and uncertainty: the adjusted-relevance test asserts
  that the ordered record retains its original `direct_relevance` and
  `uncertainty_penalty` fields separately.
- Empty input: `test_empty_input_returns_empty_tuple` returns `()`.
- Focused verification passed on `2026-10-20`: `unset VIRTUAL_ENV && uv run
  --python 3.12 python -m unittest tests.test_ranking -v` (`4` tests).
- Full verification passed on `2026-10-20`: `unset VIRTUAL_ENV && uv run
  --python 3.12 python -m unittest discover -v` (`117` tests).

## Review findings and resolution

- Independent review found no actionable findings.
- Independent acceptance verification passed all five criteria.
- The focused suite passed `4/4` tests and the complete deterministic suite
  passed `117/117` tests.
