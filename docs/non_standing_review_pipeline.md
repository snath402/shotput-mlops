# Non-standing review pipeline

`scripts/run_technique_review_pipeline.py` provides a separate, local pipeline
for explicitly selected step/shuffle, glide, rotational, and seated protocols.
It validates the protocol against the technique registry and the annotation
record against the human-reviewed technique-event contract, then writes a
review-only JSON packet under that attempt's `processed` folder.

The local dashboard also provides this workflow in the coach review queue.
After confirming the camera view for a non-standing upload, the coach confirms
the registered protocol and context, enters phase coverage and any reviewed
events, and supplies seated setup/holding-bar evidence when applicable. The
dashboard validates the same contract and saves the packet beside the attempt's
other processed files; the latest packet is available from the review queue.
The queue includes an exact-frame preview with previous/next controls and a frame
scrubber. Select a frame there, then apply it to a phase or event start/end bound
in the annotation form.
Unknown phases can be left unrecorded. This workflow does not run automatic
technique measurements or replace review against the source video.

The evidence packet is an intake and review workflow, not a technique-analysis model.
It does not estimate technique, infer missing events, calculate
biomechanics, score technique, or make competition/rules decisions. Suggested
phase labels are annotation starters only; they are not required or validated
event sequences. The standing measurement workflow remains separate.

The packet also includes a reviewed timing summary for consecutive events.
When both event ranges are visible and non-overlapping, it gives the minimum
and maximum separation in frames and seconds calculated using the video's
nominal FPS. Overlapping or ambiguous ranges produce insufficient evidence.
These bounds describe the reviewer-marked ranges, not automatically detected
events; nominal FPS does not establish accurate timing for variable-frame-rate
video. The coach review queue displays this summary without assigning a score.

After creating a packet in the coach queue, **Extract experimental pose
candidates** runs the existing 2D pose tracker over the reviewed clip. The
result is tied to the packet and video hash. The dashboard shows only how many
frames had a candidate and the range of image-plane knee-angle candidates when
at least five frames meet the visibility threshold; the local CSV is not
exposed by the chart gallery. The ranges are raw 2D projections, affected by
camera view, occlusion and tracker error; they are not anatomical 3D angles.
New pose outputs include a hash of the candidate CSV, the frames of the
smallest and largest projected angles, and the longest uninterrupted run of
visibility-qualified candidates. The coach queue links the extreme frames
for visual inspection; the longest run is a coverage indicator, not evidence
of anatomical accuracy. Older summaries remain viewable and can be upgraded
without replacing their original files. Their extreme-frame links are withheld
unless the candidate CSV is tied to a verified summary.
The tracker covers the entire clip; it does not separate individual throws
from preparation, recovery, or other motion. Extrema therefore describe the
whole recording and must not be assumed to belong to one throw.
Pose detections are unvalidated for these techniques and do not establish
anatomical accuracy, event timing, performance, or a score. The pose model
must already be installed. To repeat a run, create a new review packet;
historical candidate files are not overwritten.

## Input layout

For each attempt:

```text
data/athletes/<athlete>/<session>/<attempt>/
  raw/<video-file>
  annotations/<config-name>.json
  processed/                         # created by the pipeline
```

The config contains an explicit `protocol_id`, `context`, and
`confirmation_provenance`; technique and context are never inferred from video.
Its `evidence` object follows
[`technique_event_evidence.schema.yaml`](../configs/technique_event_evidence.schema.yaml).
The evidence `attempt_id` and `context` must agree with the config, its approach
must agree with the selected protocol family, and its frame count must match
the video. Seated protocols also require setup and holding-bar evidence. The
with-bar and without-bar variants must agree with the recorded bar presence.

## Initialize and review a config

The initializer finds exactly one video with the same filename stem in the
attempt's `raw` folder by default. If a legacy config already uses that stem,
keep it unchanged, choose a distinct config filename, and supply the clip with
`--source-video`; the source must still be inside the same attempt's `raw`
folder. Protocol, context, provenance, approach source, reviewer, camera ID,
and camera view must be supplied explicitly; the initializer does not infer
them. For example:

```powershell
.\.venv\Scripts\python.exe .\scripts\run_technique_review_pipeline.py `
  --initialize `
  --config .\data\athletes\athlete_001\session_001\glide\annotations\throw.json `
  --protocol-id full_glide `
  --context training `
  --confirmation-provenance coach_confirmed `
  --approach-source coach_confirmed `
  --reviewer-id reviewer-001 `
  --camera-id camera-1 `
  --camera-view side
```

The initializer records media properties and explicit selections, but leaves
throwing hand, recovery, phase coverage, events, and landmarks unknown or empty
for human review. For seated attempts, it leaves seated setup and holding-bar
evidence null; enter reviewed values before running the pipeline. The selected
with-bar/without-bar protocol must agree with the reviewed bar-presence value.
The initializer never labels an event absent merely because its annotation
array is empty.

Example config shape (replace identifiers and evidence with reviewed values):

```json
{
  "schema_version": 1,
  "attempt_id": "attempt-001",
  "protocol_id": "full_glide",
  "context": "training",
  "confirmation_provenance": "coach_confirmed",
  "video_path": "data/athletes/athlete_001/session_001/glide/raw/throw.mp4",
  "evidence": {
    "attempt_id": "attempt-001",
    "reviewer_id": "reviewer-001",
    "context": "training",
    "approach": "linear_glide",
    "approach_source": "coach_confirmed",
    "variant": "full glide",
    "throwing_hand": "right",
    "recovery": "unknown",
    "camera": {
      "camera_id": "camera-1",
      "view": "side",
      "fps": 30.0
    },
    "frame_count": 120,
    "visible_phase_coverage": [],
    "events": [],
    "seated_setup": null,
    "holding_bar": null,
    "landmarks": []
  }
}
```

All event/coverage ranges are inclusive frame indices. Missing coverage remains
`unrecorded`; it is not treated as an absent movement or event. Ambiguous and
not-visible annotations must retain their explanatory note as required by the
evidence schema.

## Run

From the repository root, use the project's environment:

```powershell
.\.venv\Scripts\python.exe .\scripts\run_technique_review_pipeline.py --config .\data\athletes\athlete_001\session_001\glide\annotations\throw.json
```

The source video must be in the same attempt's `raw` folder. The output is
`processed/<video-stem>_technique_review.json`; an existing output is never
overwritten. After editing human annotations, use `--run-id` to create a
separately named packet, for example:

```powershell
.\.venv\Scripts\python.exe .\scripts\run_technique_review_pipeline.py `
  --config .\data\athletes\athlete_001\session_001\glide\annotations\throw.json `
  --run-id coach-review-1
```

The packet records the video hash and media properties, explicit protocol and
provenance, human annotations, unrecorded suggested phases, and known
limitations. Review packets contain attempt-specific information and must
remain local; do not commit them or publicly share them.

The output does not establish accuracy or validation for any variation. A
future measurement pipeline requires reviewed phase definitions, representative
clips, and independent reference data for each family/protocol before derived
measurements or performance claims are enabled.
