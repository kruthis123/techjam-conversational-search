# TASK-033: Prepare the M6 dialogue experiment

- Status: `Verified`
- Owner: `implementer`
- Related accepted ADRs: `ADR-016`, `ADR-015`

## Goal

Prepare a user-run fixed-input dialogue trace comparing recommend-only with
branch-impact question selection, without running the comparison for the user.

## Inputs and outputs

Inputs: small deterministic toy catalog and dialogue fixtures defined in the
runner, plus output path. Output: JSON trace with candidate IDs, active intent,
question coverage/branches/mean impact, selected attribute, response, actual
official simulator reply, next intent, next ranking, and target rank before and
after. Target labels belong only to trusted simulator setup and post-processing,
never to runtime question/ranking/response inputs.

## Fixed comparison and non-goals

Hold candidate pools and M5 light uncertainty/exact comparison fixed for both
policies. Include tied-candidate useful question and distinct retrieval-score
no-effect examples. Exercise no preference, already asked, unresolved linked
reply, provisional-only, no candidates, final turn, and deliberately invalid
response validation. For the unresolved fixture, explicitly inject an empty
linked reply and label it as a parser-failure probe, not a simulator output.

Only the experiment harness may import official `customer_reply` to produce
actual replies from explicit synthetic simulator cards; no hidden-card
reconstruction, frozen catalog, public dataset, holdout, full Agent wiring,
retrieval, tuning, or automatic policy adoption. This is a capability exercise,
not official evaluator metrics. Do not run the complete comparison yourself.

## Allowed files

`experiments/m6_compare_dialogue.py`, `tests/test_m6_compare_dialogue.py`,
`docs/experiments/M6-dialogue-experiment.md`, this task,
`docs/PROJECT_STATE.md`, M6 status only in `docs/IMPLEMENTATION_ROADMAP.md`.

## Acceptance criteria

- Given fixed fixtures, when the user runs either policy, then both receive the
  same initial candidate pool, intent and ranking; the target label is isolated
  from runtime capability inputs.
- Given a selected attribute, when the harness obtains a simulator reply, then
  M2 question/reply linking updates intent and M4/M5 produce the next ranking;
  question evidence, response validity, and before/after results are inspectable.
- Given the named boundary fixtures, when traced, then already asked/indifferent
  attributes are not repeated, unresolved input is surfaced, provisional and
  empty paths are explicit, final-turn attribute is null, and the deliberately
  invalid response is reported as a caught error.
- Given CLI help, when invoked, then required output and synthetic/no-holdout
  scope are documented without executing the comparison.
- Given the handoff, when read, then it gives exact execution command, small
  code reading guide, report fields, caveats, decision questions and completion
  evidence, and honestly states the user-run comparison remains unrun.

## Tests and verification

Use focused synthetic fixture subcases and CLI help, not the whole comparison.
Test meaningful rank change, no-effect and boundary traces with expected values.

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest tests.test_m6_compare_dialogue -v
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest discover
```

## Risks and assumptions

Preferred replies affect ranking only after exact higher-group ties in the
current policy. Report this limitation. Synthetic cards and branch values are
illustrations, not evidence of broad quality or calibrated probabilities.

## Approval record

Approved under the user's autonomous M6 instruction on `2026-12-05`.

## Implementation evidence

Implemented for review on `2026-12-05`; status remains Approved pending review.

Changed files: `experiments/m6_compare_dialogue.py`,
`tests/test_m6_compare_dialogue.py`, `docs/experiments/M6-dialogue-experiment.md`,
this task, task-related `PROJECT_STATE.md` fields and M6 roadmap status.
Prior runtime modules and existing writes were preserved.

Acceptance evidence:

1. `test_useful_fixture_has_identical_start_and_inspectable_branch_results`
   checks identical initial pool, full state, assessments and ranking for both
   policies on one fixed fixture. Inspection confirms explicit synthetic cards
   go only to harness-local `customer_reply`; runtime calls receive public
   catalog, candidate evidence, claims, asked attributes and turn. Target ranks
   are annotated after all runtime calls, never supplied as capability inputs.
2. That test verifies actual simulator wording, the M2 color question/reply
   link, preferred intent update, downstream ranking and exact branch mean.
   Every branch includes value/impact, claims, assessments, retained IDs and
   full ranking records. Before/after snapshots include M2 state, uncertainty,
   M4 eligibility and M5 scores. Response assembly validates both outputs.
3. Focused subcases cover retrieval-score no-effect abstention, official
   indifference, unresolved injection, provisional-only, empty pool, final turn
   without a simulator call, and a deliberately invalid response caught as a
   ValueError. The unresolved test distinguishes actual simulator text from the
   injected empty linked reply and verifies unchanged claims and no repeat.
   Following draft feedback, `already_asked` now records a real prior linked
   color question and official simulator reply; the test checks color persists
   in asked history and neither the initial nor next decision repeats it.
4. CLI-help test verifies scope/output help and that no fixture executes. The
   actual module `--help` command below also exits successfully without running
   the comparison.
5. The handoff includes the exact command writing `tmp/m6-dialogue.json`, code
   reading order, report fields, case/probe labels, limitations, user decision
   questions and completion-evidence template. It states the comparison is
   unrun and M6 remains open.

Verification:

- Exact focused command above: **7 tests passed**.
- Exact full-suite command above: **149 tests passed** after the linked-history
  correction. These tests exercise individual subcases, not the complete CLI
  comparison or policy adoption.
- `env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m experiments.m6_compare_dialogue --help`: **passed**.
- `git diff --check`: **passed**.

The complete comparison was **not run** and `tmp/m6-dialogue.json` was not
generated. No dataset, holdout, retrieval, actual Agent integration, new
dependency or adoption conclusion was introduced. Independent review and the
user's experiment execution/decision remain pending.

## Review findings and resolution

Independent review found no actionable findings. Independent acceptance
verification mapped evidence to all five criteria and confirmed seven focused
experiment tests, 22 focused M6 tests in total, and all 149 repository tests
pass. The prior-question fixture correction is covered in both initial and next
decisions. The full comparison and protected holdout were not run.
