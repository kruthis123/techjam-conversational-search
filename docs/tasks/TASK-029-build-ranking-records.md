# TASK-029: Build ranking records from retained evidence

- Status: `Verified`
- Owner: `implementer`
- Roadmap milestone: `M5 — Ranking baseline`
- Related accepted ADRs: `ADR-015`

## Goal

Convert retained M4 candidates, active claims, and raw catalog records into the
explicit ranking records consumed by TASK-028 without sharing a signal between
ranking groups.

## Inputs and outputs

Inputs:

- retained `EligibilityResult` values;
- raw catalog records keyed by `parent_asin`;
- active `ObservedClaim` values;
- an explicit uncertainty policy containing per-state penalties and a total
  cap.

Output: one `RankingRecord` per retained candidate, preserving candidate order.

## Feature definitions

- Direct relevance is the mean token coverage of active required, non-budget
  claim values against the supported catalog text fields. Each claim's score is
  its distinct matched tokens divided by its distinct tokens. Soft preferences
  and route evidence do not contribute.
- Retrieval evidence is fused RRF score divided by the highest fused score in
  the retained set. No route-local rank or score is copied into another group.
- Soft preference is the same mean token-coverage calculation applied only to
  active preferred, non-budget claims.
- Uncertainty penalty is the sum of the policy value for each `INFERRED`,
  `UNKNOWN`, `AMBIGUOUS`, or `UNRESOLVED` hard-constraint assessment, limited by
  the policy cap. Confirmed matches add no penalty.
- Popularity is the raw integer catalog `rating_number`.

Empty claim groups score `0.0`. Budget remains owned by its constraint
assessment and uncertainty behavior; its numeric relation is not converted into
topical token relevance.

## Allowed files

- `starter/ranking.py`
- `tests/test_ranking.py`
- `docs/tasks/TASK-029-build-ranking-records.md`
- `docs/PROJECT_STATE.md`

## Non-goals

- Choosing the uncertainty policy values or cap.
- Reassessing eligibility or restoring ineligible candidates.
- Reusing BM25, facet, dense, or route-local scores as direct relevance.
- Supporting synonyms, inferred product claims, field weights, tolerance bands,
  learned features, or average-rating quality priors.
- Preparing or running the M5 experiment.

## Acceptance criteria

- Given required and preferred claims, when records are built, then required
  non-budget token coverage contributes only to direct relevance and preferred
  non-budget coverage contributes only to soft preference.
- Given retained candidates with fused scores, when records are built, then
  retrieval evidence is normalized by the retained-set maximum and candidate
  order is preserved.
- Given multiple uncertain assessments, when records are built, then their
  configured penalties accumulate only to the configured cap while confirmed
  matches add no penalty.
- Given catalog rating counts, when records are built, then each record carries
  its product's `rating_number` as popularity.
- Given no retained candidates, when records are built, then the result is an
  empty tuple.

## Test cases

- Partial required-token coverage plus a separate preferred match.
- Two fused scores normalized against one maximum.
- Multiple uncertainty states reaching the total cap.
- Empty input.

## Verification commands

```bash
unset VIRTUAL_ENV && uv run --python 3.12 python -m unittest tests.test_ranking -v
unset VIRTUAL_ENV && uv run --python 3.12 python -m unittest discover -v
```

## Risks or assumptions

- M4 supplies only retained confirmed or provisional candidates.
- The fixed catalog supplies numeric `rating_number` for every product.
- Exact token coverage is a deliberately small direct-comparison baseline. Its
  usefulness and the uncertainty values remain experiment questions.

## Approval record

Approved under the user's explicit instruction to proceed to M5 on
`2026-10-20`.

## Implementation evidence

- Claim-group ownership and popularity:
  `test_keeps_required_and_preferred_coverage_separate` verifies `0.5` partial
  required-token coverage, `1.0` preferred-token coverage, exclusion of a
  required budget claim from topical relevance, and raw `rating_number` `17`
  as popularity.
- Retrieval normalization and order preservation:
  `test_normalizes_fused_scores_and_preserves_candidate_order` verifies fused
  scores `0.2` and `0.4` become `0.5` and `1.0` without changing the input
  candidate order.
- Capped uncertainty:
  `test_accumulates_uncertainty_only_to_policy_cap` verifies multiple uncertain
  assessments accumulate to the supplied `0.25` cap while a confirmed match
  produces a `0.0` penalty.
- Empty input: `test_empty_input_returns_empty_tuple` verifies no retained
  candidates produce `()`.
- Focused verification passed on `2026-10-20`: `unset VIRTUAL_ENV && uv run
  --python 3.12 python -m unittest tests.test_ranking -v` (`8` tests).
- Full verification passed on `2026-10-20`: `unset VIRTUAL_ENV && uv run
  --python 3.12 python -m unittest discover -v` (`121` tests).

## Review findings and resolution

- Independent review found no actionable findings.
- Independent acceptance verification passed all five criteria.
- The focused ranking suite passed `8/8` tests and the complete deterministic
  suite passed `121/121` tests.
