from __future__ import annotations

import json
import re
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yt_dlp

from app.config import settings


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text).strip()


def probe_media(video_path: Path) -> dict[str, Any]:
    cmd = [
        settings.resolved_ffprobe,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(res.stdout or "{}")
    duration = float(data.get("format", {}).get("duration") or 0.0)
    width = 0
    height = 0
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video":
            width = int(stream.get("width") or 0)
            height = int(stream.get("height") or 0)
            if duration <= 0 and stream.get("duration"):
                duration = float(stream["duration"])
            break
    return {"duration": round(duration, 3), "width": width, "height": height}


def extract_thumbnail(video_path: Path, output_jpg: Path, duration: float = 0.0) -> Path | None:
    seek_at = min(2.0, max(0.0, duration * 0.15)) if duration > 0 else 1.0
    cmd = [
        settings.resolved_ffmpeg,
        "-y",
        "-ss",
        f"{seek_at:.2f}",
        "-i",
        str(video_path),
        "-vframes",
        "1",
        "-q:v",
        "3",
        str(output_jpg),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode == 0 and output_jpg.exists():
        return output_jpg
    return None


def _base_ydl_opts() -> dict[str, Any]:
    opts: dict[str, Any] = {
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "no_color": True,
        "continuedl": True,
        "retries": 15,
        "fragment_retries": 15,
        "file_access_retries": 5,
        "socket_timeout": 30,
        "http_chunk_size": 10 * 1024 * 1024,  # 10 MB chunks reduce YouTube mid-stream resets
        "ffmpeg_location": str(Path(settings.resolved_ffmpeg).parent),
    }
    if settings.ytdlp_cookies_path and Path(settings.ytdlp_cookies_path).exists():
        opts["cookiefile"] = settings.ytdlp_cookies_path
    if settings.ytdlp_proxy:
        opts["proxy"] = settings.ytdlp_proxy
    return opts


def download_youtube_video(
    url: str,
    project_dir: Path,
    progress_cb: Callable[[float, str], None] | None = None,
) -> dict[str, Any]:
    project_dir.mkdir(parents=True, exist_ok=True)
    outtmpl = str(project_dir / "source.%(ext)s")

    def hook(d: dict[str, Any]) -> None:
        if not progress_cb:
            return
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            pct = (downloaded / total * 82.0) if total else 20.0
            speed = d.get("_speed_str", "").strip()
            msg = f"Downloading video... {pct:.0f}%" + (f" ({speed})" if speed else "")
            progress_cb(min(85.0, max(5.0, pct)), msg)
        elif status == "finished":
            progress_cb(88.0, "Merging video & audio streams...")

    opts = _base_ydl_opts()
    opts.update(
        {
            "format": (
                "bestvideo[height<=1080][vcodec^=avc][ext=mp4]+bestaudio[ext=m4a]/"
                "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/"
                "bestvideo[height<=1080]+bestaudio/best[ext=mp4]/best"
            ),
            "merge_output_format": "mp4",
            "outtmpl": outtmpl,
            "writethumbnail": True,
            "progress_hooks": [hook],
            "postprocessors": [
                {"key": "FFmpegVideoConvertor", "preferedformat": "mp4"},
            ],
        }
    )

    if progress_cb:
        progress_cb(4.0, "Fetching YouTube metadata...")

    max_attempts = 3
    info: dict[str, Any] | None = None
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
            break
        except Exception as exc:
            last_exc = exc
            cleaned = _strip_ansi(str(exc))
            is_transient = any(
                token in cleaned.lower()
                for token in (
                    "connectionreseterror",
                    "connection broken",
                    "10054",
                    "timed out",
                    "remote end closed",
                    "temporarily unavailable",
                    "incomplete read",
                )
            )
            if is_transient and attempt < max_attempts:
                if progress_cb:
                    progress_cb(15.0, f"Koneksi terputus, melanjutkan download (percobaan {attempt + 1}/{max_attempts})...")
                time.sleep(2 * attempt)
                continue
            raise RuntimeError(cleaned) from exc

    if info is None:
        raise RuntimeError(_strip_ansi(str(last_exc or "Failed to download video.")))

    video_path = project_dir / "source.mp4"
    if not video_path.exists():
        candidates = sorted(
            [p for p in project_dir.glob("source.*") if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")],
            key=lambda p: p.stat().st_size,
            reverse=True,
        )
        if not candidates:
            raise RuntimeError("Downloaded video file not found.")
        video_path = candidates[0]

    if progress_cb:
        progress_cb(93.0, "Analyzing video properties...")

    media = probe_media(video_path)
    duration = media["duration"] or float(info.get("duration") or 0.0)
    width = media["width"] or int(info.get("width") or 0)
    height = media["height"] or int(info.get("height") or 0)

    thumb_path = project_dir / "thumbnail.jpg"
    raw_thumbs = [
        p for p in project_dir.glob("source.*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    ]
    if raw_thumbs:
        raw_thumb = raw_thumbs[0]
        if raw_thumb.suffix.lower() in (".jpg", ".jpeg"):
            raw_thumb.replace(thumb_path)
        else:
            subprocess.run(
                [settings.resolved_ffmpeg, "-y", "-i", str(raw_thumb), str(thumb_path)],
                capture_output=True,
            )
            raw_thumb.unlink(missing_ok=True)
    if not thumb_path.exists():
        extract_thumbnail(video_path, thumb_path, duration)

    return {
        "title": (info.get("title") or "YouTube Video").strip(),
        "channel": (info.get("uploader") or info.get("channel") or "").strip(),
        "duration": duration,
        "width": width,
        "height": height,
        "video_path": str(video_path),
        "thumbnail_path": str(thumb_path) if thumb_path.exists() else None,
    }


_VTT_TIME_RE = re.compile(
    r"(?:(\d{2}):)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d{2}):)?(\d{2}):(\d{2})[.,](\d{3})"
)


def _vtt_ts_to_sec(h: str | None, m: str, s: str, ms: str) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def fetch_fast_transcript(url: str, project_dir: Path) -> list[dict[str, Any]]:
    if not url:
        return []
    subs_dir = project_dir / "yt_subs"
    subs_dir.mkdir(parents=True, exist_ok=True)
    opts = _base_ydl_opts()
    opts.update(
        {
            "skip_download": True,
            "writesubtitles": True,
            "writeautomaticsub": True,
            "subtitleslangs": ["id", "en", "en-US"],
            "subtitlesformat": "vtt",
            "outtmpl": str(subs_dir / "captions.%(ext)s"),
        }
    )
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(url, download=True)
    except Exception:
        return []

    vtt_files = sorted(subs_dir.glob("*.vtt"))
    if not vtt_files:
        return []

    text = vtt_files[0].read_text(encoding="utf-8", errors="ignore")
    entries: list[dict[str, Any]] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = _VTT_TIME_RE.search(lines[i])
        if m:
            start = _vtt_ts_to_sec(m.group(1), m.group(2), m.group(3), m.group(4))
            end = _vtt_ts_to_sec(m.group(5), m.group(6), m.group(7), m.group(8))
            i += 1
            buf: list[str] = []
            while i < len(lines) and lines[i].strip():
                cleaned = re.sub(r"<[^>]+>", "", lines[i]).strip()
                if cleaned:
                    buf.append(cleaned)
                i += 1
            joined = " ".join(buf).strip()
            if joined and (not entries or entries[-1]["text"] != joined):
                entries.append({"start": round(start, 2), "end": round(end, 2), "text": joined})
        else:
            i += 1
    return entries
