from __future__ import annotations

import csv
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
from fastapi.testclient import TestClient

from shotput_mlops.progress_api import create_app


class DashboardWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        docs = self.root / "docs"
        docs.mkdir()
        (docs / "project_progress_log.csv").write_text(
            "entry_id,date_or_period,phase,task,what_was_done,status,next_action\n",
            encoding="utf-8",
        )
        (docs / "jira_backlog_import.csv").write_text(
            "Issue Type,Summary,Description,Priority,Status,Labels\n",
            encoding="utf-8",
        )
        app = create_app(self.root)
        self.admin = app.state.auth.create_user(
            "admin", "TestPassword123!", "admin", display_name="Admin",
        )
        self.coach = app.state.auth.create_user(
            "coach", "TestPassword123!", "coach", display_name="Coach",
        )
        app.state.auth.create_user(
            "athlete1", "TestPassword123!", "athlete",
            athlete_id="athlete_001", display_name="Athlete One",
        )
        app.state.auth.create_user(
            "athlete2", "TestPassword123!", "athlete",
            athlete_id="athlete_002", display_name="Athlete Two",
        )
        self.client = TestClient(app)
        self.app = app

    def tearDown(self) -> None:
        self.client.close()
        self.temporary_directory.cleanup()

    def login(self, username: str) -> None:
        response = self.client.post(
            "/api/auth/login",
            json={"username": username, "password": "TestPassword123!"},
        )
        self.assertEqual(response.status_code, 200)

    @staticmethod
    def video_capture_mock(frame_count: int = 12) -> Mock:
        capture = Mock()
        capture.isOpened.return_value = True
        capture.read.return_value = (True, object())
        capture.get.return_value = frame_count
        return capture

    def upload(
        self,
        throw_style: str = "standing",
        attempt_context: str = "unknown",
    ) -> dict[str, object]:
        self.login("athlete1")
        with patch(
            "shotput_mlops.progress_api.cv2.VideoCapture",
            return_value=self.video_capture_mock(),
        ):
            response = self.client.post(
                "/api/uploads",
                data={
                    "entry_date": "2026-12-17",
                    "throw_style": throw_style,
                    "attempt_context": attempt_context,
                    "throwing_hand": "right",
                    "camera_view": "side",
                    "notes": "Test notes",
                },
                files={"file": ("private-name.mp4", b"video-data", "video/mp4")},
            )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_upload_creates_safe_starter_config_and_review_queue_entry(self) -> None:
        uploaded = self.upload()
        self.assertEqual(uploaded["status"], "awaiting_review")
        self.assertEqual(uploaded["frame_count"], 12)
        entry = self.app.state.workflows.get_entry(str(uploaded["entry_id"]))
        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertNotIn("private-name", entry["video_relpath"])
        config_path = self.root / entry["config_relpath"]
        config = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(config["camera_view_source"], "visual_estimate")
        self.assertIsNone(config["release_frame"])
        self.assertEqual(config["protocol"], "standing_power_position")
        self.assertEqual(
            config["technique_selection"]["protocol"]["id"],
            "standing_power_position",
        )
        self.assertIsNone(config["attempt_context"])
        self.assertEqual(
            config["competition_profile"]["sport_class"]["status"],
            "unknown",
        )

        self.login("coach")
        queue = self.client.get("/api/review-queue")
        self.assertEqual(queue.status_code, 200)
        self.assertEqual(queue.json()[0]["entry_id"], uploaded["entry_id"])
        self.assertEqual(queue.json()[0]["technique_label"], "Power Position")

    def test_technique_endpoint_and_upload_store_explicit_context(self) -> None:
        self.login("athlete1")
        techniques = self.client.get("/api/techniques")
        self.assertEqual(techniques.status_code, 200)
        protocol = next(
            item for item in techniques.json() if item["id"] == "full_glide"
        )
        self.assertEqual(protocol["supported_contexts"], ["competition", "training"])

        uploaded = self.upload("full_glide", "training")
        entry = self.app.state.workflows.get_entry(str(uploaded["entry_id"]))
        assert entry is not None
        config_path = self.root / entry["config_relpath"]
        config = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(config["technique_selection"]["protocol"]["id"], "full_glide")
        self.assertEqual(config["technique_selection"]["context"], "training")
        self.assertEqual(config["attempt_context"], "training")

    def test_upload_rejects_context_unsupported_by_selected_technique(self) -> None:
        self.login("athlete1")
        with patch(
            "shotput_mlops.progress_api.cv2.VideoCapture",
            return_value=self.video_capture_mock(),
        ):
            response = self.client.post(
                "/api/uploads",
                data={
                    "entry_date": "2026-12-17",
                    "throw_style": "half_glide",
                    "attempt_context": "competition",
                    "throwing_hand": "right",
                    "camera_view": "side",
                },
                files={"file": ("private-name.mp4", b"video-data", "video/mp4")},
            )
        self.assertEqual(response.status_code, 422)
        self.assertIn("does not support the competition context", response.json()["detail"])

    def test_coach_review_gates_release_frame_and_pipeline_start(self) -> None:
        uploaded = self.upload()
        self.login("coach")
        review_path = f'/api/uploads/{uploaded["entry_id"]}/review'
        invalid = self.client.put(
            review_path,
            json={"camera_view": "side", "release_frame": 12},
        )
        self.assertEqual(invalid.status_code, 422)

        reviewed = self.client.put(
            review_path,
            json={"camera_view": "side", "release_frame": 11},
        )
        self.assertEqual(reviewed.status_code, 200)
        self.assertEqual(reviewed.json()["status"], "ready_for_analysis")

        model_path = self.root / "models" / "pose_landmarker_lite.task"
        model_path.parent.mkdir(parents=True)
        model_path.write_bytes(b"test model placeholder")
        with patch("shotput_mlops.progress_api.subprocess.run") as run:
            run.return_value = Mock(returncode=0)
            started = self.client.post(f'/api/uploads/{uploaded["entry_id"]}/run')
        self.assertEqual(started.status_code, 202)
        run.assert_called_once()
        entry = self.app.state.workflows.get_entry(str(uploaded["entry_id"]))
        self.assertEqual(entry["status"], "complete")

    def test_coach_can_preview_an_exact_video_frame(self) -> None:
        uploaded = self.upload()
        self.login("coach")
        capture = self.video_capture_mock()
        encoded_image = Mock()
        encoded_image.tobytes.return_value = b"jpeg-frame"
        with (
            patch(
                "shotput_mlops.progress_api.cv2.VideoCapture",
                return_value=capture,
            ),
            patch(
                "shotput_mlops.progress_api.cv2.imencode",
                return_value=(True, encoded_image),
            ) as encode,
        ):
            response = self.client.get(
                f'/api/uploads/{uploaded["entry_id"]}/frame?frame_index=4'
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "image/jpeg")
        self.assertEqual(response.content, b"jpeg-frame")
        capture.set.assert_called_once_with(cv2.CAP_PROP_POS_FRAMES, 4)
        encode.assert_called_once()

    def test_frame_preview_rejects_out_of_range_and_athlete_requests(self) -> None:
        uploaded = self.upload()
        entry_id = str(uploaded["entry_id"])
        self.assertEqual(
            self.client.get(f"/api/uploads/{entry_id}/frame?frame_index=0").status_code,
            403,
        )

        self.login("coach")
        invalid = self.client.get(
            f"/api/uploads/{entry_id}/frame?frame_index={uploaded['frame_count']}"
        )
        self.assertEqual(invalid.status_code, 422)

    def test_analysis_requires_the_pose_model(self) -> None:
        uploaded = self.upload()
        self.login("coach")
        self.client.put(
            f'/api/uploads/{uploaded["entry_id"]}/review',
            json={"camera_view": "side", "release_frame": 11},
        )
        response = self.client.post(f'/api/uploads/{uploaded["entry_id"]}/run')
        self.assertEqual(response.status_code, 503)
        self.assertIn("pose model is not installed", response.json()["detail"])

    def test_athlete_scope_applies_to_uploaded_video_and_log(self) -> None:
        uploaded = self.upload()
        self.login("athlete2")
        log = self.client.get("/api/log")
        self.assertEqual(log.status_code, 200)
        self.assertEqual(log.json(), [])
        denied = self.client.get(f'/api/log/{uploaded["entry_id"]}/video')
        self.assertEqual(denied.status_code, 403)

    def test_non_standing_upload_is_kept_but_not_analysed(self) -> None:
        uploaded = self.upload("half_glide")
        self.login("coach")
        response = self.client.put(
            f'/api/uploads/{uploaded["entry_id"]}/review',
            json={"camera_view": "unknown", "release_frame": None},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "not_supported")
        run = self.client.post(f'/api/uploads/{uploaded["entry_id"]}/run')
        self.assertEqual(run.status_code, 409)

    def test_admin_can_create_users_and_assign_coaches(self) -> None:
        self.login("admin")
        created = self.client.post(
            "/api/admin/users",
            json={
                "username": "new-athlete",
                "password": "AnotherPassword123!",
                "role": "athlete",
                "athlete_id": "athlete_003",
                "display_name": "New Athlete",
            },
        )
        self.assertEqual(created.status_code, 201)
        assignment = self.client.post(
            "/api/admin/coach-assignments",
            json={"coach_user_id": self.coach.id, "athlete_id": "athlete_003"},
        )
        self.assertEqual(assignment.status_code, 201)
        self.assertEqual(
            self.client.get("/api/admin/coach-assignments").json()[0]["athlete_id"],
            "athlete_003",
        )

    def test_athlete_cannot_manage_accounts_or_review_queue(self) -> None:
        self.login("athlete1")
        self.assertEqual(self.client.get("/api/admin/users").status_code, 403)
        self.assertEqual(self.client.get("/api/review-queue").status_code, 403)

    def test_demo_mode_seeds_synthetic_attempts_and_accounts(self) -> None:
        demo_root = self.root / "demo"
        environment = {
            "SHOTPUT_DEMO_MODE": "true",
            "SHOTPUT_DEMO_ADMIN_PASSWORD": "DemoAdminPassword123!",
            "SHOTPUT_DEMO_COACH_PASSWORD": "DemoCoachPassword123!",
            "SHOTPUT_DEMO_ATHLETE_PASSWORD": "DemoAthletePassword123!",
        }
        with patch.dict(os.environ, environment):
            demo_app = create_app(demo_root)

        users = demo_app.state.auth.list_users()
        self.assertEqual(
            {user["username"] for user in users},
            {"demo-admin", "demo-coach", "demo-athlete"},
        )
        attempts = demo_app.state.progress.attempts()
        self.assertEqual(len(attempts), 2)
        self.assertTrue(all(attempt["status"] == "complete" for attempt in attempts))
        self.assertTrue(all(
            (demo_root / "data" / "athletes" / attempt["athlete_id"]
             / attempt["session_id"] / attempt["technique"] / "raw"
             / f'{attempt["attempt_id"]}.mp4').is_file()
            for attempt in attempts
        ))

        with TestClient(demo_app) as demo_client:
            login = demo_client.post(
                "/api/auth/login",
                json={
                    "username": "demo-athlete",
                    "password": environment["SHOTPUT_DEMO_ATHLETE_PASSWORD"],
                },
            )
            self.assertEqual(login.status_code, 200)
            demo_attempts = demo_client.get("/api/attempts").json()
            demo_log = demo_client.get("/api/log").json()
            self.assertEqual(len(demo_attempts), 2)
            self.assertEqual(len(demo_log), 2)
            video = demo_client.get(f'/api/log/{demo_log[0]["entry_id"]}/video')
            self.assertEqual(video.status_code, 200)
            self.assertTrue(video.headers["content-type"].startswith("video/mp4"))
            attempt = demo_attempts[0]
            insights = demo_client.get(
                "/api/attempts/"
                f'{attempt["athlete_id"]}/{attempt["session_id"]}/'
                f'{attempt["technique"]}/{attempt["attempt_id"]}/insights'
            )
            self.assertEqual(insights.status_code, 200)
            self.assertEqual(len(insights.json()["events"]), 2)
            asset = demo_client.get(
                "/api/attempts/"
                f'{attempt["athlete_id"]}/{attempt["session_id"]}/'
                f'{attempt["technique"]}/{attempt["attempt_id"]}/assets/knee_angles'
            )
            self.assertEqual(asset.status_code, 200)

    def test_frontend_serving_keeps_unknown_api_routes_as_404(self) -> None:
        frontend = self.root / "frontend"
        assets = frontend / "assets"
        assets.mkdir(parents=True)
        (frontend / "index.html").write_text(
            "<html>dashboard shell</html>", encoding="utf-8",
        )
        (assets / "app.js").write_text("console.log('dashboard')", encoding="utf-8")
        with patch.dict(os.environ, {"SHOTPUT_FRONTEND_DIST": str(frontend)}):
            app = create_app(self.root)

        with TestClient(app) as client:
            page = client.get("/attempts")
            self.assertEqual(page.status_code, 200)
            self.assertIn("dashboard shell", page.text)
            asset = client.get("/assets/app.js")
            self.assertEqual(asset.status_code, 200)
            self.assertIn("console.log", asset.text)
            missing_api = client.get("/api/not-a-route")
            self.assertEqual(missing_api.status_code, 404)


if __name__ == "__main__":
    unittest.main()
