# ADR-016: Dialogue branch impact and response boundary

- Status: `Accepted under M6 authorization`
- Date: `2026-12-05`
- Sources: `SDR-007`, `SDR-010`, `SDR-012`, `ADR-015`

## Decision

Build a small deterministic dialogue capability over the retained M4 candidate
pool and M5 ranking. It consumes active claims, previously asked attributes, raw
candidate catalog records, and the turn number. It returns inspectable question
values and the highest-value allowed attribute, or null.

Construct plausible answer values from observed features and details of retained
products, classified using the same simulator-grammar classifier already used
by M2. This is catalog evidence, not a reconstruction of private intent cards:
do not import evaluator code or select its hidden hard/soft constraint slots at
runtime. A branch is a possible answer, not a prediction of the actual reply.
Include an indifference branch. Values are distinct and equally weighted; no
learned probability model is introduced. Coverage means the fraction of retained
products with at least one usable value for the attribute. Require positive
coverage and at least two distinct values. Budget and attributes without useful
extracted values may have no effect and are therefore not asked.

Skip established or already asked attributes. For each remaining attribute,
simulate each preferred-value reply and indifference through M2-compatible claim
replacement, M4 assessment, and M5 ranking on the same candidate pool. Use the
adopted light uncertainty policy explicitly. Compare average impact tuples:
changed top-ten positions first, changed eligibility statuses second, reductions
in uncertain hard assessments third. Ask only when that tuple is positive;
resolve ties by attribute name. These are observable proxy values, not expected
target improvement. Exact rank comparison remains selected.

No candidates means no suitable match and an investigation diagnostic. Turn 10
and no useful question mean recommend only. Preserve provisional recommendations
as plausible candidates. Record already asked attributes from session history
and pending question so unanswered or unresolved questions are not repeated.

Assemble a minimal response from the ordered first ten identities and selected
attribute, with a short generic message. Validate catalog membership, unique IDs,
order preservation, required fields, allowed attribute, and final-turn null
before returning. The baseline emits no usage field because it uses no LLM.
Validation errors raise an explicit error for investigation and rerun.

## Alternatives and limits

A fixed question script ignores measurable rank changes. Entropy alone does not
measure downstream effect. Full retrieval for every hypothetical reply adds cost
and mixes retrieval changes into this bounded capability experiment; defer that
comparison until M7 integration. A catalog branch may not be the answer supplied
by the hidden simulator card. Do not interpret branch averages as calibrated
probabilities. Combined replies and raw-text classification are limited by the
existing deterministic parser; document those limits instead of adding a model.

## Experiment and ownership

Use fixed toy catalog/dialogue states and official simulator replies in a
separate experiment runner to compare recommend-only with the question policy.
Include no preference, previously asked, unresolved reply, provisional-only,
empty pool, and final-turn cases. Record per-branch rank/eligibility changes and
response validity, without claiming official end-to-end metrics. The user runs
the comparison and decides keep/change/defer. M7 owns full agent integration.

## Approval

Accepted under the user's explicit M6 autonomous implementation instruction on
`2026-12-05`. Revisit after the user-run M6 experiment or later dialogue evidence
shows selected questions have little effect, branch mismatch, or excessive cost.

## Experiment outcome and provisional adoption

On `2026-12-05`, the user ran the M6 toy comparison and retained branch-impact
question selection provisionally with the existing safeguards. Keep known/asked
attribute gates, indifference handling, positive-impact selection, final-turn
null, provisional/no-match behavior, and final response validation.

The useful-question and provisional-only fixtures moved the target from rank 2
to 1 after a color reply; the distinct-retrieval-score fixture abstained because
soft preference could not change ordering. Other fixtures exercised no
preference, repeat prevention, unresolved input and validation failure.

Revisit effectiveness after M7 integration. Fixed toy pools, two products, and
one answer transition do not establish official HitRate, conversion, latency,
or full-conversation quality. The report is `tmp/m6-dialogue.json`; the experiment
guide records its digest and detailed limitations.
