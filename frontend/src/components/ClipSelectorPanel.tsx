"use client";

import React, { useRef, useState } from "react";
import {
  CheckCircle2,
  Clock,
  Film,
  Loader2,
  Plus,
  Scissors,
  Sparkles,
  SplitSquareHorizontal,
  Trash2,
} from "lucide-react";
import { buildMediaUrl } from "@/lib/api";
import {
  DEFAULT_SUBTITLE_STYLE,
  formatPreciseTime,
  formatTime,
  parseTimeInput,
} from "@/lib/presets";
import { Clip, FramingMode, Project, SubtitleStyle, SuggestedClip } from "@/lib/types";

interface Props {
  project: Project;
  clips: Clip[];
  selectedClipId: string | null;
  onSelectClip: (clipId: string) => void;
  onCreateClip: (payload: {
    title: string;
    start_time: number;
    end_time: number;
    framing_mode: FramingMode;
    style: SubtitleStyle;
    auto_transcribe: boolean;
  }) => Promise<void>;
  onAutoSplit: (payload: {
    segment_duration: number;
    start_time: number;
    end_time?: number;
    max_clips: number;
    framing_mode: FramingMode;
    style: SubtitleStyle;
    auto_transcribe: boolean;
  }) => Promise<void>;
  onSuggestHighlights: (payload: {
    max_clips: number;
    min_duration: number;
    max_duration: number;
  }) => Promise<{ suggestions: SuggestedClip[]; gemini_enabled: boolean }>;
  onDeleteClip: (clipId: string) => Promise<void>;
  onRenderAll: () => Promise<void>;
}

const STATUS_BADGE: Record<Clip["status"], { label: string; cls: string }> = {
  draft: { label: "Draft", cls: "bg-zinc-800 text-zinc-300" },
  transcribing: { label: "Transcribing", cls: "bg-amber-500/20 text-amber-300" },
  transcribed: { label: "Subtitle Siap", cls: "bg-sky-500/20 text-sky-300" },
  rendering: { label: "Rendering", cls: "bg-[#FE2C55]/20 text-[#FF6B88]" },
  rendered: { label: "MP4 Siap", cls: "bg-emerald-500/20 text-emerald-300" },
  error: { label: "Error", cls: "bg-red-950/90 text-red-300 ring-1 ring-red-500/40" },
};

export function ClipSelectorPanel({
  project,
  clips,
  selectedClipId,
  onSelectClip,
  onCreateClip,
  onAutoSplit,
  onSuggestHighlights,
  onDeleteClip,
  onRenderAll,
}: Props) {
  const [tab, setTab] = useState<"manual" | "split" | "ai">("manual");
  const sourceVideoRef = useRef<HTMLVideoElement | null>(null);

  const [clipTitle, setClipTitle] = useState("");
  const [startStr, setStartStr] = useState("00:00");
  const [endStr, setEndStr] = useState(
    formatTime(Math.min(project.duration || 30, 30))
  );
  const [manualFraming, setManualFraming] = useState<FramingMode>("face_track");
  const [autoTranscribe, setAutoTranscribe] = useState(true);
  const [creating, setCreating] = useState(false);

  const [splitDuration, setSplitDuration] = useState(30);
  const [splitStartStr, setSplitStartStr] = useState("00:00");
  const [splitEndStr, setSplitEndStr] = useState(formatTime(project.duration || 60));
  const [maxClips, setMaxClips] = useState(6);
  const [splitTranscribe, setSplitTranscribe] = useState(false);
  const [splitting, setSplitting] = useState(false);

  const [suggestions, setSuggestions] = useState<SuggestedClip[]>([]);
  const [geminiEnabled, setGeminiEnabled] = useState<boolean | null>(null);
  const [loadingAi, setLoadingAi] = useState(false);
  const [error, setError] = useState("");

  const setFromPlayer = (which: "start" | "end") => {
    const vid = sourceVideoRef.current;
    if (!vid) return;
    const t = vid.currentTime;
    const formatted = formatPreciseTime(t);
    if (which === "start") {
      setStartStr(formatted);
    } else {
      setEndStr(formatted);
    }
  };

  const handleManualCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const s = parseTimeInput(startStr);
    const en = parseTimeInput(endStr);
    if (s === null || en === null || en <= s + 0.9) {
      setError("Rentang waktu tidak valid (End harus lebih besar dari Start minimal 1 detik).");
      return;
    }
    setCreating(true);
    try {
      await onCreateClip({
        title: clipTitle.trim() || `Clip ${clips.length + 1} (${formatTime(s)}-${formatTime(en)})`,
        start_time: s,
        end_time: Math.min(en, project.duration || en),
        framing_mode: manualFraming,
        style: DEFAULT_SUBTITLE_STYLE,
        auto_transcribe: autoTranscribe,
      });
      setClipTitle("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membuat klip.");
    } finally {
      setCreating(false);
    }
  };

  const handleAutoSplitSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const s = parseTimeInput(splitStartStr) ?? 0;
    const en = parseTimeInput(splitEndStr) ?? (project.duration || 60);
    if (en <= s + 4) {
      setError("Rentang Auto-Split terlalu pendek.");
      return;
    }
    setSplitting(true);
    try {
      await onAutoSplit({
        segment_duration: splitDuration,
        start_time: s,
        end_time: Math.min(en, project.duration || en),
        max_clips: maxClips,
        framing_mode: manualFraming,
        style: DEFAULT_SUBTITLE_STYLE,
        auto_transcribe: splitTranscribe,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal auto-split.");
    } finally {
      setSplitting(false);
    }
  };

  const handleRunSuggest = async () => {
    setError("");
    setLoadingAi(true);
    try {
      const res = await onSuggestHighlights({
        max_clips: 4,
        min_duration: 25,
        max_duration: 60,
      });
      setSuggestions(res.suggestions);
      setGeminiEnabled(res.gemini_enabled);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mencari highlight.");
    } finally {
      setLoadingAi(false);
    }
  };

  const handleAddSuggestion = async (s: SuggestedClip) => {
    setCreating(true);
    try {
      await onCreateClip({
        title: s.title,
        start_time: s.start_time,
        end_time: s.end_time,
        framing_mode: manualFraming,
        style: DEFAULT_SUBTITLE_STYLE,
        auto_transcribe: true,
      });
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="flex flex-col gap-3.5 sm:gap-4">
      {/* Source Video Scrubber */}
      <div className="rounded-2xl border border-zinc-800/90 bg-[#121216] p-3.5">
        <div className="mb-2 flex items-center justify-between text-xs text-zinc-400">
          <span className="flex items-center gap-1.5 font-medium text-zinc-200">
            <Film className="h-3.5 w-3.5 text-[#FF4D6D]" />
            Video Sumber
          </span>
          <span className="font-mono">{formatTime(project.duration)}</span>
        </div>
        {project.video_url && (
          <video
            ref={sourceVideoRef}
            src={buildMediaUrl(project.video_url)}
            controls
            playsInline
            className="aspect-video w-full rounded-xl bg-black object-contain"
          />
        )}
      </div>

      {/* Mode Selector Card */}
      <div className="rounded-2xl border border-zinc-800/90 bg-[#121216] p-3.5 sm:p-4">
        <div className="mb-4 grid grid-cols-3 gap-1 rounded-xl bg-zinc-900 p-1 text-[11px] sm:text-xs">
          <button
            type="button"
            onClick={() => setTab("manual")}
            className={`flex items-center justify-center gap-1.5 whitespace-nowrap rounded-lg py-2 font-semibold transition ${
              tab === "manual"
                ? "bg-[#FE2C55] text-white shadow shadow-red-950/30"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <Scissors className="h-3.5 w-3.5 shrink-0" />
            Manual
          </button>
          <button
            type="button"
            onClick={() => setTab("split")}
            className={`flex items-center justify-center gap-1.5 whitespace-nowrap rounded-lg py-2 font-semibold transition ${
              tab === "split"
                ? "bg-[#FE2C55] text-white shadow shadow-red-950/30"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <SplitSquareHorizontal className="h-3.5 w-3.5 shrink-0" />
            Auto-Split
          </button>
          <button
            type="button"
            onClick={() => setTab("ai")}
            className={`flex items-center justify-center gap-1.5 whitespace-nowrap rounded-lg py-2 font-semibold transition ${
              tab === "ai"
                ? "bg-[#FE2C55] text-white shadow shadow-red-950/30"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <Sparkles className="h-3.5 w-3.5 shrink-0" />
            AI Suggest
          </button>
        </div>

        {tab === "manual" && (
          <form onSubmit={handleManualCreate} className="space-y-3 text-xs">
            <div>
              <label className="mb-1 block text-zinc-400">Judul Klip (opsional)</label>
              <input
                type="text"
                value={clipTitle}
                onChange={(e) => setClipTitle(e.target.value)}
                placeholder="Mis: Hook Pembuka / Tips #1"
                className="w-full min-h-[40px] rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-white placeholder-zinc-600 focus:border-[#FE2C55] focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <div className="mb-1 flex items-center justify-between gap-1">
                  <label className="text-zinc-400">Mulai</label>
                  <button
                    type="button"
                    onClick={() => setFromPlayer("start")}
                    className="text-[11px] font-medium text-[#FF4D6D] hover:underline"
                  >
                    Dari player
                  </button>
                </div>
                <input
                  type="text"
                  value={startStr}
                  onChange={(e) => setStartStr(e.target.value)}
                  className="w-full min-h-[40px] rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-white focus:border-[#FE2C55] focus:outline-none"
                />
              </div>
              <div>
                <div className="mb-1 flex items-center justify-between gap-1">
                  <label className="text-zinc-400">Selesai</label>
                  <button
                    type="button"
                    onClick={() => setFromPlayer("end")}
                    className="text-[11px] font-medium text-[#FF4D6D] hover:underline"
                  >
                    Dari player
                  </button>
                </div>
                <input
                  type="text"
                  value={endStr}
                  onChange={(e) => setEndStr(e.target.value)}
                  className="w-full min-h-[40px] rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-white focus:border-[#FE2C55] focus:outline-none"
                />
              </div>
            </div>

            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5 pt-1">
              <label className="flex items-center gap-2 text-zinc-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={autoTranscribe}
                  onChange={(e) => setAutoTranscribe(e.target.checked)}
                  className="h-4 w-4 rounded border-zinc-700 accent-[#FE2C55]"
                />
                Langsung generate subtitle
              </label>

              <select
                value={manualFraming}
                onChange={(e) => setManualFraming(e.target.value as FramingMode)}
                className="w-full sm:w-auto min-h-[36px] rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-zinc-200 focus:border-[#FE2C55] focus:outline-none"
              >
                <option value="face_track">Smart Face</option>
                <option value="center_crop">Center Crop</option>
                <option value="blur_bg">Blur BG</option>
              </select>
            </div>

            <button
              type="submit"
              disabled={creating}
              className="flex min-h-[42px] w-full items-center justify-center gap-2 rounded-xl bg-[#FE2C55] py-2.5 text-xs font-semibold text-white shadow-md shadow-red-950/30 transition hover:bg-[#ff1f4b] disabled:opacity-60"
            >
              {creating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
              Tambah Klip
            </button>
          </form>
        )}

        {tab === "split" && (
          <form onSubmit={handleAutoSplitSubmit} className="space-y-3 text-xs">
            <div>
              <label className="mb-1.5 block text-zinc-400">Durasi Per Klip</label>
              <div className="grid grid-cols-4 gap-1.5">
                {[15, 30, 45, 60].map((sec) => (
                  <button
                    key={sec}
                    type="button"
                    onClick={() => setSplitDuration(sec)}
                    className={`min-h-[38px] rounded-lg py-2 font-mono font-medium transition ${
                      splitDuration === sec
                        ? "bg-[#FE2C55] text-white"
                        : "border border-zinc-800 bg-zinc-950 text-zinc-300 hover:border-zinc-700"
                    }`}
                  >
                    {sec}s
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="mb-1 block text-zinc-400">Dari</label>
                <input
                  type="text"
                  value={splitStartStr}
                  onChange={(e) => setSplitStartStr(e.target.value)}
                  className="w-full min-h-[38px] rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 font-mono text-white focus:border-[#FE2C55] focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-zinc-400">Sampai</label>
                <input
                  type="text"
                  value={splitEndStr}
                  onChange={(e) => setSplitEndStr(e.target.value)}
                  className="w-full min-h-[38px] rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 font-mono text-white focus:border-[#FE2C55] focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-zinc-400">Maks Klip</label>
                <input
                  type="number"
                  min={1}
                  max={30}
                  value={maxClips}
                  onChange={(e) => setMaxClips(Number(e.target.value) || 5)}
                  className="w-full min-h-[38px] rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 font-mono text-white focus:border-[#FE2C55] focus:outline-none"
                />
              </div>
            </div>

            <label className="flex items-center gap-2 text-zinc-300 cursor-pointer">
              <input
                type="checkbox"
                checked={splitTranscribe}
                onChange={(e) => setSplitTranscribe(e.target.checked)}
                className="h-4 w-4 rounded border-zinc-700 accent-[#FE2C55]"
              />
              Auto-transcribe semua potongan (antre di CPU)
            </label>

            <button
              type="submit"
              disabled={splitting}
              className="flex min-h-[42px] w-full items-center justify-center gap-2 rounded-xl bg-[#FE2C55] py-2.5 text-xs font-semibold text-white shadow-md shadow-red-950/30 transition hover:bg-[#ff1f4b] disabled:opacity-60"
            >
              {splitting ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <SplitSquareHorizontal className="h-3.5 w-3.5" />
              )}
              Potong Otomatis ({splitDuration}s)
            </button>
          </form>
        )}

        {tab === "ai" && (
          <div className="space-y-3 text-xs">
            <p className="text-zinc-400 leading-relaxed">
              Mencari momen terbaik secara otomatis menggunakan{" "}
              <span className="text-zinc-200 font-medium">Gemini API</span> (jika API key diset di{" "}
              <code className="text-[#FF6B88]">.env</code>) atau algoritma heuristik lokal.
            </p>
            <button
              type="button"
              onClick={handleRunSuggest}
              disabled={loadingAi}
              className="flex min-h-[42px] w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#FF0033] to-[#FE2C55] py-2.5 font-semibold text-white shadow-md shadow-red-950/40 transition hover:brightness-110 disabled:opacity-60"
            >
              {loadingAi ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              {loadingAi ? "Menganalisis Video..." : "Cari Saran Momen Menarik"}
            </button>

            {suggestions.length > 0 && (
              <div className="space-y-2 pt-1">
                <div className="flex items-center justify-between text-[11px] text-zinc-400">
                  <span>{suggestions.length} rekomendasi ditemukan</span>
                  <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-zinc-300">
                    {geminiEnabled ? "Gemini AI" : "Local Fallback"}
                  </span>
                </div>
                {suggestions.map((s, idx) => (
                  <div
                    key={idx}
                    className="rounded-xl border border-zinc-800 bg-zinc-950/80 p-2.5 space-y-1.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="font-medium text-zinc-100 leading-snug">{s.title}</span>
                      <span className="shrink-0 font-mono text-[11px] text-[#FF6B88]">
                        {formatTime(s.start_time)}–{formatTime(s.end_time)}
                      </span>
                    </div>
                    <p className="text-[11px] text-zinc-400">{s.reason}</p>
                    <button
                      type="button"
                      onClick={() => handleAddSuggestion(s)}
                      disabled={creating}
                      className="inline-flex items-center gap-1 rounded-lg bg-zinc-800 px-2.5 py-1.5 text-[11px] font-medium text-white hover:bg-[#FE2C55] transition"
                    >
                      <Plus className="h-3 w-3" /> Tambah ke Daftar Klip
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {error && (
          <p className="mt-3 rounded-lg border border-amber-500/35 bg-red-950/55 px-3 py-2 text-xs text-red-200">
            {error}
          </p>
        )}
      </div>

      {/* Clip List Queue */}
      <div className="rounded-2xl border border-zinc-800/90 bg-[#121216] p-3.5 sm:p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Daftar Klip ({clips.length})
          </h3>
          {clips.length > 1 && (
            <button
              type="button"
              onClick={onRenderAll}
              className="rounded-lg bg-zinc-800 px-2.5 py-1.5 text-[11px] font-medium text-zinc-200 hover:bg-[#FE2C55] hover:text-white transition"
            >
              Render Semua
            </button>
          )}
        </div>

        {clips.length === 0 ? (
          <p className="rounded-xl border border-dashed border-zinc-800 py-6 text-center text-xs text-zinc-500">
            Belum ada klip. Pilih rentang waktu di atas atau gunakan Auto-Split.
          </p>
        ) : (
          <div className="space-y-2 lg:max-h-[340px] lg:overflow-y-auto lg:pr-1">
            {clips.map((clip) => {
              const active = clip.id === selectedClipId;
              const badge = STATUS_BADGE[clip.status] || STATUS_BADGE.draft;
              return (
                <div
                  key={clip.id}
                  onClick={() => onSelectClip(clip.id)}
                  className={`group flex cursor-pointer items-center justify-between gap-2 rounded-xl border p-3 transition ${
                    active
                      ? "border-[#FE2C55] bg-[#FE2C55]/10"
                      : "border-zinc-800/80 bg-zinc-950/60 hover:border-zinc-700"
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      {clip.status === "rendered" && (
                        <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                      )}
                      <p className="truncate text-xs font-semibold text-white">{clip.title}</p>
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-zinc-400">
                      <span className="flex items-center gap-1 font-mono">
                        <Clock className="h-3 w-3" />
                        {formatTime(clip.start_time)}–{formatTime(clip.end_time)} ({Math.round(clip.duration)}s)
                      </span>
                      <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${badge.cls}`}>
                        {badge.label}
                      </span>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDeleteClip(clip.id);
                    }}
                    className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-zinc-500 hover:bg-red-500/15 hover:text-red-400 transition"
                    title="Hapus klip"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
