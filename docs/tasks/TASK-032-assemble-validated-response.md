# TASK-032: Assemble a validated minimal response

- Status: `Verified`
- Owner: `implementer`
- Related accepted ADRs: `ADR-016`, `ADR-015`

## Goal and interface

Assemble a contract-valid response from ordered RankingRecord values,
DialogueDecision, catalog and turn. Output: message, ask_attribute and first ten
recommendations. Provide a small validation function that raises ValueError with
an investigation message for invalid output rather than silently correcting it.

## Allowed files

`starter/response.py`, `tests/test_response.py`, this task, task-related fields
in `docs/PROJECT_STATE.md`.

## Non-goals

Agent/reset integration, LLM generation, product claims, usage reporting,
reranking, silently dropping invalid IDs, and milestone comparison execution.

## Acceptance criteria

- Given ranked records, when assembled, then the first ten IDs are emitted in
  exactly the supplied order; invalid or duplicate emitted IDs cause an explicit
  error rather than silent repair.
- Given a dialogue decision, when assembled, then the selected allowed attribute
  is preserved; turn ten requires null and invalid attributes cause an error.
- Given an empty ranked list, when assembled, then a no-suitable-match string,
  empty recommendations and null attribute are returned for investigation.
- Given a provisional-only ranked list, when assembled, then it is emitted as
  plausible recommendations without fabricated product explanations.
- Given malformed required fields, unexpected fields, invalid recommendation
  shape or reordered IDs, when validated, then a clear ValueError is raised.

## Tests and verification

Normal recommend-and-ask, top-ten truncation/order, final turn, empty and
provisional lists, invalid attribute/ID/duplicates, required fields and order.

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest tests.test_response -v
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m unittest discover
```

## Approval and assumptions

Approved under the user's autonomous M6 instruction on `2026-12-05`. Response
validation covers the emitted baseline shape; no LLM usage field is generated.

## Implementation evidence

Implemented for review on `2026-12-05`; status remains Approved pending review.

Changed files: `starter/response.py`, `tests/test_response.py`, this task, and
task-related fields in `docs/PROJECT_STATE.md`. Prior writes were preserved.

Acceptance evidence:

1. `test_first_ten_preserve_order_decision_and_inputs` checks exact first-ten
   order, minimal emitted fields, selected attribute and unchanged inputs.
   `test_invalid_emitted_ids_duplicates_and_attributes_raise` verifies missing
   catalog IDs and duplicate emitted IDs raise ValueError without repair;
   records outside the emitted first ten do not affect validation.
2. The normal-response test checks preservation of the selected attribute.
   The invalid-input test checks an unsupported attribute. The final-turn test
   checks successful null output and an explicit error for a non-null decision
   rather than silently replacing it.
3. `test_empty_pool_returns_no_match_and_null` checks the no-suitable-match
   string, empty recommendations and null attribute, even with a supplied
   non-null decision. This is the task's specified empty-pool behavior.
4. `test_provisional_only_ranking_is_emitted_as_possible_options` builds an
   all-provisional M4 pool and M5 light-policy ranking, then verifies both
   identities are emitted with only a generic possible-options message.
5. `test_validator_rejects_malformed_baseline_shape_and_changed_order` checks
   missing required fields, non-string message, unexpected usage, malformed
   attributes/items/list shapes, extra recommendation fields, reordered IDs,
   dropped IDs and more than ten items. Each fails with an investigation/rerun
   ValueError. Validation checks only the baseline shape: no usage or scores.

Verification (exact commands in Tests and verification above):

- Focused `tests.test_response`: **6 tests passed**.
- Full `unittest discover`: **142 tests passed**.
- `git diff --check`: **passed**.

Residual scope: validation assumes the typed ranked records, decision, catalog
and turn supplied by upstream capabilities. It validates emitted output rather
than all upstream objects or records after position ten. No Agent integration,
LLM generation, product explanation, dependency or experiment execution was
added. Independent review remains pending.

## Review findings and resolution

Independent review found no actionable findings and evidence for all five
criteria. Primary focused verification passed six tests; full implementation
verification passed 142 tests.
