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

## 2. Start the progress dashboard and API

From the project root, run:

```powershell
docker compose -f .\dashboard\compose.yaml up --build -d
```

Open:

- Dashboard: <http://localhost:8501>
- API documentation: <http://localhost:8000/docs>

The dashboard and API use the project's local progress and analysis data. The Compose configuration binds the services to localhost.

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

## 4. Stop the services

Run these commands from the project root when finished:

```powershell
docker compose -f .\dashboard\compose.yaml down
docker compose -f .\site\compose.yaml down
```

If you did not start the optional website, you only need to stop the dashboard Compose project.

## Privacy

Athlete videos, frames, annotations, measurements, and reports are private local data. Do not commit or publicly share them. The services are configured for local use; do not expose them publicly without appropriate access controls and consent.

For pipeline details and project context, see [README.md](README.md).
