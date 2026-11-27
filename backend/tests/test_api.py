from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.models import SubtitleStyle, WordItem
from app.services.renderer import render_clip_mp4
from app.services.youtube import probe_media


def _make_synthetic_video(out_path: Path, duration: float = 4.0) -> Path:
    cmd = [
        settings.resolved_ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size=1280x720:rate=25:duration={duration}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={duration}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(out_path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return out_path


def test_health_and_auth_lock(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path / "storage"))
    monkeypatch.setattr(settings, "app_access_key", "secret123")

    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["auth_required"] is True

        # Unauthenticated request rejected
        assert client.get("/api/projects").status_code == 401

        # Wrong key rejected
        assert client.post("/api/auth/login", json={"access_key": "wrong"}).status_code == 401

        # Valid key succeeds and sets session cookie
        login = client.post("/api/auth/login", json={"access_key": "secret123"})
        assert login.status_code == 200
        assert login.json()["authenticated"] is True

        # Now projects endpoint works
        assert client.get("/api/projects").status_code == 200


def test_upload_autosplit_and_clip_update(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path / "storage"))
    monkeypatch.setattr(settings, "app_access_key", "")
    sample_mp4 = _make_synthetic_video(tmp_path / "sample.mp4", duration=12.0)

    with TestClient(app) as client:
        with sample_mp4.open("rb") as fh:
            res = client.post(
                "/api/projects/upload",
                files={"file": ("sample.mp4", fh, "video/mp4")},
                data={"title": "Test Video", "language": "id", "whisper_model": "tiny"},
            )
        assert res.status_code == 200, res.text
        proj = res.json()["project"]
        assert proj["status"] == "ready"
        assert proj["width"] == 1280
        assert proj["height"] == 720

        # Auto-split 12s into 5s clips -> 2 clips (0-5, 5-12 because 2s tail absorbed)
        split = client.post(
            f"/api/projects/{proj['id']}/auto-split",
            json={"segment_duration": 5.0, "start_time": 0.0, "max_clips": 5, "auto_transcribe": False},
        )
        assert split.status_code == 200, split.text
        clips = split.json()["clips"]
        assert len(clips) == 2

        # Update clip words & style
        clip_id = clips[0]["id"]
        patch = client.patch(
            f"/api/clips/{clip_id}",
            json={
                "framing_mode": "blur_bg",
                "words": [
                    {"word": "Halo", "start": 0.1, "end": 0.5},
                    {"word": "dunia", "start": 0.5, "end": 1.0},
                ],
            },
        )
        assert patch.status_code == 200, patch.text
        updated = patch.json()
        assert updated["framing_mode"] == "blur_bg"
        assert len(updated["words"]) == 2
        assert len(updated["segments"]) == 1


def test_end_to_end_render_all_framing_modes(tmp_path):
    sample_mp4 = _make_synthetic_video(tmp_path / "src.mp4", duration=3.0)
    words = [
        WordItem(word="Tes", start=0.1, end=0.7),
        WordItem(word="Subtitle", start=0.7, end=1.4),
        WordItem(word="Karaoke!", start=1.4, end=2.4),
    ]
    style = SubtitleStyle()

    for mode in ("center_crop", "blur_bg", "face_track"):
        out_dir = tmp_path / f"render_{mode}"
        out_mp4 = render_clip_mp4(
            sample_mp4,
            out_dir,
            start_time=0.0,
            end_time=2.5,
            framing_mode=mode,  # type: ignore[arg-type]
            style=style,
            words=words,
        )
        assert out_mp4.exists()
        meta = probe_media(out_mp4)
        assert meta["width"] == 1080
        assert meta["height"] == 1920
        assert meta["duration"] >= 2.0
