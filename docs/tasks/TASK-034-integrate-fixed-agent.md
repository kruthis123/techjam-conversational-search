# TASK-034: Execute the fixed pipeline through Agent

- Status: `Verified`
- Owner: `implementer`
- Related accepted ADRs: `ADR-017`, `ADR-009`, `ADR-010`, `ADR-011`, `ADR-015`, `ADR-016`

## Goal and interface

Make the official Agent reset/respond interface execute the accepted M1–M6
pipeline and expose label-free diagnostic evidence for each turn.

Inputs: catalog_path at initialization; session_id/profile at reset; official
message, turn and top_k=10 at respond. Output: validated M6 response and a public
per-session diagnostic history (document its attribute name).

## Allowed files

`starter/agent.py`, `tests/test_agent.py`, this task and task fields in
`docs/PROJECT_STATE.md`. Do not modify evaluator code or other capabilities.

## Non-goals

New retrieval/ranking/dialogue algorithms, personalization, fallback/retries,
parser changes, real tuning experiment, holdout, and runner implementation.

## Acceptance criteria

- Given reset then a message, when respond executes, then M2–M6 execute in the
  accepted order with route depth 100, SVD-256, cutoff 300, light uncertainty and
  exact comparison; final output preserves rank and the structured question.
- Given a linked answer, indifference or override, when the next turn executes,
  then updated intent rebuilds query/search state and unrelated claims survive.
- Given interleaved sessions and reset, when processed, then state/diagnostics
  are isolated and reset clears only the selected session; profile cannot change
  outputs and no label/scenario/card is accepted by the runtime interface.
- Given a successful turn, when inspected, then stage candidates/evidence,
  query, ranking, question, output and timings are recorded; three identical
  claim/top-ten turns set a diagnostic stagnation flag without changing strategy.
- Given a capability error, when raised, then completed stage evidence plus
  failing stage/type/message are recorded and the original error propagates.
- Given empty/provisional/final-turn cases, when integrated, then M6 response
  behavior and validation remain intact; unresolved input is visible.

## Verification

Use tiny catalog files and fake retrievers, with actual intent, fusion,
eligibility, ranking, question and response components. Include a label-free
official-evaluator synthetic scenario smoke check where practical.

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest tests.test_agent -v
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest discover
```

## Assumptions and approval

Official top_k is fixed to ten. Fixed catalog has numeric rating counts and
supported feature/detail shapes. Approved by the user's autonomous M7 request
on `2026-12-05`. Deterministic tests are permitted; the catalog experiment is
user-owned.

## Implementation evidence

Implemented for review on `2026-12-05`; status remains Approved and acceptance
review is pending. Public evidence is `Agent.diagnostics[session_id]`, a list of
plain turn dictionaries. `reset` replaces only that session's state/history.
Route names remain `lexical`, `facet`, `svd_256`, matching M3–M6. Timings are
seconds from `perf_counter` and include stage computation and diagnostic
serialization overhead; they are not isolated algorithm benchmarks.

| Acceptance criterion | Evidence |
| --- | --- |
| Fixed M2–M6 order and settings, ranked response/question | `test_fixed_pipeline_evidence_and_configuration`: actual downstream components; ordered stage evidence, route depth 100, dense dimensions 256, cutoff 300, explicit light uncertainty, ranked IDs and pending structured question. Coordinator calls the existing exact comparator without rounding. |
| Linked answer, indifference, override and fresh search | `test_linked_answer_indifference_and_override_rebuild_search` checks query changes, unrelated category preservation and blue-answer rank movement. `test_new_route_results_replace_prior_candidates` proves prior candidates are not reused. |
| Session/reset isolation, profile ignored, runtime boundary | `test_session_reset_isolation_and_profile_ignored` checks interleaved sessions, selected reset, profile-independent output and one index initialization. `test_official_interface_requires_reset_and_rejects_label_arguments` checks reset and rejects label/scenario/card keyword inputs. Inspection: runtime imports only standard library and `starter` capabilities, with no evaluator/label access. |
| Complete successful-turn evidence and diagnostic-only stagnation | `test_fixed_pipeline_evidence_and_configuration` checks claims, query, route/fused/cutoff evidence, assessments, ranking, question, output and nonnegative stage timings; diagnostics are JSON serializable. `test_unresolved_and_stagnation_are_diagnostic_only` checks flag sequence false/false/true/true while every route still searches on every turn. |
| Failures retain evidence and rethrow | `test_failure_records_completed_evidence_and_rethrows_same_error` checks route failure stage/type/message, previous route/query evidence, failing-stage timing and exception identity. `test_response_validation_failure_propagates_with_question_evidence` checks the actual assembly/validation boundary, ranking/question evidence and no pending-question update on failure. |
| Empty/provisional/final-turn and unresolved behavior | `test_empty_provisional_excluded_and_final_turn` checks light unknown penalty, provisional recommendations, budget contradiction exclusions, empty-pool diagnostic and turn-ten null. Unresolved/stagnation test checks unresolved visibility and preserved intent. |

Exact verification commands executed successfully:

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest tests.test_agent -v
# Ran 10 tests in 0.012s — OK
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest discover
# Ran 159 tests in 2.483s — OK
```

`test_official_evaluator_synthetic_scenarios_smoke` runs the unchanged official
evaluator against four synthetic samples (Buying, Browsing, Intent Override,
Boundary) on the two-product catalog. All four hit; every runtime turn has
output and no diagnostic error, so evaluator exception substitution cannot
hide a technical failure. Synthetic labels exist only in the test/evaluator;
the Agent receives official inputs. This is contract/integration evidence,
not a quality estimate.

Only retriever constructors/search are faked in these tiny integration tests;
catalog loading, intent/state, fusion, assessment/partition, ranking, question
selection and response validation execute normally (apart from explicit fault
injection tests). No real tuning or holdout experiment ran. Real-index
initialization cost, integrated catalog-scale latency/memory and recommendation
quality remain unverified until the user-owned M7 experiment. No runner or
other capability was changed.

## Review findings and resolution

Independent review found no actionable findings and evidence for all six
criteria; reviewer passed ten integration and 65 focused component tests.
Primary verification also passed all ten integration tests. Full suite passed
159 tests. Catalog-scale evaluation remains user-owned.
