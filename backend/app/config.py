from __future__ import annotations

import os
import secrets
import shutil
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BACKEND_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
MODELS_DIR = ASSETS_DIR / "models"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_access_key: str = ""
    auth_secret: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    whisper_default_model: str = "small"
    whisper_compute_type: str = "int8"
    whisper_device: str = "cpu"

    ytdlp_cookies_path: str = ""
    ytdlp_proxy: str = ""

    max_concurrent_jobs: int = 2
    retention_hours: int = 0
    storage_dir: str = "./storage"
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    ffmpeg_bin: str = ""
    ffprobe_bin: str = ""

    @property
    def storage_path(self) -> Path:
        raw = Path(self.storage_dir)
        if not raw.is_absolute():
            raw = (BACKEND_DIR / raw).resolve()
        raw.mkdir(parents=True, exist_ok=True)
        return raw

    @property
    def projects_path(self) -> Path:
        path = self.storage_path / "projects"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def db_path(self) -> Path:
        return self.storage_path / "clipper.db"

    @property
    def cors_origins(self) -> list[str]:
        origins = [o.strip() for o in self.allowed_origins.split(",") if o.strip()]
        return origins or ["http://localhost:3000"]

    @property
    def resolved_ffmpeg(self) -> str:
        if self.ffmpeg_bin and Path(self.ffmpeg_bin).exists():
            return self.ffmpeg_bin
        found = shutil.which("ffmpeg")
        if found:
            return found
        win_default = Path("C:/FFmpeg/bin/ffmpeg.exe")
        if win_default.exists():
            return str(win_default)
        return "ffmpeg"

    @property
    def resolved_ffprobe(self) -> str:
        if self.ffprobe_bin and Path(self.ffprobe_bin).exists():
            return self.ffprobe_bin
        found = shutil.which("ffprobe")
        if found:
            return found
        win_default = Path("C:/FFmpeg/bin/ffprobe.exe")
        if win_default.exists():
            return str(win_default)
        return "ffprobe"

    @property
    def signing_secret(self) -> str:
        if self.auth_secret:
            return self.auth_secret
        return self.app_access_key or _EPHEMERAL_SECRET


_EPHEMERAL_SECRET = os.environ.get("AUTH_SECRET") or secrets.token_hex(32)
settings = Settings()
