from app.services.framer import (
    CameraKeyframe,
    FaceObservation,
    FrameObservation,
    build_framing_filter,
    select_active_speaker_keyframes,
    smooth_centers,
)
from app.services.highlighter import compute_auto_split_ranges


def test_smooth_centers_suppresses_small_jitter():
    raw = [(0.0, 0.50), (0.5, 0.51), (1.0, 0.49), (1.5, 0.80)]
    smoothed = smooth_centers(raw, alpha=0.5, deadzone=0.03)
    assert smoothed[0][1] == 0.5
    assert smoothed[1][1] == 0.5  # inside deadzone
    assert smoothed[2][1] == 0.5  # inside deadzone
    assert smoothed[3][1] == 0.65  # moved smoothly halfway to 0.80


def test_build_framing_filters():
    fc_center, lbl1 = build_framing_filter("center_crop", 1920, 1080)
    assert "crop=1080:1920" in fc_center and lbl1 == "vframed"

    fc_blur, lbl2 = build_framing_filter("blur_bg", 1920, 1080)
    assert "gblur=sigma=28" in fc_blur and "overlay=" in fc_blur and lbl2 == "vframed"

    fc_face, lbl3 = build_framing_filter(
        "face_track",
        1920,
        1080,
        face_samples=[(0.0, 0.3), (1.0, 0.7)],
    )
    assert "crop=608:1080" in fc_face and "scale=1080:1920" in fc_face and lbl3 == "vframed"


def test_build_framing_filter_uses_hard_cut_on_speaker_switch():
    kfs = [
        CameraKeyframe(t=0.0, cx=0.25, is_cut=True, face_count=2),
        CameraKeyframe(t=2.0, cx=0.75, is_cut=True, face_count=2),
    ]
    fc, _ = build_framing_filter("face_track", 1920, 1080, face_samples=kfs)
    # Hard cut holds first x value cleanly until t=2.0 (no *(t-0.00)/ interpolation!)
    assert "if(lt(t,2.00)," in fc
    assert "*(t-" not in fc


def test_active_speaker_picks_talking_person_over_larger_silent_face():
    # Track 1 (left, smaller bbox) is talking; Track 2 (right, larger bbox) is silent
    obs = []
    for i in range(18):  # 3 seconds at 6 fps
        t = round(i / 6.0, 3)
        obs.append(
            FrameObservation(
                t=t,
                scene_cut=(i == 0),
                faces=[
                    FaceObservation(track_id=1, cx=0.28, cy=0.45, area=0.04, speech_score=0.65),
                    FaceObservation(track_id=2, cx=0.68, cy=0.45, area=0.07, speech_score=0.05),
                ],
            )
        )
    kfs = select_active_speaker_keyframes(obs, speaker_focus="auto")
    assert all(abs(k.cx - 0.28) < 0.04 for k in kfs)


def test_active_speaker_hysteresis_and_hard_cut_switch():
    # First 2.5s: Track 1 talking (with a 1-frame noise spike on Track 2 at frame 6)
    # Next 2.5s: Track 2 takes over speaking
    obs = []
    for i in range(30):  # 5 seconds at 6 fps
        t = round(i / 6.0, 3)
        if i < 15:
            s1 = 0.70
            s2 = 0.90 if i == 6 else 0.05  # single-frame spike should NOT trigger switch
        else:
            s1 = 0.05
            s2 = 0.75
        obs.append(
            FrameObservation(
                t=t,
                scene_cut=(i == 0),
                faces=[
                    FaceObservation(track_id=1, cx=0.25, cy=0.45, area=0.05, speech_score=s1),
                    FaceObservation(track_id=2, cx=0.72, cy=0.45, area=0.05, speech_score=s2),
                ],
            )
        )
    kfs = select_active_speaker_keyframes(obs, speaker_focus="auto")
    # Early frames stay locked on Track 1 (not ping-ponged by frame 6 spike)
    assert abs(kfs[6].cx - 0.25) < 0.04
    # Later frames cleanly switch to Track 2 with a hard cut
    assert abs(kfs[-1].cx - 0.72) < 0.04
    assert any(k.is_cut and abs(k.cx - 0.72) < 0.04 for k in kfs[10:])


def test_speaker_focus_left_and_right_overrides():
    obs = [
        FrameObservation(
            t=round(i / 6.0, 3),
            scene_cut=(i == 0),
            faces=[
                FaceObservation(track_id=1, cx=0.26, cy=0.45, area=0.05, speech_score=0.1),
                FaceObservation(track_id=2, cx=0.70, cy=0.45, area=0.05, speech_score=0.9),
            ],
        )
        for i in range(6)
    ]
    left_kfs = select_active_speaker_keyframes(obs, speaker_focus="left")
    right_kfs = select_active_speaker_keyframes(obs, speaker_focus="right")
    assert all(abs(k.cx - 0.26) < 0.02 for k in left_kfs)
    assert all(abs(k.cx - 0.70) < 0.02 for k in right_kfs)


def test_compute_auto_split_ranges():
    ranges = compute_auto_split_ranges(total_duration=92.0, segment_duration=30.0, max_clips=10)
    assert ranges == [(0.0, 30.0), (30.0, 60.0), (60.0, 92.0)]

    capped = compute_auto_split_ranges(total_duration=300.0, segment_duration=30.0, max_clips=3)
    assert len(capped) == 3
    assert capped[-1] == (60.0, 90.0)
