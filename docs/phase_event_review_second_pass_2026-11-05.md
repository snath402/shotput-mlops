# Phase-event review: second-pass assessment

**Review date:** 2026-11-05  
**Scope:** All five standing-throw attempts currently listed in the phase-event review CSV  
**Purpose:** Read-only consistency review against the kinetic-chain annotation guide, exported frame indexes/images, pose-reliability audit, and per-video insights.

> This is a provisional assistant review, not coach adjudication, ground truth, a technique assessment, or a measurement of annotation accuracy. No CSV, index, image, report, or annotation was changed.

## Reviewer execution and evidence scope

The workspace **Phase Event Reviewer** custom agent was not available to invoke as a separate process from this chat. Its read-only instructions were applied directly for this review; this report should not be represented as an independently generated agent result.

Reviewed:

- The full 65-row `phase_event_review.csv` (13 event records for each of five attempts), the version 1.1 annotation guide, the reliability audit, and the five-attempt video insights.
- All five per-attempt `index.csv` files and the event-range image exports. The indexes each contain 13 event rows; all indexed image paths exist. Exported candidate-range image totals match the ranges: **149, 83, 107, 89, and 221 images**, respectively (**649 total**).
- Contact sheets containing the start/end images for each candidate range (89 event-range endpoints in total; duplicate source frames are possible where events overlap), plus selected neighboring source-video frames for boundary checks.

The 649 exported images were **not** individually inspected one by one, and the complete clips were not watched at normal playback. Endpoints and selected context frames are useful for triage but cannot establish every temporal boundary. “Consistent” below means provisionally consistent with the guide and the available evidence, not confirmed.

| Athlete / attempt | Release frame | Review-frame index |
|---|---:|---|
| athlete_001 / `throw_001` | 407 | [index.csv](../data/athletes/athlete_001/session_001/standing_power_position/processed/throw_001_phase_event_review/index.csv) |
| athlete_001 / `throw_002` | 283 | [index.csv](../data/athletes/athlete_001/session_001/standing_power_position/processed/throw_002_phase_event_review/index.csv) |
| athlete_002 / `throw_001` | 192 | [index.csv](../data/athletes/athlete_002/session_001/standing_power_position/processed/throw_001_phase_event_review/index.csv) |
| athlete_003 / `shivams_standing_throw` | 89 | [index.csv](../data/athletes/athlete_003/session_001/standing_power_position/processed/shivams_standing_throw_phase_event_review/index.csv) |
| athlete_003 / `shivams_standing_throw_2` | 645 | [index.csv](../data/athletes/athlete_003/session_001/standing_power_position/processed/shivams_standing_throw_2_phase_event_review/index.csv) |

## Overall findings

1. **The export/index plumbing is consistent.** All five attempt indexes match their 13 CSV records, and every listed frame path exists. A CSV row without candidate frames (for example, shot-acceleration start) is correctly represented in the index with no image path.
2. **The confirmed release records are the strongest labels.** The five existing release frames are 407, 283, 192, 89, and 645. Neighboring contact evidence is documented for 406, 282, 191, and 644 where recorded. Preserve these existing human labels; do not treat them as confirmation of other events.
3. **All five shot-acceleration starts are unassessable in the current evidence.** The shot is not trackable across a sufficient sequence of pre-release frames. Retain the no-range outcomes; do not infer acceleration from arm motion, pose, or movement proxies.
4. **Rotation onsets are the most view-sensitive events.** Rear/oblique views and occlusion make pelvis, trunk, and shoulder orientation difficult to distinguish from translation, flexion, or perspective. Existing ambiguous/not-visible outcomes are often more defensible than a precise onset.
5. **Several event boundaries share or overlap candidate ranges.** In particular, power-position end and lower-body initiation overlap in multiple attempts. That can happen at the recording’s frame resolution, but each event should be justified by its own guide cue rather than copied from an assumed sequence.
6. **Some records have a provenance/representation issue to review later.** The rows for `throwing_arm_extension_end` and `shot_acceleration_end` often inherit the release frame and are marked `existing_human_confirmed`. The release is human-confirmed; the report does not establish that these separate event labels were independently annotated. Keep this distinction explicit in future review metadata.
7. **Clip boundaries need explicit censoring.** Frame 0 is not a confirmed power-position start when the clip opens mid-posture. Likewise, a video ending or the athlete leaving the camera view is not evidence that stabilization occurred.

## Attempt-by-attempt review

Assessment terms: **Consistent** = provisionally supported by the reviewed images and guide; **Revisit** = inspect a narrower boundary or clarify representation; **Insufficient evidence** = retain uncertainty/not-assessable; **Provenance check** = underlying frame may be valid, but the source/status does not independently establish that event.

### athlete_001 / `throw_001`

Rear-oblique-looking view is not recorded as confirmed. Whole-body pose is continuous in the reviewed window, but arm visibility is partial, hip-axis quality varies, and the reliability audit says shot acceleration is not assessable.

| Event | CSV candidate | Assessment | Review notes / next check |
|---|---:|---|---|
| `power_position_start` | 303–313 | **Revisit** | Frames 285, 290, 295, and 299 already show an established-looking set posture. The current range may begin late. Review earlier setup footage through 313 to locate the first established posture after any reset; do not select a replacement frame from these samples alone. |
| `power_position_end` | 344–350 | **Revisit boundary** | Frame 343 looks set; the 344–350 samples show lowering/forward movement. Narrow the last supported set frame in source playback around 341–351. |
| `lower_body_movement_initiation` | 344–350 | **Revisit boundary** | Broad lower-body movement is visible in this transition. It overlaps the posture-end candidate; check its own first clear movement cue rather than assuming both labels share an exact boundary. |
| `hip_rotation_onset` | 350–381 | **Insufficient evidence** | The rear-oblique projection does not isolate pelvic orientation from translation. Keep ambiguous; do not infer hip rotation from the proxy signal. |
| `trunk_rotation_onset` | 350–370 | **Insufficient evidence** | Trunk movement is visible, but rotation versus forward flexion is not resolved by the selected frames. Retain ambiguous unless source playback supplies a distinct cue. |
| `shoulder_rotation_onset` | 350–381 | **Insufficient evidence** | The shoulder line is partly obscured from behind. A precise onset is not supported; retain ambiguous. |
| `throwing_arm_extension_start` | 401–406 | **Revisit** | The arm remains bent in earlier samples and is substantially extended by frame 406. Inspect 401–407 in playback to identify the first frame supported by the visual arm cue; avoid relying on projected elbow angles. |
| `throwing_arm_extension_end` | 407 | **Provenance check** | Frame 407 is the confirmed release frame, but the row appears to reuse that release label for extension end. Confirm the extension-end event separately or preserve the relationship as derived rather than independently confirmed. |
| `shot_acceleration_start` | No range | **Consistent: unassessable** | The shot is not trackable across multiple pre-release frames. Keep no candidate frame/range. |
| `shot_acceleration_end` | 407 | **Provenance check** | Release at 407 can define the end *if* an acceleration interval has been established; the start is not assessable here. Make clear this row documents the release boundary only and is not evidence of an acceleration interval. |
| `release` | 407 | **Consistent with existing human label** | The selected image shows shot/hand separation and the annotation records contact at 406. Preserve the existing label. |
| `follow_through_start` | 408 | **Consistent, provisional** | The first post-release frame shows the throwing action continuing. Keep as a candidate pending source-video confirmation. |
| `follow_through_end` | 442–470 | **Revisit / likely view-censored** | Frame 470 still shows active recovery. At 480 the athlete is partly out of frame, by 500 mostly cropped, and frame 525 no longer shows the athlete. Stabilization is not demonstrated at 470; inspect approximately 471–485 if useful, otherwise record that the end is censored by the view rather than implying a stable boundary. |

**Priority:** earlier set start; independent posture-end and lower-body-onset checks; arm-extension onset; follow-through censoring.

### athlete_001 / `throw_002`

The release-window pose is continuous, but throwing-elbow/wrist visibility is poor and the release hip span is flagged small. Camera view is not confirmed in metadata.

| Event | CSV candidate | Assessment | Review notes / next check |
|---|---:|---|---|
| `power_position_start` | 110–120 | **Revisit, keep ambiguous** | The selected frames show setup/shot-lowering toward a set posture, but do not establish the first qualifying frame. Review the preceding setup and 110–120 in the source clip. |
| `power_position_end` | 220–226 | **Revisit boundary** | A posture-to-delivery change is visible. Narrow the last supported set frame in context, independently from movement onset. |
| `lower_body_movement_initiation` | 220–226 | **Revisit boundary** | Forward/lower-body movement is a plausible cue in this range. Confirm the earliest supported frame; overlap with power-position end is possible but should be evidence-based. |
| `hip_rotation_onset` | No range | **Consistent: not visible** | The CSV cites rear-oblique projection and a small hip-span flag. Keep the pelvis-orientation event unassessed. |
| `trunk_rotation_onset` | 226–246 | **Revisit, provisional** | Trunk orientation changes during delivery, but the range is broad. Confirm a distinguishable rotation cue rather than forward flexion or translation. |
| `shoulder_rotation_onset` | 226–246 | **Revisit, provisional** | A shoulder-line change is plausible, but partial visibility/projection limits onset precision. Check neighboring source frames. |
| `throwing_arm_extension_start` | 272–282 | **Revisit, provisional** | Late arm extension is visible, but elbow/wrist visibility is poor. Verify from the source image sequence; do not use the incomplete angle signal. |
| `throwing_arm_extension_end` | 283 | **Provenance check** | This duplicates the existing release frame. Confirm the extension-end label independently or identify it explicitly as release-linked. |
| `shot_acceleration_start` | No range | **Consistent: unassessable** | No stable multi-frame pre-release shot track is available. |
| `shot_acceleration_end` | 283 | **Provenance check** | Release frame is available, but an acceleration interval is not established without a supported start. Keep the record explicitly release-only. |
| `release` | 283 | **Consistent with existing human label** | The record says frame 282 still showed contact and 283 is first separation. Preserve the existing label. |
| `follow_through_start` | 284 | **Consistent, provisional** | Action continues immediately after release; confirm against the source sequence. |
| `follow_through_end` | 355 (last frame) | **Consistent as censored end** | The guide allows the final recorded frame when stabilization was not captured. Frame 355 should mean the observation ends there, not that stable posture was observed. Keep the clip-end limitation explicit. |

**Priority:** set start and the 220–246 transition; arm extension using the source clip; preserve clip-end censoring.

### athlete_002 / `throw_001`

The clip begins after the athlete is already in a throwing posture. It is lower resolution and oblique; whole-body pose is continuous, but projected measurements remain view-dependent.

| Event | CSV candidate | Assessment | Review notes / next check |
|---|---:|---|---|
| `power_position_start` | 0–0 | **Revisit representation** | The note correctly says frame 0 is only the first observed posture and the start is left-censored. Keep that interpretation; a single frame-0 candidate/export can be mistaken for an observed onset. Prefer an explicit censored/no-boundary representation when the schema supports it. |
| `power_position_end` | 84–90 | **Revisit boundary** | The posture-to-delivery transition is gradual. Narrow the last established-posture frame in source playback around 84–95. |
| `lower_body_movement_initiation` | 84–95 | **Revisit boundary** | Visible forward/lower-body movement is plausible across this interval. Confirm its earliest supported cue independently from the posture end. |
| `hip_rotation_onset` | 178–195 | **Insufficient evidence** | The athlete turns through an oblique view, so pelvis orientation is not cleanly isolated. Retain ambiguous. |
| `trunk_rotation_onset` | 90–113 | **Revisit, provisional** | A trunk-orientation change is visible, but the broad interval needs neighboring-frame confirmation and should not be treated as anatomical rotation. |
| `shoulder_rotation_onset` | 90–107 | **Revisit, provisional** | The shoulder line changes in the reviewed endpoints; verify the earliest supported frame and account for body turning relative to camera. |
| `throwing_arm_extension_start` | 184–192 | **Revisit, provisional** | Extension into release is plausible, but visibility is partial and the endpoint coincides with release. Verify onset in the source clip. |
| `throwing_arm_extension_end` | 192 | **Provenance check** | The row uses the release frame. Confirm whether extension end was independently observed or is being represented as release-linked. |
| `shot_acceleration_start` | No range | **Consistent: unassessable** | The shot remains at the neck until late delivery and is not trackable for a sustained pre-release speed increase. |
| `shot_acceleration_end` | 192 | **Provenance check** | Release can serve as the interval end only if a start is supported; the current start is not assessable. Label this as release-only evidence. |
| `release` | 192 | **Consistent with existing human label** | The record documents first separation at 192 and contact at 191. Preserve the existing label. |
| `follow_through_start` | 193 | **Consistent, provisional** | The throwing action continues after release. |
| `follow_through_end` | 224–237 | **Revisit boundary** | Recovery appears gradual and upright by the end of the range. Check approximately 224–250 to decide when the guide’s stable post-throw posture is first reached; do not score the movement. |

**Priority:** preserve the left-censored set start; inspect 84–95; check the transition to follow-through stabilization around 224–250.

### athlete_003 / `shivams_standing_throw`

The clip opens close to delivery. The rear-oblique view is only a visual estimate in metadata; one pose frame is missing at 98. Arm and pelvis measurements have important limitations.

| Event | CSV candidate | Assessment | Review notes / next check |
|---|---:|---|---|
| `power_position_start` | 0–0 | **Revisit representation** | The note correctly says the true start is left-censored. Do not treat frame 0 as an observed onset; consider a censored/no-boundary representation in a future schema. |
| `power_position_end` | No range | **Consistent: not visible** | The clip appears to begin after delivery is underway, so no stable-set end is supported. Preserve no range. |
| `lower_body_movement_initiation` | 18–27 | **Revisit, provisional** | A broad lowering/drive cue is plausible near the clip start. Inspect the source sequence; early action is close to the recording boundary. |
| `hip_rotation_onset` | No range | **Consistent: not visible** | The rear-oblique view and small projected hip span at release do not support a pelvis-axis boundary. |
| `trunk_rotation_onset` | 59–81 | **Insufficient evidence** | Rear-oblique projection and clip-start truncation obscure the first cue. Retain ambiguous. |
| `shoulder_rotation_onset` | 63–81 | **Insufficient evidence** | Shoulder-line movement is visible, but the onset is masked by view and the clip starts late. Retain ambiguous. |
| `throwing_arm_extension_start` | 81–89 | **Insufficient evidence** | The arm/shot relationship is partly occluded near release and reliability is poor. Keep ambiguous; do not use pose-derived elbow extension to time it. |
| `throwing_arm_extension_end` | 89 | **Provenance check** | The row reuses the release frame. Confirm the separate event or mark it as release-linked. |
| `shot_acceleration_start` | No range | **Consistent: unassessable** | The shot is not trackable across multiple pre-release frames. |
| `shot_acceleration_end` | 89 | **Provenance check** | The release endpoint is known, but there is no assessable acceleration start. Keep the distinction explicit. |
| `release` | 89 | **Consistent with existing human label** | Preserve the existing human-confirmed release. |
| `follow_through_start` | 90 | **Consistent, provisional** | The throwing action continues immediately after release. |
| `follow_through_end` | 128–150 | **Revisit / insufficient evidence** | Frame 150 shows the athlete upright but still in the process of leaving/recovering; later frames continue to show movement. Review roughly 128–204 to locate stable posture, or mark the end as censored if stabilization is not captured. Do not equate standing briefly with a stable endpoint without checking the sequence. |

**Priority:** keep the set start censored, avoid interpolating the missing pose at frame 98, and inspect follow-through through the remainder of the clip.

### athlete_003 / `shivams_standing_throw_2`

This is the user-confirmed rear-oblique view. The review profile excludes anatomical knee, elbow, pelvis-axis, and separation interpretations; hip span is small at release, and throwing-elbow visibility is low.

| Event | CSV candidate | Assessment | Review notes / next check |
|---|---:|---|---|
| `power_position_start` | 436–467 | **Revisit boundary** | Both endpoints show a set-looking posture, but the range is broad for an onset. Check the entry immediately before 436 and determine the first established posture; do not use the candidate interval as a 32-frame event duration. |
| `power_position_end` | 519–530 | **Revisit boundary** | A set-to-movement transition is plausible in this interval. Narrow the last supported set frame from adjacent source frames. |
| `lower_body_movement_initiation` | 519–540 | **Revisit boundary** | Weight shift/forward movement is visible, but the range overlaps posture end and is broad. Check the first cue independently around 515–541. |
| `hip_rotation_onset` | No range | **Consistent: not visible** | The confirmed rear-oblique view and small hip span justify excluding a reliable pelvis-axis conclusion. |
| `trunk_rotation_onset` | 530–571 | **Insufficient evidence** | Trunk movement is visible, but the view does not resolve a precise rotation onset. Keep ambiguous. |
| `shoulder_rotation_onset` | 530–581 | **Insufficient evidence** | Shoulder line/clothing/arm overlap and projection obscure a precise onset. Keep ambiguous. |
| `throwing_arm_extension_start` | 633–645 | **Consistent to keep ambiguous** | The range approaches release, but elbow visibility is low and the view excludes anatomical elbow interpretation. Use source appearance only; do not force a boundary from the angle signal. |
| `throwing_arm_extension_end` | 645 | **Provenance check** | This is the human-confirmed release frame; the separate extension-end label still needs independent justification or release-linked provenance. |
| `shot_acceleration_start` | No range | **Consistent: unassessable** | Shot tracking and view do not support an acceleration onset. |
| `shot_acceleration_end` | 645 | **Provenance check** | This is the release boundary; it does not establish a measurable acceleration interval. |
| `release` | 645 | **Consistent with existing human label** | Preserve the human-confirmed frame; the record says frame 644 still showed contact. |
| `follow_through_start` | 646 | **Consistent, provisional** | The action continues immediately after release. |
| `follow_through_end` | 729–772 | **Revisit boundary** | Frames around 729 show continued recovery; by 772 the athlete is upright, and frames 780–815 remain upright. The candidate contains a wide range after stabilization may already have occurred. Inspect around 768–773 to locate the last frame before the stable posture; do not treat 772 as an established boundary without that check. |

**Priority:** narrow set-start, 519–540 transition, and follow-through end; retain view-based exclusions for rotation and joint signals.

## Cross-attempt data and interpretation checks

- **Censored starts represented as frame zero:** athlete_002 `throw_001` and athlete_003 `shivams_standing_throw` both use `0–0` with an ambiguous outcome and a note explaining that the clip starts after the posture was established. The notes communicate the limitation, but the indexed frame-0 image can look like a candidate onset. Consider a schema that permits a left-censored event with no candidate frame range.
- **Release-linked events:** all five `throwing_arm_extension_end` rows and all five `shot_acceleration_end` rows use the release frame with an existing-human source/status. Release itself is confirmed; these derived event records should not imply separate human review unless that review occurred. Preserve provenance in future curation.
- **Shared set-end / movement-onset ranges:** overlap is present in `athlete_001/throw_001`, `athlete_001/throw_002`, `athlete_002/throw_001`, and `athlete_003/shivams_standing_throw_2`. Overlap is not automatically wrong, but notes should identify the independent visual cue for each label.
- **“Visible” does not mean “confirmed”:** most candidate rows correctly retain `needs_human_confirmation`. Keep this review status even when a cue is visible in a sampled image.
- **No technique ranking or ideal-sequence assumptions:** the records support event-cue review only. They do not establish technique quality, causal order, force, or physical acceleration.

## Recommended next review order

1. **Boundary and censoring issues:** `athlete_001/throw_001` set start (earlier setup) and follow-through end (athlete leaves view); athlete_002 and athlete_003 first-throw frame-zero set starts; athlete_003 first-throw follow-through.
2. **Transitions with overlapping labels:** inspect the four set-end/lower-body-onset overlaps listed above and record each cue independently.
3. **Late arm extension:** inspect the four non-release arm-extension-start ranges, keeping poor visibility and camera projection in mind.
4. **Gradual recovery endpoints:** athlete_002 `throw_001` around 224–250 and athlete_003 `shivams_standing_throw_2` around 768–773.
5. **Keep the unsupported events unresolved:** shot-acceleration starts and view-limited pelvis/trunk/shoulder events should remain unassessed/ambiguous where the source does not support a defensible boundary.

After these checks, update the CSV only from the source video, preserve the original candidate/history, and record who adjudicated each change. These provisional labels are not sufficient by themselves for model evaluation or a claim of majority accuracy.

## References

- [Kinetic-chain annotation guide](./kinetic_chain_annotation_guide.md)
- [Phase-event review CSV](../data/annotations/phase_event_review.csv)
- [Pose reliability audit](../data/annotations/pose_reliability_audit.csv)
- [Standing-throw video insights](../data/annotations/video_insights.md)
- [Phase Event Reviewer instructions](../.github/agents/phase-event-reviewer.agent.md)
