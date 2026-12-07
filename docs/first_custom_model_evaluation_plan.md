# First custom-model target and evaluation plan

**Status:** Target and evaluation protocol defined; no custom model trained  
**Scope:** One event in one standing power-position throw per clip

## Decision

The first custom-model target is **release-frame detection**: identify the earliest decoded source frame where the shot is visibly separated from the throwing hand, following the [kinetic-chain annotation guide](./kinetic_chain_annotation_guide.md).

The detector should return one candidate zero-based frame index, a confidence value, and an explicit abstention reason when the shot/hand separation cannot be resolved. It must not infer release from pose alone. A human reviewer remains responsible for confirming or correcting the candidate.

This is an event-localization task, not a technique-quality classifier, a measure of throwing effectiveness, or a shot-acceleration detector. Do not use the detector to score an athlete or recommend technique changes.

## Why release is the first target

The current [phase-event review CSV](../data/annotations/phase_event_review.csv) contains five attempts from three athletes. All five `release` rows are marked `existing_human_confirmed`; other candidate events still need confirmation or are ambiguous/not visible. Release therefore has the clearest and most consistent labels for a narrowly scoped pilot.

Five clips and three athletes are not enough to claim generalization or justify a supervised training run. The available records also do not show independent repeat annotations or coach adjudication for every release. Treat the current labels as pilot references, not an evaluation set that proves model quality.

## Data and label protocol

- Include only permitted, single-attempt standing power-position clips with a readable source video and known decoded frame rate.
- The reference event is the first frame with visible shot/hand separation. Preserve the source frame index, FPS, clip identity, last-contact frame when visible, annotator, and adjudication status.
- Have annotators label the source video independently before seeing model predictions. Adjudicate disagreements; retain an uncertain/not-assessable outcome rather than forcing a frame.
- Keep athlete identity groups and source clips intact. Frames from one clip, and clips from one athlete, must never be split across training and test partitions.
- Do not use the reference release frame, annotation CSV, or post-release information as model input.
- Collect a broader, representative set of permitted clips across athletes and recording conditions, consistent with the Phase 0 roadmap. No numeric sample-size threshold is claimed here; assess readiness from the number of independent athletes, label agreement, and coverage of relevant camera conditions.

## Split and evaluation

### Exploratory evaluation on the current set

If a detector is prototyped later, use **leave-one-athlete-out cross-validation**: hold out every clip from one athlete, fit only on clips from the other athletes, and repeat for each of the three athletes. Freeze the model and settings before these folds; do not tune against the held-out results.

With only three athlete groups and five attempts, these folds are a pipeline smoke test. Report every held-out attempt and athlete separately. Do not claim a reliable population-level score, and do not treat cross-validation over these same three athletes as a final test.

### Evaluation on an expanded set

Reserve athletes not used for model development as an untouched final test group. Keep all clips and frames for each athlete within one partition. Have the reference labels independently annotated and adjudicated before running inference. Do not revisit the test set for model or threshold selection; if it is used for iteration, it becomes development data and a new athlete-held-out test set is needed.

### Metrics

For each held-out clip, compare the predicted frame to the adjudicated reference using the clip's actual FPS:

- **Primary:** absolute timing error in milliseconds and the percentage of attempts localized within ±1 source frame.
- **Also report:** signed timing error (early/late bias), median and maximum absolute error, missed detections, false detections per attempt, and abstention rate/coverage.
- Show per-attempt predictions and errors. Do not report frame-level accuracy, which can look high simply because nearly all frames are not release frames.
- Report results by camera view, FPS, and visibility only when there are enough independent athletes in each group; otherwise describe the limitations without subgroup claims.

The operational reference is the current human-review workflow. On held-out clips, record review time and whether a human accepts or corrects the candidate, separately from detector-only timing metrics. Do not claim the detector is better than a human based on the same labels used to develop it.

## Readiness gates

1. Confirm clip permissions, source metadata, and the release definition.
2. Expand the dataset beyond the current five attempts and three athletes; obtain independent human labels and document agreement/adjudication.
3. Demonstrate that labels and camera conditions in the intended use are represented in training and held-out athlete groups.
4. Freeze the model, thresholds, split, and metrics before the final athlete-held-out evaluation.
5. Keep human confirmation and abstention available in any review workflow; report failure cases, not just averages.

**Technique-quality classification remains out of scope** until there are sufficient, coach-reviewed human labels for a clearly defined quality outcome and a separate athlete-held-out evaluation plan. The current phase-event candidates are not such labels.
