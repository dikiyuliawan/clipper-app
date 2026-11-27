import { SubtitleSegment, SubtitleStyle, WordItem } from "./types";

export interface StylePreset {
  id: string;
  name: string;
  tagline: string;
  style: SubtitleStyle;
}

export const SUBTITLE_PRESETS: StylePreset[] = [
  {
    id: "hormozi",
    name: "Hormozi Bold",
    tagline: "Kuning aktif, outline tebal, punchy",
    style: {
      preset_id: "hormozi",
      font_family: "Montserrat",
      font_size: 76,
      primary_color: "#FFFFFF",
      highlight_color: "#FACC15",
      outline_color: "#000000",
      outline_width: 6,
      shadow_depth: 2,
      background_box: false,
      background_color: "#000000",
      background_opacity: 0.65,
      uppercase: true,
      words_per_line: 3,
      position_y: 0.74,
      pop_animation: true,
    },
  },
  {
    id: "tiktok_neon",
    name: "TikTok Neon",
    tagline: "Cyan elektrik & gaya modern",
    style: {
      preset_id: "tiktok_neon",
      font_family: "Poppins",
      font_size: 70,
      primary_color: "#F8FAFC",
      highlight_color: "#22D3EE",
      outline_color: "#0F172A",
      outline_width: 5,
      shadow_depth: 3,
      background_box: false,
      background_color: "#0F172A",
      background_opacity: 0.65,
      uppercase: true,
      words_per_line: 3,
      position_y: 0.75,
      pop_animation: true,
    },
  },
  {
    id: "capcut_pop",
    name: "CapCut Pop",
    tagline: "Hijau neon, uppercase besar",
    style: {
      preset_id: "capcut_pop",
      font_family: "Bebas Neue",
      font_size: 86,
      primary_color: "#FFFFFF",
      highlight_color: "#4ADE80",
      outline_color: "#000000",
      outline_width: 5,
      shadow_depth: 2,
      background_box: false,
      background_color: "#000000",
      background_opacity: 0.6,
      uppercase: true,
      words_per_line: 3,
      position_y: 0.73,
      pop_animation: true,
    },
  },
  {
    id: "clean_minimal",
    name: "Clean Box",
    tagline: "Latar gelap transparan, rapi",
    style: {
      preset_id: "clean_minimal",
      font_family: "Inter",
      font_size: 58,
      primary_color: "#FFFFFF",
      highlight_color: "#FDE047",
      outline_color: "#000000",
      outline_width: 0,
      shadow_depth: 0,
      background_box: true,
      background_color: "#09090B",
      background_opacity: 0.72,
      uppercase: false,
      words_per_line: 4,
      position_y: 0.78,
      pop_animation: false,
    },
  },
];

export const DEFAULT_SUBTITLE_STYLE: SubtitleStyle = SUBTITLE_PRESETS[0].style;

export const FONT_OPTIONS = [
  { label: "Montserrat ExtraBold", value: "Montserrat", cssVar: "var(--font-montserrat), Montserrat, sans-serif" },
  { label: "Poppins Bold", value: "Poppins", cssVar: "var(--font-poppins), Poppins, sans-serif" },
  { label: "Bebas Neue", value: "Bebas Neue", cssVar: "var(--font-bebas), 'Bebas Neue', sans-serif" },
  { label: "Inter Bold", value: "Inter", cssVar: "var(--font-inter), Inter, sans-serif" },
];

export function getFontCss(family: string): string {
  const found = FONT_OPTIONS.find((f) => f.value.toLowerCase() === family.toLowerCase());
  return found ? found.cssVar : `${family}, sans-serif`;
}

export function formatTime(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds || 0));
  const hrs = Math.floor(safe / 3600);
  const mins = Math.floor((safe % 3600) / 60);
  const secs = safe % 60;
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function formatPreciseTime(seconds: number): string {
  const safe = Math.max(0, seconds || 0);
  const mins = Math.floor(safe / 60);
  const secs = (safe % 60).toFixed(1).padStart(4, "0");
  return `${String(mins).padStart(2, "0")}:${secs}`;
}

export function parseTimeInput(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  if (/^\d+(\.\d+)?$/.test(trimmed)) {
    return parseFloat(trimmed);
  }
  const parts = trimmed.split(":").map((p) => Number(p));
  if (parts.some((n) => Number.isNaN(n) || n < 0)) return null;
  if (parts.length === 2) {
    return parts[0] * 60 + parts[1];
  }
  if (parts.length === 3) {
    return parts[0] * 3600 + parts[1] * 60 + parts[2];
  }
  return null;
}

export function groupWordsClient(words: WordItem[], wordsPerLine: number): SubtitleSegment[] {
  if (!words.length) return [];
  const maxWords = Math.max(1, Math.min(8, wordsPerLine || 3));
  const segments: SubtitleSegment[] = [];
  let bucket: WordItem[] = [];

  const flush = () => {
    if (!bucket.length) return;
    segments.push({
      id: `seg-${segments.length}`,
      start: bucket[0].start,
      end: Math.max(bucket[bucket.length - 1].end, bucket[0].start + 0.08),
      text: bucket.map((w) => w.word).join(" "),
      words: [...bucket],
    });
    bucket = [];
  };

  for (let i = 0; i < words.length; i++) {
    const w = words[i];
    if (bucket.length > 0) {
      const prev = bucket[bucket.length - 1];
      const gap = w.start - prev.end;
      const endsSentence = /[.!?]$/.test(prev.word.trim());
      if (bucket.length >= maxWords || gap > 0.55 || endsSentence) {
        flush();
      }
    }
    bucket.push(w);
    if (i === words.length - 1) {
      flush();
    }
  }
  return segments;
}
