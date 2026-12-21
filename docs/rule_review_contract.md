# Versioned rule evidence review contract

This first phase defines a data contract only. It does not contain shot-put rule
criteria, imported official text, automatic rule findings, or a judging workflow.
Rule criteria must be populated from a verified applicable source and identify
the source name, edition, rule reference, and specification version. Versioned
criteria are snapshots: changing a criterion requires a new specification version.

The Python types in `shotput_mlops.rule_review` are the validation boundary.
`RuleReview` ties an attempt and review state to a rule ID/version, a camera
coverage summary, and (where available) confidence and source-video frame
intervals. Candidate failures require at least one linked `FrameEvidence` item.
An `insufficient_evidence` state is appropriate when visibility or coverage
prevents assessment; `no_issue_observed` describes only what was visible and
does not guarantee that no issue occurred.

`human_adjudication` requires a reviewer ID, timestamp, rationale, decision, and
adjudication ID. A later adjudication can point to the earlier ID it supersedes
so review changes are traceable. This phase exposes the contract metadata through
the authenticated read-only `/api/rule-review/contract` endpoint and dashboard;
it does not load or persist attempt-level rule reviews.

**This is an evidence-review aid, not an official judge decision or competition
result.** Do not represent an automated observation or human adjudication in
this application as official judging.
