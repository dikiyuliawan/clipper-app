from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path

from app.config import FONTS_DIR, settings
from app.models import FramingMode, SubtitleStyle, WordItem
from app.services.framer import (
    CameraKeyframe,
    build_framing_filter,
    get_or_compute_framing_track,
)
from app.services.subtitle_ass import generate_ass_content
from app.services.youtube import probe_media


def _escape_ffmpeg_filter_path(path: Path) -> str:
    raw = str(path).replace("\\", "/")
    return raw.replace(":", r"\:").replace("'", r"\'")


def _resolve_fonts_dir_for_filter(cwd: Path) -> str:
    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        rel = os.path.relpath(FONTS_DIR, cwd).replace("\\", "/")
        return rel
    except ValueError:
        return _escape_ffmpeg_filter_path(FONTS_DIR)


def ensure_clip_preview_mp4(
    source_video: Path,
    clip_dir: Path,
    start_time: float,
    end_time: float,
) -> Path:
    """
    Generate a lightweight, universally playable H.264 720p preview clip starting at 0.0s.
    Avoids browser AV1/large-file range-seek stalls on long YouTube videos.
    """
    clip_dir.mkdir(parents=True, exist_ok=True)
    duration = max(0.5, end_time - start_time)
    stamp = f"{start_time:.2f}_{end_time:.2f}"
    preview_mp4 = clip_dir / f"preview_{stamp}.mp4"
    if preview_mp4.exists() and preview_mp4.stat().st_size > 1024:
        return preview_mp4

    # Remove stale preview files if start/end changed
    for old in clip_dir.glob("preview_*.mp4"):
        old.unlink(missing_ok=True)

    tmp_out = clip_dir / f"preview_{stamp}.tmp.mp4"
    cmd = [
        settings.resolved_ffmpeg,
        "-y",
        "-ss",
        f"{start_time:.3f}",
        "-t",
        f"{duration:.3f}",
        "-i",
        str(source_video.resolve()),
        "-vf",
        "scale=-2:min(720\\,ih):flags=fast_bilinear",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "26",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(tmp_out.resolve()),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not tmp_out.exists():
        tmp_out.unlink(missing_ok=True)
        raise RuntimeError(f"Preview generation failed: {proc.stderr[-400:]}")
    tmp_out.replace(preview_mp4)
    return preview_mp4


def render_clip_mp4(
    source_video: Path,
    clip_dir: Path,
    *,
    start_time: float,
    end_time: float,
    framing_mode: FramingMode,
    style: SubtitleStyle,
    words: list[WordItem],
    progress_cb: Callable[[float, str], None] | None = None,
) -> Path:
    clip_dir.mkdir(parents=True, exist_ok=True)
    duration = max(0.5, end_time - start_time)

    if progress_cb:
        progress_cb(6.0, "Inspecting source video...")

    media = probe_media(source_video)
    src_w = int(media.get("width") or 1920)
    src_h = int(media.get("height") or 1080)

    face_samples = None
    if framing_mode == "face_track":
        if progress_cb:
            progress_cb(12.0, f"Tracking active speaker ({style.speaker_focus})...")
        track = get_or_compute_framing_track(
            source_video,
            clip_dir,
            start_time=start_time,
            end_time=end_time,
            speaker_focus=style.speaker_focus,
        )
        face_samples = [CameraKeyframe.from_dict(k) for k in track.get("keyframes", [])]

    if progress_cb:
        progress_cb(26.0, "Generating ASS subtitles...")

    ass_path = clip_dir / "subtitles.ass"
    has_subtitles = len(words) > 0
    if has_subtitles:
        ass_content = generate_ass_content(words, style)
        ass_path.write_text(ass_content, encoding="utf-8")

    framing_fc, framed_label = build_framing_filter(framing_mode, src_w, src_h, face_samples)

    if has_subtitles:
        fonts_dir_arg = _resolve_fonts_dir_for_filter(clip_dir)
        filter_complex = f"{framing_fc};[{framed_label}]ass=subtitles.ass:fontsdir='{fonts_dir_arg}'[vout]"
    else:
        filter_complex = f"{framing_fc};[{framed_label}]null[vout]"

    output_mp4 = clip_dir / "output.mp4"
    cmd = [
        settings.resolved_ffmpeg,
        "-y",
        "-ss",
        f"{start_time:.3f}",
        "-t",
        f"{duration:.3f}",
        "-i",
        str(source_video.resolve()),
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
        "-map",
        "0:a?",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        "-progress",
        "pipe:1",
        "-nostats",
        str(output_mp4.resolve()),
    ]

    if progress_cb:
        progress_cb(32.0, "Rendering 1080x1920 vertical video (FFmpeg)...")

    stderr_log_path = clip_dir / "ffmpeg_render.log"
    with stderr_log_path.open("w+", encoding="utf-8", errors="replace") as stderr_file:
        proc = subprocess.Popen(
            cmd,
            cwd=str(clip_dir),
            stdout=subprocess.PIPE,
            stderr=stderr_file,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        assert proc.stdout is not None
        total_us = max(1.0, duration * 1_000_000.0)
        for line in proc.stdout:
            line = line.strip()
            if line.startswith("out_time_us="):
                raw_val = line.split("=", 1)[1].strip()
                if raw_val.isdigit():
                    ratio = min(1.0, int(raw_val) / total_us)
                    if progress_cb:
                        pct = 32.0 + ratio * 65.0
                        progress_cb(pct, f"Rendering MP4... {ratio * 100:.0f}%")
            elif line == "progress=end":
                if progress_cb:
                    progress_cb(98.0, "Finalizing MP4...")

        ret = proc.wait()
        stderr_file.seek(0)
        stderr_out = stderr_file.read()

    if ret != 0 or not output_mp4.exists():
        raise RuntimeError(f"FFmpeg render failed (code {ret}): {stderr_out[-600:]}")

    return output_mp4
