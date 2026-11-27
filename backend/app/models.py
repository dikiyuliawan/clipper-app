from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


FramingMode = Literal["face_track", "center_crop", "blur_bg"]
SpeakerFocus = Literal["auto", "left", "right"]
ProjectStatus = Literal["downloading", "ready", "error"]
ClipStatus = Literal["draft", "transcribing", "transcribed", "rendering", "rendered", "error"]
JobType = Literal["download", "transcribe", "render", "ai_suggest"]
JobStatus = Literal["queued", "running", "completed", "failed"]


class WordItem(BaseModel):
    word: str
    start: float = Field(ge=0.0)
    end: float = Field(ge=0.0)


class SubtitleSegment(BaseModel):
    id: str
    start: float = Field(ge=0.0)
    end: float = Field(ge=0.0)
    text: str
    words: list[WordItem] = Field(default_factory=list)


class SubtitleStyle(BaseModel):
    preset_id: str = "hormozi"
    font_family: str = "Montserrat"
    font_size: int = Field(default=74, ge=28, le=140)
    primary_color: str = "#FFFFFF"
    highlight_color: str = "#FACC15"
    outline_color: str = "#000000"
    outline_width: float = Field(default=5.0, ge=0.0, le=16.0)
    shadow_depth: float = Field(default=2.0, ge=0.0, le=10.0)
    background_box: bool = False
    background_color: str = "#000000"
    background_opacity: float = Field(default=0.65, ge=0.0, le=1.0)
    uppercase: bool = True
    words_per_line: int = Field(default=3, ge=1, le=8)
    position_y: float = Field(default=0.75, ge=0.1, le=0.92)
    pop_animation: bool = True
    speaker_focus: SpeakerFocus = "auto"

    @field_validator("primary_color", "highlight_color", "outline_color", "background_color")
    @classmethod
    def validate_hex_color(cls, value: str) -> str:
        v = value.strip()
        if not v.startswith("#"):
            v = f"#{v}"
        if len(v) != 7:
            raise ValueError("Color must be a 6-digit hex code like #FFFFFF")
        int(v[1:], 16)
        return v.upper()


class ProjectCreateRequest(BaseModel):
    youtube_url: str = Field(min_length=5)
    language: str = "auto"
    whisper_model: str = "small"


class ProjectOut(BaseModel):
    id: str
    source_type: str = "youtube"
    youtube_url: str = ""
    title: str
    channel: str = ""
    duration: float = 0.0
    width: int = 0
    height: int = 0
    thumbnail_url: str | None = None
    video_url: str | None = None
    language: str = "auto"
    whisper_model: str = "small"
    status: ProjectStatus
    error_message: str | None = None
    clip_count: int = 0
    created_at: str


class ClipCreateRequest(BaseModel):
    title: str = Field(default="Clip", min_length=1, max_length=140)
    start_time: float = Field(ge=0.0)
    end_time: float = Field(gt=0.0)
    framing_mode: FramingMode = "face_track"
    style: SubtitleStyle = Field(default_factory=SubtitleStyle)
    auto_transcribe: bool = True
    language: str | None = None
    whisper_model: str | None = None


class AutoSplitRequest(BaseModel):
    segment_duration: float = Field(default=30.0, ge=5.0, le=180.0)
    start_time: float = Field(default=0.0, ge=0.0)
    end_time: float | None = Field(default=None, gt=0.0)
    max_clips: int = Field(default=10, ge=1, le=50)
    framing_mode: FramingMode = "face_track"
    style: SubtitleStyle = Field(default_factory=SubtitleStyle)
    auto_transcribe: bool = False


class AiSuggestRequest(BaseModel):
    max_clips: int = Field(default=4, ge=1, le=10)
    min_duration: float = Field(default=25.0, ge=10.0, le=90.0)
    max_duration: float = Field(default=60.0, ge=15.0, le=180.0)


class SuggestedClip(BaseModel):
    title: str
    start_time: float
    end_time: float
    reason: str
    source: Literal["gemini", "heuristic"] = "heuristic"


class ClipUpdateRequest(BaseModel):
    title: str | None = None
    start_time: float | None = Field(default=None, ge=0.0)
    end_time: float | None = Field(default=None, gt=0.0)
    framing_mode: FramingMode | None = None
    style: SubtitleStyle | None = None
    words: list[WordItem] | None = None
    segments: list[SubtitleSegment] | None = None


class TranscribeClipRequest(BaseModel):
    language: str | None = None
    whisper_model: str | None = None


class ClipOut(BaseModel):
    id: str
    project_id: str
    title: str
    start_time: float
    end_time: float
    duration: float
    framing_mode: FramingMode
    style: SubtitleStyle
    words: list[WordItem] = Field(default_factory=list)
    segments: list[SubtitleSegment] = Field(default_factory=list)
    output_url: str | None = None
    status: ClipStatus
    error_message: str | None = None
    created_at: str


class JobOut(BaseModel):
    id: str
    type: JobType
    target_id: str
    status: JobStatus
    progress: float
    message: str
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: str
    updated_at: str


class AuthStatusOut(BaseModel):
    auth_required: bool
    authenticated: bool


class LoginRequest(BaseModel):
    access_key: str
