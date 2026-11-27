from __future__ import annotations

import subprocess
import threading
import uuid
import wave
from collections.abc import Callable
from pathlib import Path

import numpy as np

from app.config import settings
from app.models import SubtitleSegment, WordItem


_MODEL_CACHE: dict[tuple[str, str, str], object] = {}
_MODEL_LOCK = threading.Lock()


def _get_whisper_model(model_size: str) -> object:
    from faster_whisper import WhisperModel

    key = (model_size, settings.whisper_device, settings.whisper_compute_type)
    with _MODEL_LOCK:
        model = _MODEL_CACHE.get(key)
        if model is None:
            model = WhisperModel(
                model_size,
                device=settings.whisper_device,
                compute_type=settings.whisper_compute_type,
            )
            _MODEL_CACHE[key] = model
        return model


def extract_clip_audio(
    video_path: Path,
    output_wav: Path,
    start_time: float,
    end_time: float,
) -> Path:
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.2, end_time - start_time)
    cmd = [
        settings.resolved_ffmpeg,
        "-y",
        "-ss",
        f"{start_time:.3f}",
        "-i",
        str(video_path),
        "-t",
        f"{duration:.3f}",
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(output_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not output_wav.exists():
        raise RuntimeError(f"FFmpeg audio extraction failed: {proc.stderr[-400:]}")
    return output_wav


def group_words_to_segments(
    words: list[WordItem],
    words_per_line: int = 3,
    pause_threshold: float = 0.55,
) -> list[SubtitleSegment]:
    if not words:
        return []
    max_words = max(1, min(8, int(words_per_line)))
    segments: list[SubtitleSegment] = []
    bucket: list[WordItem] = []

    def flush() -> None:
        if not bucket:
            return
        text = " ".join(w.word.strip() for w in bucket if w.word.strip())
        if text:
            segments.append(
                SubtitleSegment(
                    id=uuid.uuid4().hex[:8],
                    start=round(bucket[0].start, 3),
                    end=round(max(bucket[-1].end, bucket[0].start + 0.08), 3),
                    text=text,
                    words=list(bucket),
                )
            )
        bucket.clear()

    for idx, w in enumerate(words):
        if bucket:
            gap = w.start - bucket[-1].end
            prev_word = bucket[-1].word.strip()
            ends_sentence = prev_word.endswith((".", "!", "?"))
            if len(bucket) >= max_words or gap > pause_threshold or ends_sentence:
                flush()
        bucket.append(w)
        if idx == len(words) - 1:
            flush()

    return segments


def _load_wav_float32(wav_path: Path) -> np.ndarray:
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.readframes(wf.getnframes())
    if not frames:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe_clip(
    video_path: Path,
    clip_dir: Path,
    start_time: float,
    end_time: float,
    *,
    language: str = "auto",
    model_size: str | None = None,
    words_per_line: int = 3,
    progress_cb: Callable[[float, str], None] | None = None,
) -> tuple[list[WordItem], list[SubtitleSegment], str]:
    chosen_model = (model_size or settings.whisper_default_model or "small").strip()
    if chosen_model not in ("tiny", "base", "small", "medium", "large-v3"):
        chosen_model = "small"

    if progress_cb:
        progress_cb(10.0, "Extracting clip audio...")

    wav_path = clip_dir / "clip_audio.wav"
    extract_clip_audio(video_path, wav_path, start_time, end_time)
    clip_duration = max(0.5, end_time - start_time)
    audio_array = _load_wav_float32(wav_path)

    if progress_cb:
        progress_cb(22.0, f"Loading Whisper ({chosen_model}) on CPU...")

    model = _get_whisper_model(chosen_model)

    if progress_cb:
        progress_cb(32.0, "Transcribing speech with word-level timestamps...")

    lang_arg = None if not language or language == "auto" else language
    raw_segments, info = model.transcribe(  # type: ignore[attr-defined]
        audio_array,
        language=lang_arg,
        word_timestamps=True,
        vad_filter=True,
        beam_size=3,
    )

    words: list[WordItem] = []
    for seg in raw_segments:
        if getattr(seg, "words", None):
            for w in seg.words:
                token = (w.word or "").strip()
                if not token:
                    continue
                w_start = max(0.0, min(clip_duration, float(w.start)))
                w_end = max(w_start + 0.05, min(clip_duration, float(w.end)))
                words.append(WordItem(word=token, start=round(w_start, 3), end=round(w_end, 3)))
        else:
            text = (seg.text or "").strip()
            if text:
                tokens = text.split()
                seg_start = max(0.0, float(seg.start))
                seg_end = max(seg_start + 0.2, min(clip_duration, float(seg.end)))
                step = (seg_end - seg_start) / max(1, len(tokens))
                for i, tok in enumerate(tokens):
                    ws = seg_start + i * step
                    we = ws + step
                    words.append(WordItem(word=tok, start=round(ws, 3), end=round(we, 3)))

        if progress_cb:
            pct = 32.0 + min(62.0, (float(seg.end) / clip_duration) * 62.0)
            progress_cb(pct, f"Transcribing... ({float(seg.end):.1f}s / {clip_duration:.1f}s)")

    wav_path.unlink(missing_ok=True)
    segments = group_words_to_segments(words, words_per_line=words_per_line)
    detected_lang = getattr(info, "language", lang_arg or "auto") or "auto"

    if progress_cb:
        progress_cb(96.0, f"Generated {len(words)} words ({detected_lang})")

    return words, segments, detected_lang
