# ADR-017: Integrated fixed agent and diagnostic ownership

- Status: `Accepted under M7 authorization`
- Date: `2026-12-05`
- Sources: `SDR-009`, `SDR-011`, `SDR-012`, `ADR-009` through `ADR-016`

## Decision

Replace the weak starter Agent with a short coordinator using the accepted
components. Load the raw catalog and initialize BM25, facet and SVD-256 once.
Reset creates empty M2 state and per-session diagnostics; profile is ignored.
Each respond call receives and parses the message through M2, rebuilds the query,
runs every route at depth 100, fuses with RRF, applies cutoff 300, assesses and
partitions eligibility, ranks with light uncertainty and exact comparison,
selects the M6 question, assembles/validates the response, and records its pending
question. No search outputs from an earlier turn influence a later search.

Store one plain diagnostic dictionary per turn under its session ID: message,
active claims and unresolved status, query, route hits, full fused IDs, cutoff
IDs, eligibility assessments and exclusions, ranking records, question evidence,
final top ten, stage timings and any error. This is observable evidence, not
conversational truth or a runtime target-dependent decision. Reset clears it.
Three consecutive turns with identical active claims and ordered top ten set a
stagnation flag only. Exact equality is the small initial diagnostic proxy for
the design's same/nearly-identical condition. No runtime strategy changes occur.

Technical errors record stage, exception type/message and completed stage
evidence, then raise. There is no automatic recovery. Unresolved interpretation
preserves prior intent under M2 and is visible for investigation. The official
evaluator catches exceptions; the M7 report must separately mark any such run
invalid for acceptance rather than interpreting a silently substituted response
as successful execution.

## Evaluation boundary

A separate runner loads only the prepared canonical tuning file and split
manifest using ADR-014 validation. It invokes the unchanged official evaluate
function, one sample at a time with the same Agent/index instance per run, and
attaches sample labels and target-stage observations only after evaluation.
Labels, scenario and simulator cards never enter runtime Agent inputs beyond
the official message/profile contract.

Record official aggregate and scenario metrics with raw counts, per-session
results, post-hoc stage target presence, per-turn latency, initialization/run
time, process peak RSS with platform units, technical failures, unresolved
turns, stagnation and question effects. Stage attribution identifies observable
loss boundaries; it must not claim to prove intent or question-policy root
causes. Keep pre-override target recommendations distinct from conversion.

The user-run command repeats the fixed run twice by default to check outcomes
and deterministic behavioral traces. Timing, peak RSS and random evaluator
session IDs are excluded from repeatability comparisons. Record input hashes,
split identity, fixed configuration, environment, source hashes and command.
Do not read the protected holdout or automatically tune prior choices.

## Alternatives and limits

A new simulator loop risks changing evaluation semantics; reuse official
evaluation. Runtime target-aware diagnostics would leak labels; attach target
observations afterward. A framework or event bus adds no value to this fixed
pipeline; use explicit sequential calls and dictionaries. Per-process RSS is a
high-water mark, not exact per-session memory. No timeout enforcement is added
to this local learning runner; report measured latency and this limitation.
Branch evaluation may be expensive with many raw catalog values; measure it in
the experiment before optimizing or changing question policy.

## Experiment and approval

M7 tests use tiny catalogs and deterministic fake retrievers at the expensive
model boundary. The user runs the real tuning experiment. Acceptance requires
zero technical/contract failures, no retained confirmed contradictions, reset
isolation and reproducible behavioral results; quality and latency findings are
inspected before keep/change/defer. Revisit M4 cutoff, M5 ranking and M6 question
effectiveness using the integrated evidence, not automatic parameter selection.

Accepted under the user's autonomous M7 instruction on `2026-12-05`.
