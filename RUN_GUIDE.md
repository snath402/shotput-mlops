# Shotput MLOps Run Guide

This guide covers running a shot-put analysis, starting the local progress dashboard, and optionally serving the comparison website.

## Prerequisites

- Windows PowerShell
- The project environment at `.venv`
- Docker Desktop running for the dashboard or website
- For analysis: a video and its matching annotation JSON in the expected local data folders

Open PowerShell and change to the project root:

```powershell
cd D:\Luffy_Console\shotput-mlops
```

## 1. Run a standing-throw analysis (optional)

Run the pipeline with the annotation file for the attempt. For example:

```powershell
.\.venv\Scripts\python.exe .\scripts\run_standing_throw_pipeline.py --config .\data\athletes\athlete_003\session_001\standing_power_position\annotations\shivams_standing_throw_2.json
```

For a new attempt, the first run inventories the matching clip and creates review samples. Inspect the samples and source video, confirm the throwing hand and release frame in the annotation, then run the same command again. Use the path to your own annotation JSON if it differs from the example.

## 2. Start the React dashboard and API

From the project root, run:

```powershell
docker compose -f .\dashboard\compose.yaml up --build -d --remove-orphans
```

Open:

- Dashboard: <http://localhost:8000>
- API documentation: <http://localhost:8000/docs>

Sign in with the admin account configured for this local checkout. Create additional users in the Admin page. Compose binds the dashboard to localhost and mounts local athlete data, auth storage, and model files. The session-secret fallback is only for localhost development; set `SHOTPUT_SESSION_SECRET` before exposing the service outside your machine.

Coaches and admins can inspect exact video frames in the Review Queue, scrub or step through the video, and choose the displayed frame as the confirmed release frame before saving the review. The source-video player also offers 0.25× and 0.5× playback for slow-motion review; this changes playback speed only and does not create or alter a video file.

## 3. Start the comparison website (optional)

To include the local athlete review gallery, build its curated catalog first:

```powershell
.\.venv\Scripts\python.exe .\scripts\build_local_review_catalog.py
```

Then start the site:

```powershell
docker compose -f .\site\compose.yaml up --build -d
```

Open <http://localhost:8080>. The site can also be started without building the local catalog; the catalog is needed for the local athlete review gallery.

## 4. Deploy the public synthetic demo

Use the Render Blueprint in `render.yaml` to create the public demo service. When Render prompts for environment values, set unique passwords of at least 12 characters for `SHOTPUT_DEMO_ADMIN_PASSWORD`, `SHOTPUT_DEMO_COACH_PASSWORD`, and `SHOTPUT_DEMO_ATHLETE_PASSWORD`. Render generates the session-signing secret. Usernames are `demo-admin`, `demo-coach`, and `demo-athlete`.

The public demo generates synthetic, fictional videos and measurements at startup. It does not contain local athlete data or the pose model; analysis runs therefore return an explicit unavailable response. Do not upload real athlete footage. Uploaded demo videos and account changes may be lost when the service restarts.

## 5. Stop the services

Run these commands from the project root when finished:

```powershell
docker compose -f .\dashboard\compose.yaml down
docker compose -f .\site\compose.yaml down
```

If you did not start the optional website, you only need to stop the dashboard Compose project.

## Privacy

Athlete videos, frames, annotations, measurements, and reports are private local data. Do not commit or publicly share them. The services are configured for local use; do not expose them publicly without appropriate access controls and consent.

For pipeline details and project context, see [README.md](README.md).
