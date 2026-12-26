# M7 fixed end-to-end tuning experiment

Status: real tuning experiment completed on `2026-12-06` after the user authorized
diagnosis and rerun. TASK-034 through TASK-036 are Verified; all 172 tests pass.
Both 160-session repeats passed technical and repeatability checks. The user
accepted the reproducible baseline and closed M7 on 2026-12-26.

## Question and fixed setup

Does the integrated M1–M6 baseline execute reproducibly without technical or
contract failures, and where does it observably lose targets across turns?
This is one fixed run repeated for reproducibility, not a strategy comparison.

Use Python 3.12 and the repository's uv dependencies (`uv sync --python 3.12`).
Run from the repository root. The prepared `data/m4_tuning.jsonl` and
`data/m4_split_manifest.json` must already exist. The runner reuses ADR-014's
canonical path, SHA-256, ordered ID, count and disjoint-membership validation
before constructing an Agent. It does not regenerate the split, load the full
public set, or open protected holdout records. Holdout hashes/IDs in the report
are copied manifest metadata only.

The fixed configuration is lexical BM25, facet and SVD-256 at depth 100 each;
RRF constant 60; cutoff 300; light uncertainty (inferred 0.02, other uncertain
states 0.05, cap 0.10); exact lexicographic ranking; M6 equal-weight branch-impact
questions with known/asked/indifference/final-turn safeguards. Profiles are
ignored. Search is rebuilt each turn. No LLM, credentials, network inference,
fallback, parameter sweep or new tuning choice is introduced.

## User-run command

Run this yourself:

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m experiments.m7_evaluate_agent --catalog data/catalog.jsonl --output tmp/m7-end-to-end.json
```

`--repeats 2` is the default. Each repeat initializes one Agent/index instance
and reuses it across sessions, invoking the unchanged official `evaluate` once
per sample. A repeat creates fresh session state via the official reset calls.
`--repeats 1` is available for investigation but cannot establish repeatability
and therefore never makes the overall report valid for acceptance. There is no
`--dataset`, manifest, holdout or strategy override. `--help` reads no dataset.

The report records the actual Python process command (`sys.orig_argv`), input
and source hashes, split manifest, Python/platform/dependency versions, relevant
thread/hash environment variables and random-state choices. The command above
also records the uv launcher/environment needed to reproduce the invocation.

## Read the report in this order

1. Check top-level `valid_for_acceptance`, each run's initialization/evaluation
   errors, and each session's `guardrails`. Official scores can coexist with
   failures because the evaluator substitutes an empty response after an
   exception. The measurement wrapper records and rethrows each exception;
   diagnostic errors, missing turn evidence and retained/ranked/emitted
   confirmed contradictions also invalidate a run. Initialization failure has
   explicit error evidence and no fabricated score. A partial run reports only
   observed sessions and remains invalid. The script writes invalid reports
   for investigation; its exit status alone is not an acceptance decision.
2. Check `repeatability.checked`, `outcomes_equal` and `behavior_equal`. Official
   session outcomes and all diagnostic behavioral fields must match. Random
   session UUIDs, stage/turn/init/run timings and RSS are excluded. Timing-only
   differences are expected. Two identical failed runs still fail guardrails.
3. Read `runs[].overall` and `scenario_metrics`: official `metric_summary`, raw
   sample/hit/miss counts, efficiency and the unchanged composite formula.
   `sessions[].official` retains exact outcomes, including first-hit turn and
   reciprocal rank. Misses contribute turn 11. Token use is summed from official
   results. No inference token cost is expected for this no-LLM baseline.
4. Inspect `sessions[].turns`: `diagnostic` is the complete runtime record;
   `target` is attached only after official evaluation returns. Target ranks
   cover routes, full union, cutoff, retained eligibility, ranking and emission.
   A null rank means observed absence; a missing stage key means unavailable
   evidence after failure. `observed_loss_boundaries` identifies visible losses,
   not proven intent-understanding or policy root causes. Ranking-to-emission
   loss can simply mean the target ranked below ten. Review exclusion assessments
   before deciding whether a loss is justified.
5. Distinguish `pre_override_target_emitted` from `official_conversion`.
   Pre-override targets do not count as conversion. `question_observations`
   records the next reply, claim/top-ten changes and target rank before/after an
   asked question, flagging replies coincident with an override. These are
   observations, not a causal estimate of question value; other state, retrieval
   and override changes can explain them. A final question with no next turn
   has no next-turn observation, but remains in its diagnostic record.
6. Inspect `signals` for unresolved input, empty pools, stagnation and loss
   boundary counts. These are investigation signals, not automatic failures or
   triggers for changing strategy. Read stage timings, measured Agent.respond
   call latency, initialization time, total run time and process peak RSS.

Stage timings include computation and diagnostic serialization overhead; call
latency includes the complete Agent.respond operation. Initialization includes
Agent construction and the official catalog index used for simulation. Run time
includes initialization, evaluation and post-hoc annotation, excluding report
serialization and manifest hashing. No hard timeout is enforced. RSS units are
bytes on macOS, KiB on Linux, otherwise platform-native getrusage units. RSS is a
process lifetime high-water mark, cumulative across repeats, not per-session or
incremental Agent memory. Real branch evaluation may be costly on large pools;
measure it here before proposing optimization.

## User evidence and completion decision

Fill this after your run; leave settings unchanged while collecting evidence:

- Report path/digest, command and environment:
- Validity and any technical/contract/contradiction findings:
- Repeatability outcome/behavior result:
- Overall/scenario counts, HitRate@10, MRR, MTTC and composite:
- Initialization, turn/stage latency and RSS observations:
- Unresolved, empty-pool and stagnation patterns:
- Target-loss examples with sample ID, turn and exact stage evidence:
- Question/reply observations and override confounds:
- Revisit cutoff 300: do later-turn union/cutoff observations warrant a new test?
- Revisit light uncertainty/exact ranking: where are targets lost or moved?
- Revisit M6 questions: useful observed replies, no-effect questions, branch
  mismatch, or excessive question-stage cost?
- Revisit route retention after stronger later-turn queries:
- Decision: keep / change / defer, with limitations and next experiment question:

Acceptance requires no unresolved technical/contract/retained-contradiction
failure and reproducible behavior; a passing boolean does not decide quality or
close M7. Only the user chooses keep/change/defer and milestone completion.
This unpaired run cannot select new settings or establish causal improvements.
No holdout validation is part of this task. Keep the protected holdout untouched.

## Recorded execution — 2026-12-06

The original run was still active after over 25 hours with no report written.
A native stack sample showed heavy regex work. Source inspection identified
repeated tokenization and unchanged hard-constraint assessment for every answer
branch. TASK-036 reuses that evidence within a turn and uses the exact ranking
hierarchy to avoid soft-score work that cannot affect the top ten, preserving all
boundary ties and every answer branch. Independent reference-equivalence checks
passed. No ranking, retrieval, question or branch-selection setting changed.

The primary reran the command above with `python -u` for immediate progress and
the absolute output path requested by the user. Both runs completed and the JSON
was parsed and validated. All recorded source hashes match the actual source.

- Report: `tmp/m7-end-to-end.json` (1,568,011,452 bytes; full diagnostics).
- SHA-256: `5eb298dd98d3db82c06a98781a0a275a1493aa3ed8be5870c76717d1f8980563`.
- Two repeats, each covering the exact 160 canonical tuning IDs.
- Top-level validity: true; outcome and behavioral repeatability: true.
- Both runs: 47 hits, 113 misses; HitRate@10 0.29375, MRR 0.134678,
  MTTC 8.325, Efficiency 0.2675, composite 0.240778.
- Recorded run times: 108.316s and 110.027s, including initialization of 7.617s
  and 7.364s; report serialization is excluded from these timings.
- Initialization and evaluation errors: none. No protected holdout was read.

## Acceptance decision — 2026-12-26

The user accepted M7 as the reference for paired experiments. Count each session
once. Of 113 misses, 59 never entered the retrieval union and 54 failed to reach
a conversion-eligible top ten despite retrieval. No targets were lost at cutoff
or eligibility. The agent asked in only 10 sessions and 109 misses had no question.
Test the zero-impact question gate next while keeping the other settings fixed.
The full diagnostic file stays local due to its size. The command above regenerates
it. Timings vary across executions.
