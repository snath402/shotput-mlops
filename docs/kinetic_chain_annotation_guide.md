# Human annotation guide: standing power-position shot put

**Version:** 1.1 draft for coach/user review  
**Phase:** Human annotation and dataset preparation  
**Scope:** Frame-level observations from a standing power-position throw

## 1. Purpose and limits

This guide standardizes how reviewers record visible movement events in standing shot-put footage. The labels describe *what can be seen and when*; they are not technique grades, direct measurements of force, or proof of a preferred movement sequence. A human label is a review reference, not ground truth until definitions and reviewer agreement have been checked.

The initial goal is to learn which events are consistently annotatable in the available videos. Do not use these labels to train or report a technique-quality classifier. Pose estimates, angles, speed traces, and model predictions can help navigate a clip, but must not determine a human event label.

The guide is specific to the standing power-position delivery. Do not label a glide, rotational entry, run-up, or movement used to enter the power position as part of this event set. If a clip contains those movements, start only once the standing power position is established.

## 2. What to record before labeling

Create one attempt-level review record with:

| Field | What to record |
|---|---|
| `attempt_id` | Stable, pseudonymous clip/attempt identifier. |
| `athlete_id` | Pseudonymous athlete identifier, if available. |
| `technique` | `standing_power_position` for this guide. |
| `video_path` or video ID | Local clip identity; keep private paths out of shared/public labels. |
| `fps` and frame count | Source media values; note if uncertain. |
| `camera_view` | Side, front, rear, oblique, or unknown; note camera movement. |
| `throwing_hand` | Left, right, or unknown. |
| `throwing_direction` | Direction of the throw in the image (for example, left-to-right); note if unclear. |
| `mirrored` | Yes, no, or unknown when the video may be mirrored. |
| `shot_visible` | Whether the shot can be followed through the delivery. |
| `recording_speed` | Normal speed, slow motion, or unknown; distinguish capture frame rate from playback/export rate when known. |
| `visibility_notes` | Relevant body/shot occlusions, blur, cropping, lighting, or camera motion. |

Use the source clip and decoded frames for annotation. A pose overlay may be opened as a navigation aid, but always check the underlying image.

## 3. Frame, time, side, and boundary conventions

- Use the video's decoded, **zero-based** frame index as the primary reference. Frame 0 is the first decoded frame.
- For constant-frame-rate video, a nominal timestamp is `frame_index / fps`. For variable-frame-rate video, use presentation timestamps when available; do not assume one constant frame duration.
- Record the source frame index, not a slow-motion player timestamp or a screen-recording timestamp. If the delivered file's capture and playback rates differ, describe that in the attempt metadata.
- **Throwing side** means the athlete's throwing-hand side; **block side** means the opposite side. These role names do not change with camera mirroring. Record anatomical left/right only when it is actually known.
- For a point event, choose the earliest frame where its visual cue is distinguishable. Inspect neighboring frames before and after it. Do not pick a frame because a technique model or expected sequence says the event should occur there.
- Do not interpolate through an occlusion, assign arbitrary durations, or force events into a fixed order. Events may overlap or appear simultaneous at the recording's temporal resolution.
- For a visible interval, record its first and last supported frames. If only one boundary is visible, label that boundary and record why the other cannot be established.
- For **release**, choose the first frame with visible separation between shot and throwing hand. Also note the last-contact frame when it is visible. If separation cannot be resolved, use an uncertain review outcome instead of a guessed release frame.

## 4. Event taxonomy and operational definitions

The baseline taxonomy adapts the proposed nine-event set. `_start` and `_end` are separate point labels used to represent interval boundaries in the current event format. They do not imply that movement is continuous between two unobserved frames.

| ID | Event label(s) | Operational definition and frame cue | Important limits |
|---|---|---|---|
| E01 | `power_position_start`, `power_position_end` | **Start:** first frame where the athlete is visibly established in the standing throwing posture. **End:** last frame of that posture, immediately before the first clearly distinguishable throwing-action movement. Feet/stance and shot position can support identification when visible. | It is a posture, not a requirement to be motionless. Small balance adjustments do not automatically end it. Do not label an entry from a glide or turn as a standing power position. |
| E02 | `lower_body_movement_initiation` | Earliest frame with clear lower-body movement that contributes to delivery, such as visible leg extension, hip movement, or lower-body rotation, beyond the established posture's balance adjustments. | Record the visible cue in `note`; do not assume the movement must be knee extension or infer it from a noisy angle trace. |
| E03 | `hip_rotation_onset` | Earliest frame showing a distinguishable change in pelvic orientation relative to its initial power-position orientation, supported by the visible hip/waist region across neighboring frames. | Do not infer pelvic rotation from shoulder motion. If the pelvis is occluded, edge-on, or its orientation is not distinguishable in the view, mark the event uncertain/not visible. |
| E04 | `trunk_rotation_onset` | Earliest frame showing a distinguishable rotation of the trunk relative to the initial posture. Use trunk orientation and its relation to the pelvis where visible. | Rotation may overlap with hip rotation. Record each independently; do not infer efficient transfer, force, or causal order. |
| E05 | `shoulder_rotation_onset` | Earliest frame where the shoulder line visibly changes orientation relative to the initial posture. | Shoulder-line orientation is not shoulder-joint rotation. Do not substitute shoulder translation, arm movement, or a projected angle change caused by camera perspective. |
| E06 | `throwing_arm_extension_start`, `throwing_arm_extension_end` | **Start:** first frame showing clear extension of the throwing arm during delivery. **End:** last supported frame of that extension, usually at or just before release if visible. Check the upper arm, elbow, wrist, and shot relationship in neighboring frames. | A 2D elbow angle is a projected estimate, not a 3D joint angle. If the throwing elbow or wrist is not reliably visible, record the limitation rather than assigning a numerical cue. |
| E07 | `shot_acceleration_start`, `shot_acceleration_end` | **Start:** first frame of a sustained increase in the shot's forward image-space speed during delivery, based on a track across multiple visible frames. **End:** release frame. | This label is conditional on the shot being distinguishable and trackable, a known frame-time base, and sufficiently stable camera/image geometry. A single displacement, pose trace, or visually fast frame is not evidence of acceleration. If these conditions fail, mark not assessable; do not infer physical acceleration or force. |
| E08 | `release` | First frame in which the shot is visibly no longer in contact with the throwing hand. | Use the earliest clear separation frame; previous-frame contact is useful confirmation. If the hand/shot is cropped, occluded, or blurred so separation cannot be resolved, do not guess. |
| E09 | `follow_through_start`, `follow_through_end` | **Start:** first frame after release where the throwing action visibly continues. **End:** last frame before the athlete reaches a stable post-throw position, or the final recorded frame if stabilization is not captured. | Follow-through may include arm/trunk movement, balance adjustment, and foot movement. Do not treat it as a technique grade or require a particular finish. |

### Optional exploratory observations

The following can be recorded in a review sheet when the camera supports them, but should not be required labels in the first baseline pass:

| Event label(s) | Cue | Limitation |
|---|---|---|
| `throwing_foot_contact`, `block_foot_contact` | First visible ground contact after a foot has been airborne or moved into a new placement; note toe/heel/whole-foot if clear. | A foot already planted at clip start has no observable contact event. Shadows and perspective overlap can mimic contact. |
| `throwing_foot_pivot_start/end`, `block_foot_pivot_start/end` | A planted foot visibly rotates about a contact area; mark start and end of the observed continuous pivot. | Do not call translation, lifting, or a perspective change a pivot. Contact must be visible enough to support the cue. |
| `leg_drive_start/end` | Visible sustained lower-limb push/extension that moves the athlete from the set position toward delivery; record observed start/end only. | Do not infer force or label from a knee-angle change alone. |

These are descriptive movement labels, not requirements for valid technique. Review the event set with the coach before collecting them systematically.

## 5. Visibility, outcome, and confidence

Visibility and confidence are different. Visibility describes how much usable visual evidence exists; confidence describes certainty in a particular label and frame.

### 5.1 Review outcome

For each expected event, the review sheet should record one outcome:

- **Visible:** the cue is supported and a frame or interval boundary can be labeled.
- **Ambiguous:** the event may be present, but multiple plausible frames or interpretations remain. Record the candidate frame range and the reason; do not force a single precise frame.
- **Not visible:** the event cannot be assessed because of occlusion, framing, view, blur, or insufficient temporal coverage. State the reason.
- **Not observed:** the relevant portion of the throw is visible and the event did not occur in that recorded portion. Do not use this merely because a clip starts late or a cue is occluded.

When useful, add a visibility detail such as `partially_visible`, `occluded`, `out_of_frame`, or `uncertain`. Do not equate any one visibility detail with low confidence automatically.

### 5.2 Confidence

The current event model stores confidence as a number from 0.0 to 1.0. Use it for confidence in the event label/boundary, **not** confidence that the athlete performed well.

| Confidence | Guidance |
|---|---|
| `0.90–1.00` | Cue and boundary are clear in neighboring frames with no material ambiguity. |
| `0.70–0.89` | Event is likely; minor blur, perspective, or timing uncertainty remains. |
| `0.40–0.69` | Substantial uncertainty; record a candidate range and reason. Prefer an ambiguous outcome to false precision. |
| `<0.40` | Do not create a point event label. Record the event as ambiguous or not visible and explain why. |

If confidence is unavailable, use `null` rather than inventing a value. A partially visible event can still have medium confidence if its boundary is clear; a fully visible athlete can still have an ambiguous boundary.

## 6. Annotation workflow

1. **Check the clip.** Confirm the attempt identity, frame count, frame rate/time base, camera view, throwing hand/direction, recording speed, and whether the shot is visible. Note technical issues before labeling.
2. **Watch once at normal playback.** Identify the broad standing power-position delivery without pose overlays. Note where the clip starts and ends relative to the throw.
3. **Find the power position.** Mark the first established posture and the last supported frame before throwing-action movement. Minor stance adjustments alone are not initiation.
4. **Review the delivery frame by frame.** For each baseline event, record the earliest visible cue independently. Compare neighboring frames to avoid choosing a single-frame artifact.
5. **Track the shot only when possible.** For shot acceleration, check multiple positions and actual frame timing. Account for camera movement or zoom; otherwise mark it not assessable.
6. **Mark release and the last-contact frame.** Prefer visible hand/shot separation over inferred timing from arm motion.
7. **Continue through follow-through.** Stop at stabilization or the recording end; record if the athlete is cut off before stabilization.
8. **Record uncertainty.** Every requested event without a label must have an explicit outcome and reason in the review sheet. Do not enter a guessed placeholder frame.
9. **Quality check.** Confirm indices are in range, side roles match the throwing hand, point events use the first supported frame, intervals have supported endpoints, and overlaps have not been artificially removed.
10. **Preserve provenance.** Save reviewer identity in pseudonymous form, annotation date, guide version, and any adjudication note. Never overwrite a human label with a model prediction.

## 7. Data format and current project contract

The current `EventAnnotation` in `src/shotput_mlops/domain.py` represents one point event with:

| Field | Current meaning |
|---|---|
| `event_name` | Event label, such as `release` or `hip_rotation_onset`. Use the names in this guide consistently. |
| `frame_index` | Non-negative zero-based decoded frame index. |
| `source` | Use `human` for a human annotation. Model estimates are separate and use `model`. |
| `confidence` | Optional numeric value from 0.0 to 1.0. |
| `note` | Short observation, boundary rationale, or visibility limitation. |

Represent interval boundaries as separate point events (for example, `power_position_start` and `power_position_end`). The current event object has no `start_frame`, `end_frame`, `visibility`, or review-outcome fields. Keep visibility/outcome records in a companion review sheet until the project schema is deliberately extended; do not silently add unsupported fields or use a fabricated frame for an unobservable event.

Example event records (illustrative only; frame numbers are not project measurements):

```json
{
  "attempt_id": "example_attempt",
  "video_path": "data/athletes/example/standing_power_position/raw/example_attempt.mp4",
  "protocol": "standing_power_position",
  "events": [
    {
      "event_name": "power_position_start",
      "frame_index": 20,
      "source": "human",
      "confidence": 0.92,
      "note": "Standing posture established; shot and stance visible."
    },
    {
      "event_name": "hip_rotation_onset",
      "frame_index": 47,
      "source": "human",
      "confidence": 0.68,
      "note": "Candidate onset; pelvis partly occluded, see review sheet."
    },
    {
      "event_name": "release",
      "frame_index": 85,
      "source": "human",
      "confidence": 0.96,
      "note": "First visible shot-hand separation; frame 84 still in contact."
    }
  ]
}
```

Suggested companion review-sheet columns:

| `attempt_id` | `event_name` | `outcome` | `candidate_start_frame` | `candidate_end_frame` | `visibility` | `confidence` | `reason_or_note` |
|---|---|---|---:|---:|---|---:|---|
| `example_attempt` | `hip_rotation_onset` | `ambiguous` | 46 | 48 | `partially_visible` | 0.68 | Pelvis partly occluded; onset could be any of these frames. |
| `example_attempt` | `shot_acceleration_start` | `not_visible` |  |  | `out_of_frame` |  | Shot leaves image before a trackable trajectory is established. |

Metadata and event labels should remain pseudonymous. Do not put athlete names, public URLs, or unrelated personal information in shared annotation files.

## 8. Independent review and disagreement

Before labeling the full current video set, have the coach/user review the event definitions and confirm which events are observable in the available camera views. Then double-annotate a representative subset independently, without showing one reviewer the other's labels.

Compare:

- Whether reviewers selected the same event label.
- Frame difference for matching point events.
- Start- and end-boundary differences for intervals.
- Agreement on visible/ambiguous/not-visible/not-observed outcomes.
- Whether disagreement is concentrated in an event type, view, occlusion, or frame rate.

Choose any acceptable frame tolerance based on the actual source frame rate and event. Do not select a tolerance after looking only to make agreement appear high. For disagreement, revisit the event definition and adjacent video frames; adjudicate only when evidence supports a decision. Otherwise retain an ambiguous/not-visible outcome and document the reason. Preserve original independent labels as well as any adjudicated label.

## 9. Interpretation and limits

Human annotations may support later analysis of the timing of visible lower-body movement, pelvis/trunk/shoulder orientation changes, arm extension, shot release, and follow-through. They do not establish:

- Ground reaction forces, joint torques, muscle activation, or energy transfer.
- Three-dimensional joint angles or rotations from a single uncalibrated view.
- That one event caused another or that a specific sequence is technically optimal.
- Shot velocity/acceleration in physical units unless the shot is tracked with calibrated geometry and real timing.
- Technique quality or athlete ranking.

Keep observations separate from interpretations. For example:

- **Observation:** “The shoulder line visibly changes orientation before the release frame.”
- **Qualified interpretation:** “This may indicate upper-body rotation during the final delivery in this view.”
- **Unsupported from ordinary video alone:** “The shoulder timing produced greater force.”

Camera angle, perspective, mirroring, frame rate, motion blur, cropping, lighting, shot visibility, and pose-estimation errors all constrain what can be concluded. Use an explicit insufficient-evidence outcome rather than filling gaps with expected technique.

## 10. First-pass exit criteria

The guide is ready to support the next labeling task when the coach/user has reviewed the definitions and the pilot review has established:

1. Which baseline events are actually labelable in each available view.
2. How often events are ambiguous, not visible, or not observed, and why.
3. Whether independent reviewers can apply the operational cues consistently.
4. Which event definitions need revision before labels are used for model evaluation.

Only after these checks should phase events be annotated across all usable standing throws. The first model target should be chosen from events with clear visual definitions and measured annotation agreement, not from the most ambitious item in the taxonomy.
