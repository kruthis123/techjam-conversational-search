# M6: Inspect question value on fixed toy dialogues

The runner is independently reviewed and verified. All 149 repository tests pass,
including 22 focused M6 tests. The user ran the complete comparison and on
`2026-12-05` retained branch-impact selection provisionally with existing
safeguards. M6 is complete; effectiveness must be revisited after M7 integration.

## Run the experiment

From the repository root:

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m experiments.m6_compare_dialogue --output tmp/m6-dialogue.json
```

This writes an indented JSON report to `tmp/m6-dialogue.json`, containing nine
fixed toy fixtures under each of `recommend_only` and `branch_impact` (18 traces).
To run just one policy, add `--policy recommend_only` or `--policy branch_impact`.
`--help` explains the required output path without running the comparison.

No frozen catalog, public sessions, holdout, retrieval or actual Agent is used.
Each trace is one question/reply transition, followed by an inspectable next
decision and validated response. It does not replay a complete shopping session.

## Read the code

1. `experiments/m6_compare_dialogue.py`: `fixtures` lists the nine cases;
   `toy_inputs` supplies the same two catalog products and candidate pool for
   both policies. `evaluate` reuses M4 and the explicit M5 light policy.
2. `trace_fixture`: constructs M2 state, selects a question, assembles a
   validated response, obtains an actual `customer_reply`, and links that reply
   through `SessionStateStore` before recomputing ranking on the fixed pool.
3. `branch_records`: expands each question branch into claims, assessments,
   retained identities and complete ranking records for inspection.
4. `starter/dialogue.py`, then `starter/response.py`: read the accepted question
   policy and response boundary. Neither receives synthetic cards or targets.

## Inspect the report

Each trace includes:

- `fixture`, `policy`, `catalog`, `candidate_pool`: fixed input and probe settings.
- `before` / `after`: complete M2 state (claims, linked raw turns, unresolved
  turns, pending question), asked attributes, M4 assessments, retained IDs and
  full M5 ranking records, including penalties and separately owned scores.
- `decision`: selected attribute, branch-impact summaries and any empty-pool
  diagnostic. `question_records` expands coverage, mean impact and every branch
  (including indifference) with its claims, assessments and ranking.
- `response`, `response_valid`, `next_decision`, `next_response`,
  `next_response_valid`: validated minimal output before and after the reply.
  Assembly raises on an unexpected invalid response; validity is true only
  after assembly's validation succeeds.
- `simulator_setup`: the explicit synthetic card and scenario. This is trusted
  harness setup, not a card reconstructed from a target record.
- `prior_simulator_reply`: actual simulator reply for the already-asked fixture's
  prior color question, retained as a linked turn in M2 history.
- `simulator_reply`, `boundary_used`, `consumed_reply`, `reply_source`: actual
  simulator text and the text supplied to M2. On turn ten no reply is obtained
  or consumed, and state remains unchanged.
- `target_annotation`: toy target identity and full retained-list rank before
  and after (`null` when absent). These annotations are added after runtime
  calls, not passed to question selection, ranking or response assembly.
- `invalid_response_probe`: deliberately invalid output and caught ValueError;
  this is separate from the valid emitted response.

Match traces by fixture name to check both policies start with identical pools,
intent and ranking. Compare question impact estimates with the actual reply and
resulting ranking rather than treating a positive estimate as guaranteed gain.

## Cases and caveats

The cases cover tied candidates, distinct retrieval scores, simulator
indifference, a prior linked question/reply, an injected unresolved reply,
provisional-only candidates, an empty pool, turn ten and invalid response
validation. M5 uses light penalties (`0.02` inferred, `0.05` other uncertainty,
cap `0.10`) and exact lexicographic comparisons throughout.

`unresolved_reply` deliberately consumes an empty string **instead of** the
actual simulator reply. For branch impact it is labelled
`injected_empty_linked_reply_parser_failure_probe`; for recommend-only it is an
`injected_empty_unlinked_control_probe`. This is an injected parser-failure
exercise, not simulator behavior. Read the actual reply separately.

The synthetic card explicitly prefers blue; its two products are already within
the top ten. Target movement here demonstrates ordering effects, not conversion
or official HitRate/MRR. Preferred replies can change order only after higher
M5 groups tie exactly. Under current M4 they do not add hard requirements, so
eligibility and hard uncertainty normally remain unchanged. Equal branch means
are proxy values, not calibrated probabilities. Raw-feature classification,
token matching and combined simulator replies retain their existing limits.

## User decision and completion evidence

After reviewing the report, record:

```text
Output path: tmp/m6-dialogue.json
Command and successful run:
Fixtures inspected:
Identical initial inputs across policies:
Useful question: estimated impact / actual reply / rank before -> after:
No-effect question: why it abstained:
Indifference and repeat prevention:
Injected unresolved probe: unchanged intent / unresolved link / no repeat:
Provisional, empty, final-turn and caught-invalid paths:
Mismatch or limitation worth investigating:
Decision: keep / change / defer question policy
Reason and any requested change:
```

Does the fixed-pool policy produce an understandable useful ordering change?
Does it abstain when ranking cannot change? Are branch values a useful proxy for
the actual reply? Is more evidence needed before integrating dialogue in M7?
The user owns these conclusions. The recorded decision below completes M6;
M7 work requires the user's next milestone instruction.

## Recorded outcome — 2026-12-05

Report: `tmp/m6-dialogue.json`, containing 18 traces (nine fixtures, two policies).

SHA-256: `56fcf2ccd07a1aa8d8d2a9c3f5bbbee8b39dd42d82af4f5ba91d5f43e3bdde5c`.

The user confirmed execution and supplied the report at its absolute repository
path. The report does not capture the invocation, so the exact command used is
not independently recorded; the reproducible command is given above.

- Both policies start from identical candidate pools, intent and ranking.
- Useful-question and provisional-only cases ask color and consume the official
  blue preference reply, moving the toy target from rank 2 to 1. Recommend-only
  leaves it at rank 2. Both products were already in the top ten.
- Color has mean impact `(2/3, 0, 0)`: blue changes two positions, while red and
  indifference change none. This measures possible ordering change, not success
  probability or guaranteed improvement.
- The no-effect case preserves distinct retrieval scores and asks nothing:
  lower-priority soft preference cannot change the order.
- No preference becomes indifference; prior questions stay linked in history;
  neither attribute is repeated. Injected empty replies preserve prior claims,
  remain explicitly unresolved and retain their question link without repetition.
- Empty pools emit no-match/empty/null with an investigation diagnostic. Final
  turns ask nothing and consume no reply. All ordinary emitted responses pass
  validation; deliberately invalid catalog IDs produce caught errors.
- Recommend-only receives the simulator's generic request for an attribute,
  which the current parser records as unresolved. This is visible experimental
  behavior, not evidence of an invented preference or unexpected exception.

Decision: retain branch-impact question selection provisionally with existing
safeguards; revisit effectiveness after M7 integration. Full retrieval changes,
multi-turn conversion, real catalog coverage, runtime cost, and ranking-policy
interactions remain unmeasured by these toy traces. No public dataset or protected
holdout was used in this experiment.
