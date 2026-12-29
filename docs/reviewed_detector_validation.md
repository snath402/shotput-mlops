# Validation against reviewed evidence

Representative, independent labels are needed before treating experimental
non-standing or rule-candidate outputs as validated. The repository currently
contains no labeled non-standing event set suitable for this evaluation. A
single seated recording cannot establish performance across techniques, camera
views, lighting, or athletes.

`shotput_mlops.event_detection_validation.evaluate_event_detection` compares
candidate and reference intervals for one named event and recording. Supply
inclusive zero-based `reviewed_ranges`, `reference_events`, and
`predicted_events`, with `attempt_id`, `event_type`, `frame_count`,
`tolerance_frames`, and `coverage_human_reviewed: true`. Reviewed coverage
must include negative as well as positive frames. The evaluator excludes any
prediction not fully covered, requires references to be covered, and matches
events one-to-one. It reports precision and recall only when their denominators
exist. Tolerance never bridges unreviewed gaps. Specify the same semantic event
for predictions and references: motion in a region is not a contact detector,
and matching motion against contact labels does not validate contact detection.

`shotput_mlops.pose_validation.evaluate_projected_angles` compares per-frame
candidate knee projections with independently reviewed image-plane references.
Supply `attempt_id`, `frame_count`, `side`, `independent_review_confirmed: true`,
and `reviewed_samples` containing a unique `frame`, `reference_deg`, and a
`predicted_deg` number or null. The evaluator reports paired errors and missing
predictions. It does not validate anatomical 3D angles.

To show a comparison on the existing attempt dashboard, save the corresponding
input record under that attempt's processed directory as
`<artifact_stem>_event_validation.json` or `<artifact_stem>_pose_validation.json`
and list its project-relative path in the current pipeline manifest's
`outputs`. The authenticated API computes and returns a summary only; it does
not expose the reviewed inputs. Adding the artifact and registering it in the
manifest are manual. For dashboard use, also include `source_video_sha256`
matching the current manifest and a non-empty `reference_provenance` in the
input. One-attempt statistics describe agreement with supplied
labels, not population-level performance or an official adjudication.
