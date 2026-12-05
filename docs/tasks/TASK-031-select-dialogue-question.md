# TASK-031: Select a question by average branch impact

- Status: `Verified`
- Owner: `implementer`
- Related accepted ADRs: `ADR-016`, `ADR-015`

## Goal

Select one useful allowed unknown attribute from observable candidate evidence.

## Inputs and outputs

Inputs: retained eligibility results, catalog, active claims, already asked
attributes, turn. Outputs: selected attribute and small inspectable per-attribute
branch-impact records; empty-pool diagnostic when applicable.

## Allowed files

`starter/dialogue.py`, `tests/test_dialogue.py`, this task, task-related fields
in `docs/PROJECT_STATE.md`.

## Non-goals

Response emission, full Agent wiring, retrieval per hypothetical branch,
evaluator imports in runtime code, private-card reconstruction, running the
milestone experiment, and broad parser changes.

## Acceptance criteria

- Given candidate features/details with two observed values, when evaluated,
  then distinct equally weighted preferred branches plus indifference are
  assessed on one fixed pool using M4 and M5 light uncertainty.
- Given eligible questions, when selected, then positive average top-ten change
  dominates eligibility and uncertainty change, with deterministic ties.
- Given established or already asked attributes, when selected, then they are
  excluded, including an asked attribute whose reply remains unresolved.
- Given turn ten or no useful question, when selected, then the attribute is null.
- Given only provisional candidates, when selected, then candidates remain
  eligible for recommendation; given no retained candidates, return null and
  an inspectable investigation diagnostic.
- Given input catalog and claims, when branches are evaluated, then they remain
  unchanged and target labels are never inputs.

## Tests and verification

Use a tiny fixed catalog for a rank-changing question, a no-effect question,
indifference, asked/known gates, provisional-only, empty pool, and final turn.

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest tests.test_dialogue -v
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest discover
```

## Risks and assumptions

Raw catalog features/details may be sparse; abstention is valid. Proxy branch
impact need not predict the simulator's next reply or target improvement.

## Approval record

Approved by the user's autonomous M6 instruction on `2026-12-05`.

## Implementation evidence

Implemented for review on `2026-12-05`; status remains Approved pending review.

Changed files: `starter/dialogue.py`, `tests/test_dialogue.py`, this task, and
task-related progress fields in `docs/PROJECT_STATE.md`.

Acceptance evidence:

1. `test_distinct_raw_branches_equal_mean_indifference_and_name_tie` checks
   distinct whole feature/detail values, coverage, preferred branches plus
   indifference, and exact equal-weight means. The fixed-pool integration test
   checks all six branches reassess the same three candidates through M4 and
   invoke M5 with explicit light penalties (`0.02`/`0.05`, cap `0.10`).
2. The highest-mean test checks selection by measured impact rather than name,
   and that changes below the top ten have zero value. The tie test checks
   alphabetical resolution independent of pool order. Inspection confirms Python
   tuple comparison orders mean changed top-ten slots, eligibility statuses,
   then hard-uncertainty reduction, and requires a tuple greater than zero.
3. Known-stance tests exclude required, preferred, excluded, acceptable, and
   indifferent attributes. The history test combines an unresolved reply with
   a pending question and verifies neither attribute is repeated.
4. No-effect, single-value/coverage, and final-turn tests verify null selection.
5. Provisional-pool tests verify a useful question can still be selected without
   removing provisional candidates. Empty input returns null plus an explicit
   investigation diagnostic.
6. The fixed-pool test deep-compares catalog, claims, and retained results before
   and after branch evaluation, and checks replacement of an unresolved claim.
   The classifier test verifies whole mixed strings follow M2 classification.
   Runtime inspection confirms no evaluator imports, target-label inputs,
   hidden-card reconstruction, retrieval calls, or new dependencies.

Verification commands are the two commands above: focused suite **9 tests
passed**; full suite **136 tests passed**. `git diff --check` also passed.

Limits: raw string equality defines distinct branches; existing M2 classification
and M5 token matching remain unchanged. With consistent current M4 assessments,
preferred/indifferent replies normally change only ranking, leaving eligibility
and hard uncertainty unchanged. Branch means are observable proxies, not reply
probabilities or measured target gains. Response assembly, Agent integration,
independent review, and the user-run milestone comparison remain outside this
implementation.

## Review findings and resolution

Independent review found no actionable findings and evidence for all six
criteria; primary verification also passed the nine focused tests.
