# ADR-015: Ranking feature ownership and order

- Status: `Accepted`
- Author: `Codex under M5 authorization`
- Date: `2026-10-20`
- Decision area: M5 ranking baseline
- Related design records: `SDR-006`, `SDR-012`
- Related milestone: `M5 — Ranking baseline`

## Decision question

How should the M5 baseline represent and compare ranking evidence without using
one signal in more than one ranking group?

## Decision

Each retained candidate receives one small ranking record with these separately
owned values:

1. `direct_relevance`: a direct comparison between active required intent and
   catalog evidence. It does not reuse route ranks or route scores and excludes
   soft preferences.
2. `uncertainty_penalty`: the capped sum of penalties for uncertain hard-
   requirement assessments. It remains visible as a separate value but is
   subtracted only from direct relevance.
3. `retrieval_evidence`: the candidate's fused RRF score normalized within the
   fixed retained candidate set. Route scores are not copied into another
   group.
4. `soft_preference`: direct support for active preferred claims. Required and
   indifferent claims do not contribute.
5. `popularity`: catalog `rating_number`, used only after the first three
   comparison groups tie exactly.

Candidates are ordered lexicographically by:

1. `direct_relevance - uncertainty_penalty`;
2. `retrieval_evidence`;
3. `soft_preference`;
4. `popularity`;
5. `parent_asin` ascending for a deterministic final tie.

The uncertainty penalty therefore remains bounded and cannot alter retrieval or
soft-preference scores. A provisional candidate can still outrank a confirmed
candidate when its adjusted direct relevance is higher.

The first implementation exposes the ranking operation over already computed
records. A following task will define the shortest catalog-and-intent feature
calculations consistent with the ownership above.

## Alternatives considered

- Put uncertainty in a separate lexicographic group: rejected because any
  non-zero penalty would dominate all retrieval and soft-preference evidence,
  making its magnitude and cap mostly meaningless.
- Add every signal into one weighted sum: rejected because lower-priority
  evidence could compensate for a meaningful relevance difference, contrary to
  `SDR-006`.
- Use average rating in the popularity tie-breaker: deferred. `rating_number`
  is the direct popularity measure; product-quality priors can be studied only
  after an observed ranking failure justifies another signal.

## Experiment-owned parameters

Per-state uncertainty penalties and the total cap are not selected in this ADR.
The M5 tuning experiment will compare named configurations on identical fixed
candidate sets. It will report MRR, HitRate@10, target movement from fused order,
and sensitivity to small direct-relevance perturbations. The user will retain,
change, or defer the configuration after inspecting that evidence.

No within-group weight is introduced where a group has only one scalar. This
keeps the baseline readable and prevents unsupported tuning degrees of freedom.

## Consequences

- Feature ownership is inspectable and each value has one ranking role.
- Exact higher-priority differences dominate lower groups as selected in
  `SDR-006`.
- Popularity will affect only exact ties and may rarely change order.
- The experiment must preserve raw and adjusted relevance so uncertainty effects
  can be inspected rather than hidden in one opaque score.

## Revisit triggers

Revisit when small relevance perturbations repeatedly produce unstable or
clearly incorrect ordering, when the fixed-candidate experiment shows a named
lower-priority signal should overcome near-equal relevance, or when a missing
feature rather than parameter choice explains a repeated target loss.

## Approval record

Accepted under the user's explicit instruction to proceed to M5 on
`2026-10-20`, using the roadmap's standing authorization for bounded M5
implementation decisions.

## Experiment outcome and provisional adoption

On `2026-12-05`, the user selected `light_uncertainty` provisionally and retained
exact lexicographic comparison. Use inferred penalty `0.02`, unknown/ambiguous/
unresolved penalty `0.05` each, and total cap `0.10` when wiring the ranker into
the agent. The ranker continues to accept an explicit policy; this selection is
the integration choice rather than a change to the comparison experiment.

Across 160 tuning sessions, light uncertainty achieved HitRate@10 `0.25625` and
MRR `0.101647`, versus fusion order `0.15625` and `0.057525`. Moderate penalties
gave identical target ranks, providing no measured reason to prefer their larger
values. Rounding adjusted relevance changed one light-policy top-ten list and
no target ranks. Exact comparison is retained on this evidence.

Revisit the penalty choice and exact comparison after dialogue integration.
These are first-turn tuning results; the protected holdout was not evaluated.
