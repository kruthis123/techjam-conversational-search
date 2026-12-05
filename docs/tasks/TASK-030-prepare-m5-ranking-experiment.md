# TASK-030: Prepare the M5 ranking experiment

- Status: `Verified`
- Owner: `implementer`
- Roadmap milestone: `M5 — Ranking baseline`
- Related accepted ADRs: `ADR-009`, `ADR-010`, `ADR-011`, `ADR-014`, `ADR-015`

## Goal

Produce a reproducible tuning-only report that lets the user compare the fixed
fusion order with the M5 lexicographic ranker under three uncertainty policies,
without selecting a policy automatically.

## Inputs and outputs

Inputs:

- frozen catalog at a user-supplied path;
- canonical prepared M4 tuning set and split manifest;
- fixed M3 routes at depth `100`;
- fixed M4 candidate cutoff `300`.

Output: one JSON report containing aggregate and per-session ranking evidence.

## Fixed comparison

Every policy receives the same retained candidate tuple produced once per
session. Compare:

1. `fusion_order`: retained RRF order with no M5 reranking;
2. `no_uncertainty`: all uncertainty penalties and cap are `0.0`;
3. `light_uncertainty`: inferred `0.02`, other uncertain states `0.05`, cap
   `0.10`;
4. `moderate_uncertainty`: inferred `0.05`, other uncertain states `0.10`, cap
   `0.20`.

The two non-zero policies are deliberately spaced probes, not recommended
production settings. The user selects, changes, or defers after inspecting the
report.

## Required report evidence

- MRR and HitRate@10 overall and by scenario for every policy;
- target rank and target movement relative to retained fusion order;
- counts of targets entering and leaving the top ten;
- per-session message, query, target eligibility, target feature values, target
  rank, and top-ten identities for each policy;
- a sensitivity diagnostic that rounds adjusted direct relevance to two decimal
  places before applying lower-priority groups, reporting changed top-ten lists
  and target rank changes. This diagnostic does not adopt tolerance bands;
- split identity, input hashes, exact command, environment versions, routes,
  depth, cutoff, RRF constant, feature definitions, and policy values.

## Allowed files

- `experiments/m5_compare_ranking.py`
- `tests/test_m5_compare_ranking.py`
- `docs/experiments/M5-ranking-experiment.md`
- `docs/tasks/TASK-030-prepare-m5-ranking-experiment.md`
- `docs/PROJECT_STATE.md`

## Non-goals

- Running the catalog experiment or selecting a winner for the user.
- Reading or evaluating the protected holdout.
- Changing retrieval, fusion, eligibility, feature definitions, or cutoff 300.
- Adding tolerance bands to application ranking.
- Simulating later dialogue turns, tuning on hidden labels, or adding a learned
  reranker.

## Acceptance criteria

- Given one prepared message, when retrieval, fusion, and eligibility execute,
  then target labels are absent from that processing path and all ranking
  policies receive the same retained candidates and ranking inputs.
- Given synthetic retained candidates, when policies are applied, then the
  report records fusion and policy target ranks, top-ten identities, movement,
  entered/left-top-ten counts, and inspectable target feature values.
- Given sessions from multiple scenarios, when aggregated, then every policy
  reports overall and per-scenario MRR and HitRate@10.
- Given exact and rounded adjusted relevance orderings, when sensitivity is
  summarized, then changed top-ten and target-rank counts are recorded without
  changing the application ranker.
- Given the command-line interface, when help is requested, then it documents
  the tuning-only boundary, canonical split inputs, fixed cutoff, catalog, and
  output without loading the catalog.
- Given the experiment handoff, when read by the user, then it gives the exact
  command, fields to inspect, decision questions, and completion evidence to
  report without claiming the experiment was run.

## Test cases

- One synthetic retained target whose rank changes under uncertainty.
- A target entering or leaving the top ten.
- Buying and Browsing aggregate slices.
- A near-equal adjusted-relevance case changed by two-decimal rounding.
- CLI help.

## Verification commands

```bash
unset VIRTUAL_ENV && uv run --python 3.12 python -m unittest tests.test_m5_compare_ranking -v
unset VIRTUAL_ENV && uv run --python 3.12 python -m unittest discover -v
```

## Risks or assumptions

- This remains a first-turn experiment. Later dialogue may change intent detail,
  candidate composition, and the usefulness of ranking signals.
- Cutoff `300` is provisional and intentionally held fixed so M5 does not retune
  M4 while comparing ranking.
- Two-decimal rounding is a sensitivity probe for the recorded exact-hierarchy
  revisit trigger, not a proposed replacement policy.
- The public target measures hidden-target movement, not universal relevance.

## Approval record

Approved under the user's explicit instruction to proceed to M5 on
`2026-10-20`.

## Implementation evidence

- Label isolation and shared inputs:
  `test_processing_has_no_target_and_shares_retained_ranking_inputs` verifies
  that the processing result contains no target label, every route receives the
  same query at depth `100`, the fixed retained tuple is reused, and all three
  M5 policies receive identical non-penalty ranking inputs.
- Per-session ranking evidence:
  `test_session_records_policy_movement_top_ten_and_target_features` verifies
  fusion and policy target ranks, movement, top-ten identities, a target
  entering the top ten, aggregate entry counts, and inspectable target feature
  values under synthetic uncertainty policies.
- Overall and scenario metrics:
  `test_report_aggregates_overall_and_scenario_metrics` verifies MRR and
  HitRate@10 for every comparison overall and in Buying and Browsing slices.
- Sensitivity evidence:
  `test_sensitivity_records_rounded_top_ten_and_target_rank_change` verifies a
  two-decimal adjusted-relevance probe that changes the top ten and target rank,
  plus both aggregate change counts, without calling the application ranker
  with rounded values.
- CLI boundary:
  `test_cli_help_documents_fixed_tuning_only_boundary` verifies help documents
  the canonical tuning/manifest paths, fixed cutoff `300`, catalog and output,
  and no holdout evaluation without exposing tuning or manifest overrides.
- Reproducibility:
  `test_reproducibility_manifest_records_fixed_configuration` verifies split
  identity, input hashes, exact command, environment, routes, depth, cutoff,
  RRF constant, feature definitions, policy values, and sensitivity definition.
- Handoff inspection: `docs/experiments/M5-ranking-experiment.md` records the
  exact command, report fields, decision questions, completion evidence, and
  states that the real comparison has not been run and remains user-owned.
- Focused verification passed on `2026-10-20`: `unset VIRTUAL_ENV && uv run
  --python 3.12 python -m unittest tests.test_m5_compare_ranking -v` (`6`
  tests).
- Full verification passed on `2026-10-20`: `unset VIRTUAL_ENV && uv run
  --python 3.12 python -m unittest discover -v` (`127` tests).

## Review findings and resolution

- Independent review found no actionable findings.
- Independent acceptance verification passed all six criteria.
- The focused experiment suite passed `6/6` tests and the complete
  deterministic suite passed `127/127` tests.
- The real tuning comparison was not run and the protected holdout was not
  read.
