# Shotput Motion Lab website

The public-safe static pages explain the project and show a demo review format. Real athlete reports stay outside the Git repository and Docker image. The local chart gallery compares knee angles, kinetic-chain signal plots, and landmark frames for one baseline attempt per athlete.

## Build the local athlete review catalog

From the repository root in PowerShell, use the project's local Python environment:

```powershell
.\.venv\Scripts\python.exe .\scripts\build_local_review_catalog.py
```

The script copies each athlete review and only its linked PNG/CSV artifacts into the Git-ignored `data/local_review_catalog/` directory. It does not copy videos, annotations, or entire processed folders.

## Run locally with Docker

```powershell
docker compose -f .\site\compose.yaml up --build -d
```

Open <http://localhost:8080> for the overview, <http://localhost:8080/demo-reviews.html> for the public-safe example, or <http://localhost:8080/local-reviews.html> for the local athlete dashboard and side-by-side comparison. Docker serves the curated real-review catalog and selected comparison images read-only, and binds only to `127.0.0.1`.

Keep athlete images and measurements private. Do not publish the local catalog or generated report bundles to a public Git repository.

Stop the website when you are done:

```powershell
docker compose -f .\site\compose.yaml down
```
