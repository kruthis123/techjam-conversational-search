# TASK-035: Prepare the integrated tuning experiment

- Status: `Verified`
- Owner: `implementer`
- Related accepted ADRs: `ADR-017`, `ADR-014`, `ADR-015`, `ADR-016`

## Goal

Produce a reproducible report from the unchanged official evaluator running the
fixed integrated Agent on canonical tuning sessions, with diagnostic target
observations attached after runtime evaluation. The user runs the experiment.

## Inputs and outputs

CLI inputs: catalog path, output path, optional repeat count (default two).
Dataset and manifest are fixed to ADR-014 canonical tuning paths; no dataset or
holdout override. Output: JSON with official overall/scenario metrics and raw
counts, per-session official outcomes, complete turn diagnostics, target loss
observations, operational measurements, repeatability and reproducibility.

## Allowed files

`experiments/m7_evaluate_agent.py`, `tests/test_m7_evaluate_agent.py`,
`docs/experiments/M7-end-to-end-experiment.md`, this task,
`docs/PROJECT_STATE.md`, M7 status only in `docs/IMPLEMENTATION_ROADMAP.md`,
current-status/setup instructions only above the Original README separator in
`README.md`.

## Fixed experiment and non-goals

Call official `evaluate` one sample at a time, reusing one Agent/index instance
within each repeat. Preserve official scenario, hit and override semantics. Use
official metric_summary and unchanged score formulas to aggregate all sessions.
Read diagnostics after evaluation and only then attach target ranks/presence at
routes, union, cutoff, eligibility, ranking and emission. Do not infer proven
intent/policy failure from absence alone. Pre-override emitted targets do not
count as conversion. Include observed next-turn changes after questions, clearly
distinguished from causal policy improvements or override effects.

Measure initialization/run time, stage/turn latency and process peak RSS with
platform units. State that local runner enforces no hard timeout. Technical
failures/response validation errors and retained confirmed contradictions make a
run invalid for acceptance, regardless of evaluator scores. Capture initialization
failure explicitly in the report rather than hiding it as a score. Unresolved
input, empty pools and stagnation remain visible investigation signals.

Compare official session outcomes and behavioral traces across repeats, ignoring
random evaluator session IDs and operational timings/RSS. Record split/input
hashes, source hashes, exact command, fixed configuration, random-state choices,
Python and dependency versions. No full tuning, holdout, strategy comparisons,
parameter selection, timeout framework or runtime optimization in this task.

## Acceptance criteria

- Given prepared tuning, when invoked, then canonical path/hash/ID validation
  occurs before Agent initialization and protected holdout records are not read.
- Given synthetic sessions, when run, then official evaluation controls message,
  continuation and override semantics; aggregate overall/scenario metrics and
  raw counts match official formulas.
- Given successful or failed turns, when reported, then stage target observations
  are attached post hoc, diagnostic evidence is preserved, and technical or
  contradiction guardrail failures prevent acceptance even if scores show hits.
- Given operational measurements and two repeats, when summarized, then time,
  RSS units, initialization errors, deterministic outcome/behavior comparison
  and reproducibility metadata are explicit; timing/UUID changes alone do not
  count as behavioral differences.
- Given CLI help and the handoff, when inspected, then the exact tuning command,
  fixed configuration, reading/report guide, limits, guardrails, prior-choice
  revisit questions and user-owned completion decision are documented without
  executing the real tuning experiment.

## Verification

Use tiny synthetic catalog/session fixtures and fake retriever constructors or
Agent test doubles. Exercise official evaluation, mixed hit/miss scenario metrics,
an exception masked by official evaluation, initialization failure, target loss
boundaries, repeatability and CLI help. Do not load the real tuning set for these
tests. Individual synthetic integration checks are permitted.

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest tests.test_m7_evaluate_agent -v
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest discover
```

## Decision rule and approval

Acceptance requires no unresolved technical/contract/retained-contradiction
failure and reproducible behavioral outcomes. The user inspects quality by
scenario, latency, stage losses and question observations, then keeps, changes
or defers. This run alone is not a paired causal comparison of prior settings.
Only a subsequent user-selected experiment may adopt a changed setting.

Approved under the user's autonomous M7 request on `2026-12-05`.

## Implementation evidence

Implemented for review on `2026-12-05`. Status remains Approved; no real tuning
or holdout execution occurred. TASK-034 source/tests and all pre-existing edits
were preserved. The fixed runtime settings are unchanged.

| Acceptance criterion | Evidence |
| --- | --- |
| Canonical validation before initialization; no holdout reads | `test_canonical_validation_precedes_initialization_without_holdout_reads` uses temporary synthetic canonical-path files and the actual ADR-014 loader. Valid input loads with source/holdout files absent; bad hash, ordered IDs or declared path stops CLI execution before Agent construction. Runner CLI exposes only catalog/output/repeats, not dataset/manifest/holdout overrides. |
| Official scenario/continuation/override behavior and metrics/counts | `test_official_semantics_metrics_and_operational_evidence` wraps the unchanged official evaluate call, checks one sample per call and one Agent/index instance across four scenarios, mixed hits/misses, official metric_summary equality, raw counts, MTTC, composite and token totals. A target emitted before override converts only on turn 3. Actual integrated Agent with fake retrievers; other capabilities are real. |
| Post-hoc evidence and invalidation despite scores | `test_masked_exception_invalidates_even_later_official_hit` proves an evaluator-substituted exception followed by a hit still invalidates acceptance while preserving completed query/error evidence. `test_validation_exception_and_initialization_failure_are_explicit` covers response-validation errors. `test_posthoc_losses_contradiction_guardrail_and_preserved_evidence` checks cutoff/eligibility/ranking/emission losses, unavailable stages, retained contradiction failure even with a hit, missing evidence and unchanged diagnostics. `test_question_observations_mark_override_and_indifference_without_causality` exercises real Boundary indifference and question/reply changes plus an explicitly flagged override coincidence. Inspection: target annotation runs only after official evaluate returns. |
| Measurements, repeatability and reproducibility | Operational test checks initialization/run/turn/stage timing and RSS value/units. `test_repeatability_ignores_uuid_and_measurements_but_detects_behavior` uses two independent official evaluations, verifies UUID/timing/RSS exclusion and detects changed query behavior; one repeat remains unchecked. Initialization-failure test records the exception, zero evaluated sessions and no fabricated composite. `test_manifest_and_main_default_two_repeats_with_synthetic_inputs` checks JSON output, default two repeats, validity, input/source hashes, command, fixed configuration, randomness, dependency metadata and explicit timeout limit. |
| CLI and user handoff | `test_cli_help_has_no_dataset_override` executes module help without reading a dataset. `docs/experiments/M7-end-to-end-experiment.md` supplies exact command, prepared-input prerequisites, settings, report guide, guardrails, operational/causality limits, prior-choice revisit questions and evidence/keep-change-defer template. README updates are solely above Original README; roadmap changes are solely M7 status. |

Exact verification commands executed:

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest tests.test_m7_evaluate_agent -v
# Ran 9 tests in 0.514s — OK
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest discover
# Ran 168 tests in 2.898s — OK
```

`git diff --check` also passed. All runner evaluations used synthetic sessions
and temporary tiny catalogs with retrievers faked; no real tuning, full-public
or protected-holdout records were loaded by these new tests. CLI help performs
no evaluation. No experiment winner, new setting or milestone completion was
selected.

Residual limits: real initialization cost, integrated catalog-scale quality,
latency, branch-policy cost, memory and behavioral reproducibility remain
unverified until the user-run experiment. RSS is process-wide cumulative peak,
not per-session memory. No hard timeout is enforced. A valid report is a
technical/repeatability prerequisite; user review still decides quality and
completion. Repeat count one never establishes overall acceptance.

## Review findings and resolution

Independent review found no actionable findings. Independent acceptance
verification mapped evidence to all five criteria: nine runner tests, ten Agent
integration tests and the complete 168-test suite pass. CLI help also passes.
The reviewer confirmed official scoring/override semantics, canonical tuning
validation, post-hoc target observations, masked-exception guardrails and honest
measurement limits. No real tuning or protected holdout evaluation ran.
