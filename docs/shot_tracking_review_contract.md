# Shot-position review prototype

The current footage and labels do not support a validated automatic shot detector or
release detector. The dependency list has general OpenCV/MediaPipe tools, but there
is no trained shot-object model, adjudicated object-track dataset, calibrated field
geometry, or representative held-out evaluation. `shotput_mlops.shot_tracking`
therefore implements a deliberately bounded **evidence processor**, not a video
detector: callers supply frame-by-frame shot centers and release annotations that a
person reviewed against the source clip.

## Input and API

The version-1 JSON input is defined in
[`configs/shot_track_review.schema.json`](../configs/shot_track_review.schema.json).
Call `analyze_shot_review(record)` to validate it and return a version-1 result.
Frame indexes are zero-based; coordinates use source-image pixels. A not-visible
observation must have null coordinates. IDs must be pseudonymous, and the contract
does not accept video paths, athlete names, or image data.

Each release record has an outcome (`visible`, `ambiguous`, `not_visible`, or
`not_observed`), optional release/last-contact frame indexes, and provenance.
Release is `available` only for a human-confirmed visible separation frame. A model
candidate or unresolved outcome remains `insufficient_evidence`; a confirmed frame
is not a speed or angle measurement.

An image-space trajectory is `qualified` only with at least three consecutive,
human-confirmed visible positions; checked image dimensions; constant, known frame
rate; and camera motion marked stable or compensated by human confirmation. It reports per-frame image
position, timestamps, pixel displacement, and pixel speed. Any failed gate retains
the supplied positions but sets trajectory status to `insufficient_evidence` with a
reason. Physical position, speed, acceleration, force, and release angle are always
null/unavailable. No acceleration estimate is made from these sparse/noisy points.
Model-origin points are never promoted to qualified measurements.

The output also summarizes the review track: `track_status`, visible frame count,
missing-track intervals, single-track identity status, mean observation confidence,
and whether confidence came from the review record. Missing intervals are explicit;
they are not interpolated into a continuous identity or trajectory.

## Integration boundary

This prototype does not open or modify video and is not called by the standing-throw
pipeline. To test it, pass a small synthetic or manually reviewed record directly to
the API. If a local review tool later persists its input or output, use a distinct
`<attempt-stem>_shot_track_review.json` beneath that attempt's existing
`processed\` directory, list it in the manifest's `outputs`, and retain the current
no-overwrite/runtime-match rules. Keep athlete-specific records local and ignored
by Git. Do not retrofit completed pipeline manifests or imply that synthetic tests
establish tracking accuracy.
