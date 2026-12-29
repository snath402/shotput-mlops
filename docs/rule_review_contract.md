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

## Local dashboard artifact

The optional dashboard summary accepts the JSON-serialized output of
`assemble_attempt_review` from `shotput_mlops.attempt_rule_review`. Store it as
`<artifact_stem>_rule_review.json` in the attempt's processed directory and
list its project-relative path in the current pipeline manifest's `outputs`.
The API validates the rule source and adjudication history before returning a
minimal summary. It does not return source-video references or adjudicator
identities. Frame numbers are shown for review; the dashboard does not yet
link to source frames. Generating this artifact and updating the manifest are
not automated, and this workflow does not detect rule-related events.

`detect_exit_timing_candidate` provides one limited automated comparison of
human-reviewed first exit and ground-contact intervals for the 2024 rule
specification. It requires explicit confirmation of the applicable edition,
first contacts, uninterrupted trial, and a shared recording and camera. It
returns insufficient evidence for missing confirmations, overlapping ranges,
or unmatched views. It does not find contacts in footage or determine whether
a trial was interrupted. Its review artifact can be registered using the
procedure above; no automatic manifest registration is implemented.

In the coach queue, the same comparison can be saved for the current reviewed
upload. Enter the first-exit and first-ground-contact ranges and explicitly
confirm the first contacts, uninterrupted trial, and applicable 2024 rule
edition. If any confirmation is missing, the result remains insufficient
evidence. The dashboard links the reviewed intervals to their source frames;
the record stores the reviewer and input confirmations and is tied to the
reviewed video hash. A new review packet is required to revise it. Seated or
para competitions may use different rules; do not confirm the 2024 World
Athletics rule unless it governs the actual event.

The coach queue also offers a separate experimental motion search in a
human-selected image rectangle for a fixed-camera non-standing recording.
The detector finds changed pixels, not contact or a rule violation. It links
the resulting candidate intervals to their first and last source frames for
coach review. Camera movement, lighting, occlusion, other objects, and missed
or unrecorded frames can produce false or missed candidates. No candidates
does not establish compliance. Each search is tied to the current reviewed
video; creating a new packet is required to run a different region.
For new searches, the dashboard also links the frame with the largest fraction
of changed pixels in each candidate interval. This fraction describes image
change in the selected region; it is not confidence that contact occurred.
