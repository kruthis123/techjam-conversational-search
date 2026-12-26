# TASK-036: Complete the stalled M7 run without changing its policy

- Status: `Verified`
- Owner: `implementer`
- Related accepted ADRs: `ADR-017`, `ADR-016`, `ADR-015`
- Date: `2026-12-06`

## Goal and evidence

The user authorized investigating and rerunning the incomplete M7 experiment.
The original process ran over 25 hours at about 99% CPU, without an output file.
A one-second macOS sample shows extensive regex/tokenization work; source
inspection shows every hypothetical preferred answer repeats hard assessments
and tokenization across the same fixed candidate pool.

Remove repeated computation while preserving full DialogueDecision equality,
including all branch values, impacts, means and selected attribute. Preserve all
branches, candidates, exact ranking, parameters and simulator behavior. Add
flushed initialization/session/repeat progress output to the runner so a long
experiment is observable. Then primary runs the authorized experiment at the
user's specified output path.

## Allowed files and non-goals

`starter/dialogue.py`, `starter/ranking.py` if necessary,
`tests/test_dialogue.py`, `experiments/m7_evaluate_agent.py`,
`tests/test_m7_evaluate_agent.py`, this task, relevant M7 guide/state entries,
and M7 status in `docs/IMPLEMENTATION_ROADMAP.md`.
No evaluator/catalog/label changes, branch sampling/capping, approximate ranks,
new dependencies, policy changes, or committing/pushing the unfinished milestone.

## Acceptance criteria

- Given representative required/preferred/inferred/unresolved/indifferent intent
  and retained products, when optimized and original selectors run, then complete
  decisions are identical, including floating point means and branch order.
- Given many branch values over one pool, when selected, then tokenization and
  unchanged hard assessments are reused rather than repeated per branch. Verify
  with a meaningful equivalence regression and bounded timing comparison.
- Given the experiment runner, when initialized and sessions complete, then
  flushed progress is visible without changing JSON evidence or scoring.
- Given all existing tests, when run, then they pass or implementation-count
  assertions are replaced with equivalent behavioral/work-reuse checks.

## Verification

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest tests.test_dialogue tests.test_m7_evaluate_agent -v
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest discover
```

## Approval

Approved under continuing M7 authorization and the user's explicit request to
check and rerun the stalled experiment on `2026-12-06`.

## Implementation evidence and review

Independent review found no actionable findings. All 172 repository tests pass;
22 focused tests pass. Complete reference decisions match in 80 seeded cases
and 109 supplemental reviewer cases. Tests cover exact top-ten prefix selection
and rank-ten/eleven ties; no branch or policy changes were introduced. Reviewer
reproduced approximately 10.9x synthetic improvement for tied scores and 54.4x
for unique scores. These timings are not real-catalog runtime estimates.

## Authorized real rerun — 2026-12-06

The primary interrupted only the identified old Python process (PID 50187),
confirmed it and its uv parent stopped, and ran:

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -u -m experiments.m7_evaluate_agent --catalog data/catalog.jsonl --output /Users/kruthishivakumar/Workspace/github/techjam-conversational-search/tmp/m7-end-to-end.json
```

Exit status was zero. Both repeats completed all 160 canonical tuning IDs, with
validity and exact outcome/behavior repeatability passing. Recorded run times
were 108.316s and 110.027s, including 7.617s and 7.364s initialization, excluding
final report serialization. Each had 47 hits, HitRate@10 0.29375, MRR 0.134678,
MTTC 8.325, and no initialization/evaluation error.

The saved JSON was parsed successfully; all recorded source hashes match the
actual source. Its size is 1,568,011,452 bytes and SHA-256 is
`5eb298dd98d3db82c06a98781a0a275a1493aa3ed8be5870c76717d1f8980563`.
The output contains both full diagnostic traces. No holdout evaluation, policy
adoption, milestone completion, commit or push was performed.

Implementation prepared on `2026-12-06`; awaiting independent review. Status
remains Approved. The full real tuning experiment was **not run** by this writer.

Changed files: `starter/dialogue.py`, `starter/ranking.py`,
`tests/test_dialogue.py`, `experiments/m7_evaluate_agent.py`,
`tests/test_m7_evaluate_agent.py`, and this task's evidence section. Existing
integration, runner, documentation and other working-tree edits were preserved.

Acceptance evidence:

- Exact equivalence: the original selector is preserved in the test-only
  `reference_select_question`. Eighty seeded randomized pools compare complete
  `DialogueDecision` values and computed baseline/prefix `RankingRecord` values, using
  exact equality without tolerances. Cases include required text and budget,
  preferred fractions with ordered summation, empty preferred values,
  unknown/inferred/unresolved/indifferent claims, missing catalog information,
  tied and distinct retrieval scores, asked attributes and final turns.
- Work reuse: a focused regression checks one hard assessment per product and
  one base ranking build over a consistent pool, rather than per reply. Another
  checks each product title and distinct branch value is tokenized once. Each
  branch requiring scoring uses `dataclasses.replace` for soft preference only; budget and empty
  token sets are skipped exactly as in M5, with the original score-list order
  and `sum(scores) / len(scores)` retained. All branches and exact comparison
  hierarchy remain intact. Once-only reassessment also preserves original
  behavior when the supplied retained assessments differ from current claims.
- Progress: the synthetic two-repeat runner test verifies flushed repeat start/
  completion, initialization start/completion, and all eight session start/
  completion messages. Existing report, metrics and repeatability checks pass.
- Verification: both exact commands in the Verification section passed:
  focused **22 tests** (`0.631s`), discovery **172 tests** (`3.157s`).

Bounded timing comparison (synthetic only): 300 retained products, 60 distinct
color values plus four material values and both indifference branches, 66 total
branches. Required category and budget, unresolved color, existing preferred
feature; identical fused scores. Three sequential runs per selector using
Python 3.12 on this machine:

| Selector | Seconds per run | Median seconds |
| --- | --- | --- |
| Original reference | 0.288594, 0.267221, 0.265044 | 0.267221 |
| Optimized | 0.025656, 0.025782, 0.025599 | 0.025656 |

Median speedup: **10.42x**; complete decisions exactly equal. This measures the
selector only, not initialization, retrieval, real catalog branch diversity,
or full M7 runtime. No real-data latency or quality claim is established.
The temporary benchmark script was run with:

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache PYTHONPATH=. uv run --python 3.12 python /private/tmp/task036_timing.py
```

Reproducible benchmark body (no official data):

```python
from statistics import median
from time import perf_counter
from tests.test_dialogue import retained_pool, reference_select_question
from starter.dialogue import select_question
from starter.intent import ObservedClaim

catalog = {
    f'P{i:03}': {
        'parent_asin': f'P{i:03}', 'title': 'walking shoes',
        'features': [f'red shade {i % 60}', 'waterproof walking shoes'],
        'details': {'Material': ('cotton', 'nylon', 'leather', 'wool')[i % 4]},
        'description': ['Comfortable walking shoes for everyday use.'] * 8,
        'price': 20 + i % 30, 'rating_number': i % 7,
    } for i in range(300)
}
claims = (
    ObservedClaim('category', 'walking shoes', 'required'),
    ObservedClaim('budget', 'under $50', 'required'),
    ObservedClaim('color', None, 'unresolved'),
    ObservedClaim('feature', 'waterproof walking shoes', 'preferred'),
)
pool = retained_pool(catalog, claims)
results = {}
for name, selector in [('reference', reference_select_question), ('optimized', select_question)]:
    times = []
    for _ in range(3):
        started = perf_counter()
        decision = selector(pool, catalog, claims, set(), 1)
        times.append(perf_counter() - started)
    results[name] = (times, decision)
    print(name, 'seconds:', times, 'median:', median(times), flush=True)
assert results['reference'][1] == results['optimized'][1]
print('exact_equal=True', 'branches=', sum(len(q.branches) for q in decision.question_values),
      'speedup=', median(results['reference'][0]) / median(results['optimized'][0]))
```

Review handoff: inspect the exact-summation and work-reuse change and rerun the
listed verification commands. After review, primary may run the separately
authorized real experiment at the user's specified output path. No branch cap,
policy adjustment, milestone completion, commit or push was performed here.


### Exact top-ten invariance follow-up

At the user's request, added only the exact higher-priority-key fast path and
prefix reduction in `starter/dialogue.py`, corresponding tests in
`tests/test_dialogue.py`, and this evidence. Keys are adjusted relevance and
retrieval evidence, with occurrence counts over **all** branch records. If
all fixed top-ten keys occur once, every branch reuses that top ten with no
per-product soft scoring or branch sorting. Otherwise only the prefix at or
above the tenth key is scored, including every boundary tie. All branch values,
coverage, secondary impacts, means and selection remain emitted unchanged.

The unique-key regression includes ties below tenth place and checks zero
`replace` calls and zero branch ranking calls, including a supplied pool whose
once-only hard reassessment changes every eligibility status and uncertainty.
The boundary regression ties ranks ten and eleven: a red reply moves the
eleventh candidate into the top ten. It checks full decision equality against
the original selector and exactly eleven scored candidates per branch, excluding
the four lower-priority candidates. The 80 seeded cases continue to compare full
decisions and exact float fields for all computed prefix records.

Both required verification commands passed again: **22 focused tests**, **172
all tests**; `git diff --check` passed. Initialization/session/repeat progress
coverage continues to pass without runner changes in this follow-up.

Reran the same synthetic timing recipe above (three runs per selector), then
reran it with just the pool line changed to:

```python
pool = retained_pool(catalog, claims, scores=list(range(300, 0, -1)))
```

| Pool (300 products, 66 branches) | Reference median | Optimized median | Speedup |
| --- | --- | --- | --- |
| Original tied scores | 0.273481s | 0.024576s | 11.13x |
| Unique higher-priority keys | 0.273409s | 0.005132s | 53.28x |

Complete reference decisions were exactly equal in both comparisons. These are
synthetic selector timings; real tuning runtime and fast-path frequency remain
unmeasured. Full real tuning remains unrun, and TASK036 remains Approved awaiting
independent review.
