# Shotput MLOps

A video-first training analysis project for shot-put athletes. The first goal is to turn a throw video and its session context into a traceable, coach-reviewable analysis, then compare evidence across sessions.

## Product principle

Show what the video supports, link each observation to frames or measurements, and expose uncertainty. This is a training aid, not an automated replacement for a qualified coach or a medical assessment.

## Initial scope

- Event: shot put only
- Input: one athlete, one throw per clip, with session metadata
- Initial analysis: video quality checks, key event timestamps, pose/keypoint extraction, and a reviewable report
- Longitudinal view: compare measured features and outcomes across throws and sessions
- Out of scope for the first version: automatic workout programming, injury prediction, all-sports support, and claims of accurate 3D biomechanics from a single 2D camera

## Phases

See [`docs/roadmap.md`](docs/roadmap.md) for milestones and exit criteria.

The draft frame-level event definitions and uncertainty workflow for standing-throw labels are in [`docs/kinetic_chain_annotation_guide.md`](docs/kinetic_chain_annotation_guide.md). Review the guide before annotating phase events.

## Repository map

```text
configs/       Versioned analysis and annotation schemas
data/          Local-only data folders (ignored by Git)
docs/          Roadmap, data notes, and decisions
models/        Local model artifacts (ignored by Git)
src/           Python package and analysis pipeline
```

## Data and privacy

Never commit athlete videos, identifiable frames, athlete-specific reports, measurements, or model artifacts to the public repository. Real athlete inputs and outputs under `data/athletes/` and the curated Docker catalog under `data/local_review_catalog/` are local-only and ignored by Git. Use the public-safe demo page for presentations. Before using anyone else's footage, get permission and document the allowed use.

To build a local, athlete-categorized report catalog and serve it read-only in Docker, see [`site/README.md`](site/README.md). The Docker service binds to localhost; do not expose it publicly without adding appropriate access controls and consent.

## Development status

The first-pass data audit and phase-event candidate review are complete for five local standing throws. Candidate labels still need human confirmation and an independent-annotation pilot; see [`data/annotations/video_insights.md`](data/annotations/video_insights.md).

## Run the video audit

Install the local package, place permitted clips under `data/raw/`, then run:

```bash
python -m pip install -e .
shotput-audit data/raw --output data/processed/video_inventory.csv
```

The inventory includes hashes and media properties. It does not upload or alter the clips. Review the CSV before sharing it; filenames can contain identifying information.

## Run a standing-throw attempt

Put each clip under its athlete/session `standing_power_position\raw` folder and create a matching annotation JSON under `annotations` with the throwing hand and human-confirmed release frame. To prepare a new attempt, run:

```powershell
.\.venv\Scripts\python.exe .\scripts\run_standing_throw_pipeline.py --config .\data\athletes\athlete_003\session_001\standing_power_position\annotations\shivams_standing_throw_2.json
```

For a new config, the first run inventories the matching clip and saves coarse review samples in `processed\<video-stem>_frames`. Review those images and the source video to confirm the throwing hand and exact first-separation release frame; do not infer a frame from pose outputs. After filling in the human-confirmed values, run the same command again. The full pipeline saves every source frame in the release-aligned analysis window under `processed\<video-stem>_frames\release_review\analysis_window`, alongside its pose, measurement, plot, report, and manifest outputs.

New attempts also record a camera view (`side`, `front`, `rear`, `oblique`, or `unknown`) and require an explicit throw-style confirmation: `standing`, `half_glide`, `half_spin`, `rotational`, or `other`. The interactive camera-view prompt appears after sample frames are created; non-interactive runs leave `camera_view` unrecorded unless `--camera-view` is supplied. Analysis refuses to start until `camera_view` and `camera_view_source` are recorded in the attempt config (`unknown` is an allowed, explicit answer; a named view requires a `human_confirmed` or `visual_estimate` source). Unknown and oblique views are never guessed into another view. Only `standing` is accepted by the current analysis pipeline. These labels are human-confirmed; the project does not automatically recognize throw style or camera view, and an automatic view suggestion will not be added until it is validated on representative shot-put camera angles.

## Compare throw movement

Athlete identity must come from verified session metadata or explicit human confirmation. Do not infer identity from clothing, appearance, or pose landmarks. Use tracked landmarks and quality-gated derived signals to compare movement only. Every comparison input must declare the same `throw_protocol`; keep `standing_power_position`, `glide`, and `rotational` attempts in separate comparisons. A glide clip is not evidence for a standing-throw comparison.

## Camera-view quality and multi-view measurements

The [measurement capability matrix](docs/measurement_capability_matrix.md) defines which outputs are available, qualified, insufficient, or unavailable for each recording setup. Existing single-camera angles and image-motion traces remain explicitly 2D projections/proxies. View-sensitive signals are `qualified` only when the camera view is human-confirmed as side, front, or rear; oblique, unknown, or unconfirmed views are reported as `insufficient_evidence` with their raw values retained for review. The pipeline manifest records this as `camera_view_gate`. A review profile can mark individual signals as not assessed; the API, dashboard, and athlete report apply those exclusions and include a quality status and reason.

For future multi-camera attempts, use the local-only metadata contract in [`configs/multiview_recording.schema.yaml`](configs/multiview_recording.schema.yaml). The `shotput_mlops.multiview` module validates camera association, calibration, and synchronization metadata and provides quality-gated triangulation. Both calibration and synchronization must be marked validated, and time-skew, reprojection, and confidence thresholds must be supplied from validation evidence. Synthetic tests validate the math path only; no synchronized shot-put clips or independent 3D reference data are currently available to validate reconstruction on athlete movements. Do not present 3D pose or derived biomechanics as validated until that study is completed.

## Review phase-event candidate frames

The phase-event CSV records candidate start/end frame ranges, but does not embed the source images. Export every source frame in those ranges for all reviewed attempts with:

```powershell
.\.venv\Scripts\python.exe .\scripts\export_phase_event_review_frames.py
```

Frames are saved locally under each attempt's `data\athletes\<athlete>\<session>\standing_power_position\processed\<video-stem>_phase_event_review\<event-name>\` folder. Filenames retain the source frame number, and each image is labeled with its event, candidate range, outcome, and review status. The folder's `index.csv` lists the original CSV evidence and the exported frame paths; events without a candidate range remain listed but have no exported images. The exporter checks the source video metadata against the CSV and safely reuses a complete prior export. Inspect the images beside the source video before confirming or revising candidate labels. These athlete-specific frames are local-only and must not be committed or publicly shared.

For a read-only second-pass consistency review, select **Phase Event Reviewer** from the workspace agent picker. Ask it to review a specific athlete/throw or all current attempts. It compares candidate labels with the annotation guide and exported evidence, then returns suggestions in chat; it does not edit annotations or replace review against the source video.

The first all-attempt second-pass assessment is recorded in [`docs/phase_event_review_second_pass_2026-11-05.md`](docs/phase_event_review_second_pass_2026-11-05.md). It is provisional and distinguishes exported-frame/index checks from source-video boundary checks.

The first custom-model target and evaluation protocol are defined in [`docs/first_custom_model_evaluation_plan.md`](docs/first_custom_model_evaluation_plan.md). Release-frame detection is a future, human-reviewed pilot; the current five attempts are too few to train or claim generalization. Technique-quality classification remains out of scope until sufficient coach-reviewed labels exist.

## View project progress

The local dashboard combines `docs/project_progress_log.csv`, `docs/jira_backlog_import.csv`, generated attempt artifacts, and selected phase/reliability summaries through a read-only FastAPI service. For each attempt, the review panel visualizes candidate event-frame ranges against the clip timeline, distinguishes existing human-confirmed labels from candidates needing confirmation, and charts pose-signal usability categories with their visibility evidence. It also displays task status, release-aligned knee and movement-signal summaries, selectable signal line plots, landmark frames, and the 2D shoulder–pelvis axis separation with hip-proxy quality filtering. Speeds are normalized image motion in torso lengths/s (s⁻¹), not physical m/s; observed ranges are specific to the selected attempt and review window, not reference ranges. Separation is reported in degrees; no percentage of "effective" separation is calculated because no validated target or denominator is defined. A per-attempt `<artifact_stem>_review_profile.json` can list signals that must be treated as not assessed, with a reason, under `excluded_signals`. Legacy runs without manifests derive the release frame from their kinetic-chain signal CSV when available; the API serves only derived attempt insights, not source videos, raw annotation files, or raw analysis CSVs.

Run the services with Docker Compose from the project root:

```powershell
docker compose -f .\dashboard\compose.yaml up --build -d
```

Open <http://localhost:8501> for the Streamlit dashboard or <http://localhost:8000/docs> for the local API documentation. Both services bind to localhost. Athlete data and project documentation are mounted read-only into the API container.

The progress dashboard uses two containers: FastAPI and Streamlit. The separate optional site container serves the static athlete comparison gallery and review pages on port 8080; it is not required by the dashboard. Stop only that site with:

```powershell
docker compose -f .\site\compose.yaml down
```

Start it again when you need the comparison gallery:

```powershell
docker compose -f .\site\compose.yaml up -d
```

To run without Docker, install the optional dashboard dependencies with `python -m pip install -e ".[dashboard]"`, then start the services in two PowerShell terminals:

```powershell
uvicorn shotput_mlops.progress_api:app --app-dir .\src --reload
```

```powershell
$env:SHOTPUT_API_URL = "http://127.0.0.1:8000"
streamlit run .\dashboard\app.py
```

Stop the containers with `docker compose -f .\dashboard\compose.yaml down`.

Pipeline outputs use stable per-attempt filenames and are listed in the pipeline manifest. A completed run is not
re-run over existing artifacts. Resume is allowed only when the saved runtime configuration matches the video,
release annotation, and analysis settings; otherwise use a new attempt stem. The API uses the manifest's exact
hip-proxy output rather than selecting among similarly named files. Older unmanifested runs retain a compatibility
fallback. Exact duplicate legacy exports are parked under each attempt's `processed\Older` folder, which is not
searched by the pipeline or API. Moving files does not free disk space; compress or delete archived files only
after reviewing the archive contents.
