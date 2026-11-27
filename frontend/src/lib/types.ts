export type FramingMode = "face_track" | "center_crop" | "blur_bg";
export type SpeakerFocus = "auto" | "left" | "right";
export type ProjectStatus = "downloading" | "ready" | "error";
export type ClipStatus =
  | "draft"
  | "transcribing"
  | "transcribed"
  | "rendering"
  | "rendered"
  | "error";

export interface WordItem {
  word: string;
  start: number;
  end: number;
}

export interface SubtitleSegment {
  id: string;
  start: number;
  end: number;
  text: string;
  words: WordItem[];
}

export interface SubtitleStyle {
  preset_id: string;
  font_family: string;
  font_size: number;
  primary_color: string;
  highlight_color: string;
  outline_color: string;
  outline_width: number;
  shadow_depth: number;
  background_box: boolean;
  background_color: string;
  background_opacity: number;
  uppercase: boolean;
  words_per_line: number;
  position_y: number;
  pop_animation: boolean;
  speaker_focus?: SpeakerFocus;
}

export interface CameraKeyframe {
  t: number;
  cx: number;
  is_cut: boolean;
  face_count: number;
}

export interface FramingTrackResponse {
  src_w: number;
  src_h: number;
  focus: SpeakerFocus;
  keyframes: CameraKeyframe[];
}

export interface Project {
  id: string;
  source_type: string;
  youtube_url: string;
  title: string;
  channel: string;
  duration: number;
  width: number;
  height: number;
  thumbnail_url: string | null;
  video_url: string | null;
  language: string;
  whisper_model: string;
  status: ProjectStatus;
  error_message: string | null;
  clip_count: number;
  created_at: string;
}

export interface Clip {
  id: string;
  project_id: string;
  title: string;
  start_time: number;
  end_time: number;
  duration: number;
  framing_mode: FramingMode;
  style: SubtitleStyle;
  words: WordItem[];
  segments: SubtitleSegment[];
  output_url: string | null;
  status: ClipStatus;
  error_message: string | null;
  created_at: string;
}

export interface Job {
  id: string;
  type: "download" | "transcribe" | "render" | "ai_suggest";
  target_id: string;
  status: "queued" | "running" | "completed" | "failed";
  progress: number;
  message: string;
  result?: Record<string, unknown> | null;
  error?: string | null;
  created_at: string;
  updated_at: string;
}

export interface SuggestedClip {
  title: string;
  start_time: number;
  end_time: number;
  reason: string;
  source: "gemini" | "heuristic";
}

export interface HealthInfo {
  status: string;
  ffmpeg: boolean;
  auth_required: boolean;
  gemini_configured: boolean;
  whisper_default_model: string;
}
