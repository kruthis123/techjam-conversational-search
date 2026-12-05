# M5 experiment: Compare fixed-candidate ranking policies

## Status and decision owner

The user ran the tuning comparison and completed the decision on `2026-12-05`:
retain light uncertainty provisionally, keep exact comparison, and revisit both
after dialogue integration. M5 is complete.

The runner is bound to canonical `data/m4_tuning.jsonl` and
`data/m4_split_manifest.json`. Its normal interface cannot select another
dataset or manifest, and it does not read the protected holdout.

## Fixed comparison

- Routes: lexical BM25, facet, and SVD-256 at depth `100`.
- Candidate boundary: fused once, assessed once, and limited to the provisional
  M4 cutoff `300` before ranking.
- Trusted boundary: the simulator prepares a message and a separate target
  label. Retrieval, fusion, eligibility, and ranking receive no target label.
- Every policy receives the same retained candidate tuple and catalog/claim
  inputs.
- Comparisons: retained `fusion_order`, `no_uncertainty`,
  `light_uncertainty`, and `moderate_uncertainty` exactly as specified in
  TASK-030.
- Sensitivity: adjusted direct relevance is rounded to two decimals only in a
  diagnostic ordering. Application ranking remains unchanged.
- The report records evidence and never selects a policy.

## Exact tuning command

Run this only when ready to perform the user-owned M5 experiment:

```bash
unset VIRTUAL_ENV && uv run --python 3.12 python -m experiments.m5_compare_ranking \
  --catalog data/catalog.jsonl \
  --output tmp/m5-ranking-tuning.json
```

The command writes the report to `tmp/m5-ranking-tuning.json` and prints it to
standard output.

## Report fields to inspect

Confirm top-level `split` is `tuning` and inspect:

- `policies.<name>.overall`: MRR, HitRate@10, and targets entering or leaving
  the top ten relative to fusion order;
- `policies.<name>.by_scenario`: the same metrics for each scenario;
- `policies.<name>.sensitivity`: changed-top-ten and target-rank-change counts;
- `sessions`: message, query, target eligibility, per-policy target rank,
  movement, top ten, target feature values, and rounded sensitivity evidence;
- `reproducibility`: split identity, input hashes, exact command, environment,
  fixed routes/depth/cutoff/RRF constant, feature definitions, policies, and
  sensitivity definition.

## Decision questions for the user

1. Does any M5 policy improve overall or scenario-level MRR and HitRate@10 over
   retained fusion order without causing concerning target losses?
2. Which sessions enter or leave the top ten, and do their target feature values
   explain why?
3. Do light and moderate uncertainty produce meaningfully different outcomes,
   or is the ranking insensitive to the tested values?
4. How often does two-decimal rounding change a top-ten list or target rank? If
   often, inspect those sessions before considering any tolerance-band design.
5. Keep one policy, change the tested values in a new approved task, or defer
   uncertainty penalties until later-turn evidence exists?

The two non-zero settings are spaced probes, not recommended production values.
Do not choose from aggregate metrics alone; inspect every target entering or
leaving the top ten and the scenario slices.

## Completion evidence to report

After the user runs and interprets the experiment, record:

- the exact command, output path, and report SHA-256;
- the tuning sample count and confirmation that no holdout evaluation ran;
- overall and per-scenario MRR and HitRate@10 for all four comparisons;
- target-entered and target-left-top-ten counts and affected session IDs;
- sensitivity changed-top-ten and target-rank counts, with inspected examples;
- the user's keep/change/defer decision and rationale;
- any accepted limitation or follow-up task.

Do not mark M5 complete or adopt a policy until the user records that decision.

## Recorded outcome — 2026-12-05

Report: `tmp/m5-ranking-tuning.json`.

SHA-256: `6c638e8df4ecb207703e8a9bcbe716fb92276aa9895fe888cdd31fbbddc2b435`.

Recorded command:

```bash
uv run --python 3.12 python -m experiments.m5_compare_ranking --catalog data/catalog.jsonl --output /Users/kruthishivakumar/Workspace/github/techjam-conversational-search/tmp/m5-ranking-tuning.json
```

The run used 160 tuning sessions from
`m4-public-scenario-stratified-80-20-v1`. The protected holdout was not evaluated.

| Policy | HitRate@10 | MRR | Entered top ten | Left top ten |
| --- | ---: | ---: | ---: | ---: |
| Fusion order | 0.15625 | 0.057525 | 0 | 0 |
| No uncertainty | 0.23125 | 0.084390 | 12 | 0 |
| Light uncertainty | 0.25625 | 0.101647 | 16 | 0 |
| Moderate uncertainty | 0.25625 | 0.101647 | 16 | 0 |

Light and moderate had identical target ranks across all sessions, with different
top-ten lists in three sessions. Compared with fusion, each improved 71 retained
target ranks, preserved 22, and worsened four; none of the four worsened ranks
caused a target to leave the top ten. Only 97 targets reached the retained pool;
63 were absent before ranking.

Light-policy gains by scenario were 12 additional top-ten targets in Buying,
two in Browsing, two in Intent Override, and none in Boundary. Per-scenario
metrics and all affected session IDs remain in the report. These are first-turn
ranking diagnostics, including the Intent Override slice, rather than official
multi-turn session-conversion scores.

Examples inspected: `public_0053` moved from rank 17 to 6 with direct relevance;
`public_0077` moved from 86 to 37 without penalties and to 3 with light penalties;
`public_0072` moved from 52 to 7 with light penalties.

The rounding diagnostic changed one light-policy top-ten list (`public_0119`)
and no target ranks. No-uncertainty and moderate policies had zero changes in
either sensitivity count. This limited probe does not establish universal
stability, but it supplies no target-rank evidence requiring tolerance bands.

User decision: use light uncertainty provisionally (inferred `0.02`, other
uncertain states `0.05`, cap `0.10`), retain exact comparison, and revisit after
dialogue integration. Larger penalties offered no target-metric benefit in this
run. Cutoff `300` remains provisional and is also due for reconsideration after
dialogue integration.
