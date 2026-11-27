from __future__ import annotations

import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import MODELS_DIR, settings
from app.models import FramingMode, SpeakerFocus
from app.services.youtube import probe_media


TARGET_W = 1080
TARGET_H = 1920
YUNET_MODEL_PATH = MODELS_DIR / "face_detection_yunet_2023mar.onnx"


@dataclass
class CameraKeyframe:
    t: float
    cx: float
    is_cut: bool = False
    face_count: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "t": round(float(self.t), 3),
            "cx": round(max(0.0, min(1.0, float(self.cx))), 4),
            "is_cut": bool(self.is_cut),
            "face_count": int(self.face_count),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CameraKeyframe:
        return cls(
            t=float(data.get("t", 0.0)),
            cx=float(data.get("cx", 0.5)),
            is_cut=bool(data.get("is_cut", False)),
            face_count=int(data.get("face_count", 1)),
        )


@dataclass
class FaceObservation:
    track_id: int
    cx: float
    cy: float
    area: float
    speech_score: float


@dataclass
class FrameObservation:
    t: float
    scene_cut: bool
    faces: list[FaceObservation]


def smooth_centers(
    raw_centers: list[tuple[float, float]],
    *,
    alpha: float = 0.25,
    deadzone: float = 0.035,
) -> list[tuple[float, float]]:
    if not raw_centers:
        return []
    smoothed: list[tuple[float, float]] = []
    current = max(0.0, min(1.0, float(raw_centers[0][1])))
    smoothed.append((float(raw_centers[0][0]), round(current, 4)))

    for t, target in raw_centers[1:]:
        clamped = max(0.0, min(1.0, float(target)))
        if abs(clamped - current) > deadzone:
            current = current + alpha * (clamped - current)
        smoothed.append((float(t), round(current, 4)))
    return smoothed


def select_active_speaker_keyframes(
    observations: list[FrameObservation],
    *,
    speaker_focus: SpeakerFocus = "auto",
    window_radius: int = 4,
    min_dwell_seconds: float = 1.5,
    switch_ratio: float = 1.25,
    switch_margin: float = 0.08,
    confirm_frames: int = 3,
    smooth_alpha: float = 0.24,
    deadzone: float = 0.03,
) -> list[CameraKeyframe]:
    """
    Non-causal (bidirectional lookahead) active-speaker camera selector.
    - Hard-cuts on scene cuts or speaker switches (never drifts across empty space between 2 people).
    - Smoothly follows subtle head movements while staying on the same speaker.
    - Applies hysteresis & minimum dwell time to prevent rapid ping-ponging.
    """
    if not observations:
        return [CameraKeyframe(t=0.0, cx=0.5, is_cut=True, face_count=0)]

    # Split timeline into continuous shots at scene cuts
    shots: list[list[FrameObservation]] = []
    for obs in observations:
        if not shots or obs.scene_cut:
            shots.append([obs])
        else:
            shots[-1].append(obs)

    keyframes: list[CameraKeyframe] = []
    global_last_cx = 0.5

    for shot_idx, shot in enumerate(shots):
        n = len(shot)
        # Precompute centered rolling speech score per (frame_index, track_id) within this shot
        rolling_scores: list[dict[int, float]] = []
        for i in range(n):
            lo = max(0, i - window_radius)
            hi = min(n, i + window_radius + 1)
            sums: dict[int, float] = {}
            counts: dict[int, int] = {}
            for j in range(lo, hi):
                for f in shot[j].faces:
                    sums[f.track_id] = sums.get(f.track_id, 0.0) + f.speech_score
                    counts[f.track_id] = counts.get(f.track_id, 0) + 1
            rolling_scores.append({tid: sums[tid] / counts[tid] for tid in sums})

        active_track_id: int | None = None
        last_switch_t = shot[0].t - min_dwell_seconds
        candidate_track_id: int | None = None
        candidate_streak = 0
        current_cx = global_last_cx

        for i, obs in enumerate(shot):
            faces = obs.faces
            face_count = len(faces)
            is_shot_start = i == 0 and shot_idx > 0
            is_cut = is_shot_start

            if face_count == 0:
                keyframes.append(
                    CameraKeyframe(t=obs.t, cx=current_cx, is_cut=False, face_count=0)
                )
                continue

            if face_count == 1:
                chosen = faces[0]
            elif speaker_focus == "left":
                chosen = min(faces, key=lambda f: f.cx)
            elif speaker_focus == "right":
                chosen = max(faces, key=lambda f: f.cx)
            else:
                # Active speaker selection using bidirectional rolling mouth/jaw activity
                scores = rolling_scores[i]
                by_tid = {f.track_id: f for f in faces}

                if active_track_id is None or active_track_id not in by_tid:
                    # Pick the most active speaker in the local window (tie-break by face area)
                    chosen = max(
                        faces,
                        key=lambda f: (round(scores.get(f.track_id, 0.0), 4), f.area),
                    )
                    candidate_track_id = None
                    candidate_streak = 0
                else:
                    curr_face = by_tid[active_track_id]
                    curr_score = scores.get(active_track_id, 0.0)
                    others = [f for f in faces if f.track_id != active_track_id]
                    best_other = max(
                        others,
                        key=lambda f: (scores.get(f.track_id, 0.0), f.area),
                    )
                    best_other_score = scores.get(best_other.track_id, 0.0)

                    significantly_higher = best_other_score > (curr_score * switch_ratio + switch_margin)
                    can_switch = (obs.t - last_switch_t) >= min_dwell_seconds

                    if significantly_higher and can_switch:
                        if candidate_track_id == best_other.track_id:
                            candidate_streak += 1
                        else:
                            candidate_track_id = best_other.track_id
                            candidate_streak = 1

                        if candidate_streak >= confirm_frames:
                            chosen = best_other
                            candidate_track_id = None
                            candidate_streak = 0
                        else:
                            chosen = curr_face
                    else:
                        candidate_track_id = None
                        candidate_streak = 0
                        chosen = curr_face

            switched_speaker = active_track_id is not None and chosen.track_id != active_track_id
            big_jump = abs(chosen.cx - current_cx) > 0.17

            if i == 0 or switched_speaker or (is_shot_start and big_jump):
                # Hard cut directly onto speaker (no drifting through empty center gap)
                current_cx = max(0.0, min(1.0, chosen.cx))
                is_cut = True if (shot_idx > 0 or switched_speaker or i == 0) else False
                if switched_speaker or active_track_id is None:
                    last_switch_t = obs.t
            else:
                # Same speaker: gentle deadzone + EMA smoothing
                if abs(chosen.cx - current_cx) > deadzone:
                    current_cx = current_cx + smooth_alpha * (chosen.cx - current_cx)
                is_cut = False

            active_track_id = chosen.track_id
            global_last_cx = current_cx
            keyframes.append(
                CameraKeyframe(
                    t=round(obs.t, 3),
                    cx=round(max(0.0, min(1.0, current_cx)), 4),
                    is_cut=is_cut,
                    face_count=face_count,
                )
            )

    return keyframes


def _extract_normalized_patch(
    gray: Any,
    cx: float,
    cy: float,
    w: float,
    h: float,
    out_size: tuple[int, int],
) -> Any | None:
    import cv2
    import numpy as np

    img_h, img_w = gray.shape[:2]
    x1 = max(0, int(round(cx - w / 2.0)))
    y1 = max(0, int(round(cy - h / 2.0)))
    x2 = min(img_w, int(round(cx + w / 2.0)))
    y2 = min(img_h, int(round(cy + h / 2.0)))
    if x2 - x1 < 4 or y2 - y1 < 4:
        return None
    crop = gray[y1:y2, x1:x2]
    resized = cv2.resize(crop, out_size, interpolation=cv2.INTER_AREA)
    blurred = cv2.GaussianBlur(resized, (3, 3), 0).astype(np.float32)
    # Lighting-invariant normalization so flicker doesn't look like lip motion
    mean = float(np.mean(blurred))
    std = float(np.std(blurred))
    return (blurred - mean) / max(std, 8.0)


def detect_face_keyframes(
    video_path: Path,
    start_time: float,
    end_time: float,
    *,
    sample_fps: float = 6.0,
    speaker_focus: SpeakerFocus = "auto",
) -> list[CameraKeyframe]:
    import cv2
    import numpy as np

    duration = max(0.5, end_time - start_time)
    step = 1.0 / max(1.0, sample_fps)

    with tempfile.TemporaryDirectory(prefix="clipper_face_") as tmpdir:
        proxy_path = Path(tmpdir) / "analysis.mp4"
        cmd = [
            settings.resolved_ffmpeg,
            "-y",
            "-ss",
            f"{start_time:.3f}",
            "-t",
            f"{duration:.3f}",
            "-i",
            str(video_path),
            "-an",
            "-vf",
            f"fps={sample_fps:.2f},scale=640:-2:flags=fast_bilinear",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "26",
            "-pix_fmt",
            "yuv420p",
            str(proxy_path),
        ]
        proc = subprocess.run(cmd, capture_output=True)
        target_path = proxy_path if (proc.returncode == 0 and proxy_path.exists()) else video_path
        use_proxy = target_path == proxy_path

        cap = cv2.VideoCapture(str(target_path))
        if not cap.isOpened():
            return [CameraKeyframe(t=0.0, cx=0.5, is_cut=True, face_count=0)]

        try:
            fps = cap.get(cv2.CAP_PROP_FPS) or sample_fps
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            if width <= 0:
                return [CameraKeyframe(t=0.0, cx=0.5, is_cut=True, face_count=0)]

            yunet = None
            if YUNET_MODEL_PATH.exists() and hasattr(cv2, "FaceDetectorYN_create"):
                try:
                    yunet = cv2.FaceDetectorYN_create(
                        str(YUNET_MODEL_PATH),
                        "",
                        (320, 320),
                        0.52,
                        0.3,
                        5000,
                    )
                except Exception:
                    yunet = None

            haar_detector = None
            if yunet is None and hasattr(cv2, "CascadeClassifier"):
                cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
                if cascade_path.exists():
                    haar_detector = cv2.CascadeClassifier(str(cascade_path))

            observations: list[FrameObservation] = []
            prev_tiny_gray = None
            next_track_id = 1
            # Active tracks: tid -> {cx, cy, last_seen, mouth_patch, upper_patch}
            active_tracks: dict[int, dict[str, Any]] = {}

            def _process_frame(frame: Any, frame_idx: int, t_rel: float) -> None:
                nonlocal prev_tiny_gray, next_track_id, active_tracks
                scale = 640.0 / max(1, frame.shape[1])
                small = cv2.resize(frame, (0, 0), fx=scale, fy=scale) if scale < 1.0 else frame
                sh, sw = small.shape[:2]
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

                # Scene-cut detection on 64x36 thumbnail
                tiny = cv2.resize(gray, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32)
                scene_cut = False
                if prev_tiny_gray is not None:
                    diff_score = float(np.mean(np.abs(tiny - prev_tiny_gray)))
                    if diff_score > 24.0:
                        scene_cut = True
                        active_tracks = {}
                prev_tiny_gray = tiny

                raw_faces: list[dict[str, Any]] = []
                if yunet is not None:
                    yunet.setInputSize((sw, sh))
                    _, faces = yunet.detect(small)
                    if faces is not None:
                        for f in faces:
                            fx, fy, fw, fh = float(f[0]), float(f[1]), float(f[2]), float(f[3])
                            if fw / float(sw) < 0.038 or fh < 16:
                                continue
                            # YuNet landmarks: right_mouth=(10,11), left_mouth=(12,13)
                            rm_x, rm_y = float(f[10]), float(f[11])
                            lm_x, lm_y = float(f[12]), float(f[13])
                            if fx <= rm_x <= fx + fw and fx <= lm_x <= fx + fw:
                                mx = (rm_x + lm_x) / 2.0
                                my = (rm_y + lm_y) / 2.0 + fh * 0.06
                            else:
                                mx = fx + fw * 0.5
                                my = fy + fh * 0.78

                            raw_faces.append(
                                {
                                    "cx": max(0.0, min(1.0, (fx + fw / 2.0) / float(sw))),
                                    "cy": max(0.0, min(1.0, (fy + fh / 2.0) / float(sh))),
                                    "area": (fw * fh) / float(sw * sh),
                                    "mouth_patch": _extract_normalized_patch(
                                        gray, mx, my, fw * 0.62, fh * 0.42, (40, 28)
                                    ),
                                    "upper_patch": _extract_normalized_patch(
                                        gray, fx + fw * 0.5, fy + fh * 0.28, fw * 0.65, fh * 0.34, (36, 20)
                                    ),
                                }
                            )
                elif haar_detector is not None:
                    faces = haar_detector.detectMultiScale(
                        gray,
                        scaleFactor=1.12,
                        minNeighbors=4,
                        minSize=(28, 28),
                    )
                    for (fx, fy, fw, fh) in faces:
                        if fw / float(sw) < 0.038:
                            continue
                        raw_faces.append(
                            {
                                "cx": max(0.0, min(1.0, (fx + fw / 2.0) / float(sw))),
                                "cy": max(0.0, min(1.0, (fy + fh / 2.0) / float(sh))),
                                "area": (fw * fh) / float(sw * sh),
                                "mouth_patch": _extract_normalized_patch(
                                    gray, fx + fw * 0.5, fy + fh * 0.78, fw * 0.62, fh * 0.42, (40, 28)
                                ),
                                "upper_patch": _extract_normalized_patch(
                                    gray, fx + fw * 0.5, fy + fh * 0.28, fw * 0.65, fh * 0.34, (36, 20)
                                ),
                            }
                        )

                # Associate detections to persistent tracks within this shot
                used_tids: set[int] = set()
                frame_faces: list[FaceObservation] = []
                for det in raw_faces:
                    best_tid: int | None = None
                    best_dist = 0.16
                    for tid, tr in active_tracks.items():
                        if tid in used_tids:
                            continue
                        dist = ((det["cx"] - tr["cx"]) ** 2 + (det["cy"] - tr["cy"]) ** 2) ** 0.5
                        if dist < best_dist:
                            best_dist = dist
                            best_tid = tid

                    if best_tid is None:
                        tid = next_track_id
                        next_track_id += 1
                        speech_score = 0.0
                    else:
                        tid = best_tid
                        prev_tr = active_tracks[tid]
                        mouth_diff = 0.0
                        upper_diff = 0.0
                        if det["mouth_patch"] is not None and prev_tr.get("mouth_patch") is not None:
                            mouth_diff = float(np.mean(np.abs(det["mouth_patch"] - prev_tr["mouth_patch"])))
                        if det["upper_patch"] is not None and prev_tr.get("upper_patch") is not None:
                            upper_diff = float(np.mean(np.abs(det["upper_patch"] - prev_tr["upper_patch"])))
                        # Compensate silent head-nodding motion by subtracting part of upper-head diff
                        speech_score = max(0.0, mouth_diff - 0.35 * upper_diff)

                    used_tids.add(tid)
                    active_tracks[tid] = {
                        "cx": det["cx"],
                        "cy": det["cy"],
                        "last_seen": frame_idx,
                        "mouth_patch": det["mouth_patch"],
                        "upper_patch": det["upper_patch"],
                    }
                    frame_faces.append(
                        FaceObservation(
                            track_id=tid,
                            cx=det["cx"],
                            cy=det["cy"],
                            area=det["area"],
                            speech_score=round(speech_score, 4),
                        )
                    )

                # Retire stale tracks not seen for > 4 frames
                stale = [tid for tid, tr in active_tracks.items() if frame_idx - tr["last_seen"] > 4]
                for tid in stale:
                    active_tracks.pop(tid, None)

                observations.append(FrameObservation(t=round(t_rel, 3), scene_cut=scene_cut, faces=frame_faces))

            if use_proxy:
                idx = 0
                while True:
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        break
                    _process_frame(frame, idx, idx * step)
                    idx += 1
            else:
                idx = 0
                t_rel = 0.0
                while t_rel <= duration + 1e-6:
                    abs_t = start_time + t_rel
                    cap.set(cv2.CAP_PROP_POS_FRAMES, int(abs_t * fps))
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        break
                    _process_frame(frame, idx, t_rel)
                    idx += 1
                    t_rel += step

            return select_active_speaker_keyframes(observations, speaker_focus=speaker_focus)
        finally:
            cap.release()


def detect_face_centers(
    video_path: Path,
    start_time: float,
    end_time: float,
    sample_fps: float = 6.0,
    speaker_focus: SpeakerFocus = "auto",
) -> list[tuple[float, float]]:
    keyframes = detect_face_keyframes(
        video_path,
        start_time,
        end_time,
        sample_fps=sample_fps,
        speaker_focus=speaker_focus,
    )
    return [(k.t, k.cx) for k in keyframes]


def get_or_compute_framing_track(
    source_video: Path,
    clip_dir: Path,
    *,
    start_time: float,
    end_time: float,
    speaker_focus: SpeakerFocus = "auto",
    force_refresh: bool = False,
) -> dict[str, Any]:
    clip_dir.mkdir(parents=True, exist_ok=True)
    cache_file = clip_dir / f"framing_{start_time:.2f}_{end_time:.2f}_{speaker_focus}.json"

    if not force_refresh and cache_file.exists():
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("keyframes"):
                return data
        except Exception:
            pass

    media = probe_media(source_video)
    src_w = int(media.get("width") or 1920)
    src_h = int(media.get("height") or 1080)

    keyframes = detect_face_keyframes(
        source_video,
        start_time,
        end_time,
        sample_fps=6.0,
        speaker_focus=speaker_focus,
    )
    payload = {
        "src_w": src_w,
        "src_h": src_h,
        "focus": speaker_focus,
        "keyframes": [k.to_dict() for k in keyframes],
    }
    cache_file.write_text(json.dumps(payload), encoding="utf-8")
    return payload


def _normalize_samples(
    samples: list[tuple[float, float]] | list[CameraKeyframe],
) -> list[CameraKeyframe]:
    out: list[CameraKeyframe] = []
    for item in samples:
        if isinstance(item, CameraKeyframe):
            out.append(item)
        else:
            out.append(CameraKeyframe(t=float(item[0]), cx=float(item[1]), is_cut=False))
    return out


def _compress_crop_segments(
    samples: list[tuple[float, float]] | list[CameraKeyframe],
    src_w: int,
    crop_w: int,
    min_px_delta: int = 16,
) -> list[tuple[float, int, bool]]:
    max_x = max(0, src_w - crop_w)
    normalized = _normalize_samples(samples)
    if not normalized or max_x == 0:
        return [(0.0, max_x // 2, True)]

    segments: list[tuple[float, int, bool]] = []
    for kf in normalized:
        target_x = int(round(kf.cx * src_w - crop_w / 2.0))
        target_x = max(0, min(max_x, target_x))
        if not segments:
            segments.append((round(kf.t, 2), target_x, True))
        elif kf.is_cut and abs(target_x - segments[-1][1]) >= 8:
            # Always preserve scene cuts & speaker switches
            segments.append((round(kf.t, 2), target_x, True))
        elif abs(target_x - segments[-1][1]) >= min_px_delta:
            segments.append((round(kf.t, 2), target_x, False))
    return segments


def _build_piecewise_x_expr(segments: list[tuple[float, int, bool]]) -> str:
    if len(segments) <= 1:
        return str(segments[0][1] if segments else 0)

    # Cap to at most 45 keyframes while prioritizing hard cuts
    if len(segments) > 45:
        cuts = [s for s in segments if s[2]]
        if len(cuts) >= 40:
            stride = max(1, len(cuts) // 40)
            segments = cuts[::stride]
        else:
            stride = max(1, len(segments) // 45)
            sampled = segments[::stride]
            merged = {s[0]: s for s in sampled}
            for c in cuts:
                merged[c[0]] = c
            segments = [merged[k] for k in sorted(merged)]

    expr = str(segments[-1][1])
    for idx in range(len(segments) - 2, -1, -1):
        t_curr, x_curr, _ = segments[idx]
        t_next, x_next, next_is_cut = segments[idx + 1]
        dt = max(0.05, round(t_next - t_curr, 2))
        dx = x_next - x_curr
        if next_is_cut or dx == 0:
            # Hard cut: hold x_curr cleanly until t_next, then snap directly to x_next
            interp = str(x_curr)
        else:
            # Smooth linear pan while following the same speaker
            interp = f"{x_curr}+({dx})*(t-{t_curr:.2f})/{dt:.2f}"
        expr = f"if(lt(t,{t_next:.2f}),{interp},{expr})"
    return expr


def build_framing_filter(
    mode: FramingMode,
    src_w: int,
    src_h: int,
    face_samples: list[tuple[float, float]] | list[CameraKeyframe] | None = None,
) -> tuple[str, str]:
    """
    Returns (filter_complex_snippet, output_pad_label) producing 1080x1920 frames.
    """
    if mode == "blur_bg":
        fc = (
            "[0:v]split=2[bg_raw][fg_raw];"
            f"[bg_raw]scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=increase,"
            f"crop={TARGET_W}:{TARGET_H},gblur=sigma=28,eq=brightness=-0.12[bg_blur];"
            f"[fg_raw]scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=decrease[fg_fit];"
            "[bg_blur][fg_fit]overlay=(W-w)/2:(H-h)/2,setsar=1[vframed]"
        )
        return fc, "vframed"

    if mode == "face_track" and src_w > 0 and src_h > 0:
        crop_w = int(round(src_h * TARGET_W / TARGET_H))
        crop_w = max(2, min(src_w, crop_w - (crop_w % 2)))
        if src_w > crop_w + 16 and face_samples:
            segments = _compress_crop_segments(face_samples, src_w, crop_w)
            x_expr = _build_piecewise_x_expr(segments)
            fc = (
                f"[0:v]crop={crop_w}:{src_h}:'{x_expr}':0,"
                f"scale={TARGET_W}:{TARGET_H}:flags=lanczos,setsar=1[vframed]"
            )
            return fc, "vframed"

    # Default / center_crop (also safe fallback for already-portrait videos)
    fc = (
        f"[0:v]scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={TARGET_W}:{TARGET_H}:(iw-{TARGET_W})/2:(ih-{TARGET_H})/2,setsar=1[vframed]"
    )
    return fc, "vframed"
