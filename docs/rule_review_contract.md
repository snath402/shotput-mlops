# Versioned rule evidence review contract

This contract records one outcome per independently assessed rule check. The
outcome describes only the available evidence; it is not an official decision.
The four outcomes are:

- `no_issue_observed`: sufficient evidence was reviewed and no issue was
  observed for this check. It is not a guarantee that no issue occurred.
- `review_required`: evidence warrants human review, without declaring a breach.
  This outcome requires a linked rule source name, edition, rule reference,
  specification version, and at least one source-video frame interval.
- `insufficient_evidence`: a required view, record, landmark, or other evidence
  is missing or inadequate to assess this check.
- `not_applicable`: the confirmed competition rules exclude this check. A
  non-empty reason is mandatory.

Use the competition record to select the applicable governing body, effective
rules and amendments, event, category, class where applicable, and approved
exceptions. Rule criteria must come from a verified applicable source and be
identified by source name, edition, rule reference, and specification version.
Versioned criteria are snapshots: changing a criterion requires a new
specification version. This contract does not populate example rule criteria,
detect rule issues automatically, or infer athlete classification or
competition rules.

Each `RuleReview` retains the attempt and check identifiers, rule identifier
and version, camera-coverage summary, optional confidence, and any linked
`FrameEvidence`. Frame evidence preserves its source-video reference, camera
identifier, frame interval, description, camera coverage, and optional
confidence. `review_required` cannot be recorded without both source rule/version
provenance and frame evidence.

Human adjudication is independent of the per-check outcome. The
`adjudication_status` field records `not_requested`, `pending`, or `completed`;
a completed adjudication requires a separate traceable record with its own
identifier, reviewer, timestamp, decision, rationale, and optional superseded
record identifier. An adjudication never replaces or rewrites the observed
outcome. `official_result`, when present, is a separate externally supplied
result field and is never inferred from the outcome or adjudication.

**This is an evidence-review aid, not an official judge decision or competition
result.** Neither a per-check outcome nor a human adjudication recorded here may
be represented as official judging.

In the contract payload, `outcomes` is canonical; the existing `statuses` key
mirrors those same four values for current display consumers. It does not include
adjudication states.
