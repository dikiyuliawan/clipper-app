"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowLeft,
  Captions,
  Download,
  Film,
  Loader2,
  Palette,
  Play,
  Scissors,
  Sparkles,
} from "lucide-react";
import { api, buildMediaUrl, subscribeJob } from "@/lib/api";
import { formatTime } from "@/lib/presets";
import {
  Clip,
  FramingMode,
  Job,
  Project,
  SubtitleStyle,
  WordItem,
} from "@/lib/types";
import { ClipSelectorPanel } from "@/components/ClipSelectorPanel";
import { VerticalPreview } from "@/components/VerticalPreview";
import { SubtitleEditor } from "@/components/SubtitleEditor";
import { StyleControls } from "@/components/StyleControls";

export default function ProjectStudioPage() {
  const params = useParams<{ id: string }>();
  const projectId = params.id;

  const [project, setProject] = useState<Project | null>(null);
  const [clips, setClips] = useState<Clip[]>([]);
  const [selectedClipId, setSelectedClipId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [rightTab, setRightTab] = useState<"subtitle" | "style">("subtitle");
  const [mobileTab, setMobileTab] = useState<"clips" | "preview" | "subtitle" | "style">("clips");
  const [activeJobs, setActiveJobs] = useState<Record<string, Job>>({});
  const [saving, setSaving] = useState(false);
  const [seekRequest, setSeekRequest] = useState<{ relTime: number; nonce: number } | null>(null);

  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingPatchRef = useRef<{
    clipId: string;
    payload: Partial<{ framing_mode: FramingMode; style: SubtitleStyle; words: WordItem[] }>;
  } | null>(null);

  const refreshProject = useCallback(async () => {
    try {
      const res = await api.getProject(projectId);
      setProject(res.project);
      setClips(res.clips);
      setSelectedClipId((curr) => {
        if (curr && res.clips.some((c) => c.id === curr)) return curr;
        return res.clips[0]?.id ?? null;
      });
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat proyek");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    refreshProject();
  }, [refreshProject]);

  const watchJob = useCallback(
    (job: Job) => {
      setActiveJobs((prev) => ({ ...prev, [job.target_id]: job }));
      subscribeJob(job.id, (updated) => {
        setActiveJobs((prev) => ({ ...prev, [updated.target_id]: updated }));
        if (updated.status === "completed" || updated.status === "failed") {
          refreshProject();
        }
      });
    },
    [refreshProject]
  );

  const flushPendingSave = useCallback(async () => {
    if (saveTimerRef.current) {
      clearTimeout(saveTimerRef.current);
      saveTimerRef.current = null;
    }
    const pending = pendingPatchRef.current;
    if (!pending) return;
    pendingPatchRef.current = null;
    setSaving(true);
    try {
      const updated = await api.updateClip(pending.clipId, pending.payload);
      setClips((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
    } finally {
      setSaving(false);
    }
  }, []);

  const scheduleClipPatch = (
    clipId: string,
    partial: Partial<{ framing_mode: FramingMode; style: SubtitleStyle; words: WordItem[] }>
  ) => {
    setClips((prev) =>
      prev.map((c) => {
        if (c.id !== clipId) return c;
        return {
          ...c,
          framing_mode: partial.framing_mode ?? c.framing_mode,
          style: partial.style ?? c.style,
          words: partial.words ?? c.words,
        };
      })
    );

    const existing = pendingPatchRef.current;
    if (existing && existing.clipId === clipId) {
      pendingPatchRef.current = {
        clipId,
        payload: { ...existing.payload, ...partial },
      };
    } else {
      pendingPatchRef.current = { clipId, payload: partial };
    }

    if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    saveTimerRef.current = setTimeout(() => {
      flushPendingSave();
    }, 450);
  };

  const selectedClip = clips.find((c) => c.id === selectedClipId) || null;
  const activeClipJob = selectedClip ? activeJobs[selectedClip.id] || null : null;

  const isRenderingSelected =
    selectedClip?.status === "rendering" ||
    (activeClipJob?.type === "render" &&
      (activeClipJob.status === "queued" || activeClipJob.status === "running"));

  const handleRenderSelected = async () => {
    if (!selectedClip) return;
    await flushPendingSave();
    const { job } = await api.renderClip(selectedClip.id);
    watchJob(job);
  };

  const handleRenderAll = async () => {
    await flushPendingSave();
    const { jobs } = await api.renderAllClips(projectId);
    jobs.forEach(watchJob);
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Loader2 className="h-7 w-7 animate-spin text-[#FE2C55]" />
      </div>
    );
  }

  if (error || !project) {
    return (
      <div className="mx-auto max-w-lg px-4 py-16 text-center">
        <p className="mb-4 text-sm text-red-300">{error || "Proyek tidak ditemukan."}</p>
        <Link
          href="/"
          className="inline-flex items-center gap-2 rounded-xl bg-zinc-800 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-700"
        >
          <ArrowLeft className="h-4 w-4" /> Kembali ke Beranda
        </Link>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#09090b] pb-24 lg:pb-8">
      {/* Studio Top Bar */}
      <header className="sticky top-0 z-40 border-b border-zinc-800/90 bg-[#09090b]/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-2.5 px-3 py-2.5 sm:px-4 sm:py-3">
          <div className="flex min-w-0 flex-1 items-center gap-2.5 sm:gap-3">
            <Link
              href="/"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-zinc-800 bg-zinc-900 text-zinc-300 hover:border-zinc-700 hover:text-white transition"
              title="Kembali ke Beranda"
            >
              <ArrowLeft className="h-4 w-4" />
            </Link>
            <div className="min-w-0">
              <h1 className="truncate text-xs sm:text-base font-bold text-white">
                {project.title}
              </h1>
              <div className="flex items-center gap-1.5 sm:gap-2 text-[10px] sm:text-[11px] text-zinc-400">
                <span>
                  {project.width}×{project.height}
                </span>
                <span>•</span>
                <span>{formatTime(project.duration)}</span>
                {saving && <span className="text-[#FF4D6D]">• Menyimpan...</span>}
              </div>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
            {selectedClip?.output_url && (
              <a
                href={buildMediaUrl(selectedClip.output_url, "download=1")}
                download
                className="inline-flex min-h-[36px] items-center gap-1.5 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-2.5 sm:px-3.5 py-2 text-[11px] sm:text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/25"
                title="Download MP4"
              >
                <Download className="h-3.5 w-3.5 shrink-0" />
                <span className="hidden xs:inline sm:inline">Download</span>
                <span className="hidden md:inline">MP4</span>
              </a>
            )}
            <button
              type="button"
              onClick={handleRenderSelected}
              disabled={!selectedClip || isRenderingSelected}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#FF0033] to-[#FE2C55] px-3 sm:px-4 py-2 text-[11px] sm:text-xs font-semibold text-white shadow-lg shadow-red-950/40 transition hover:brightness-110 disabled:opacity-50"
            >
              {isRenderingSelected ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin shrink-0" />
                  <span>{Math.round(activeClipJob?.progress ?? 5)}%</span>
                </>
              ) : (
                <>
                  <Sparkles className="h-3.5 w-3.5 shrink-0" />
                  <span className="sm:hidden">Render</span>
                  <span className="hidden sm:inline">Render MP4 9:16</span>
                </>
              )}
            </button>
          </div>
        </div>

        {/* Render Progress Banner */}
        {isRenderingSelected && activeClipJob && (
          <div className="border-t border-zinc-800/80 bg-zinc-950 px-3 sm:px-4 py-2">
            <div className="mx-auto flex max-w-[1440px] items-center gap-2.5 sm:gap-3 text-[11px] sm:text-xs">
              <span className="truncate text-zinc-300">{activeClipJob.message}</span>
              <div className="h-1.5 flex-1 min-w-[80px] overflow-hidden rounded-full bg-zinc-800">
                <div
                  className="h-full bg-gradient-to-r from-[#FF0033] to-[#FE2C55] transition-all duration-300"
                  style={{ width: `${Math.max(4, activeClipJob.progress)}%` }}
                />
              </div>
              <span className="shrink-0 font-mono text-[#FF4D6D]">
                {Math.round(activeClipJob.progress)}%
              </span>
            </div>
          </div>
        )}
      </header>

      {/* Mobile Compact Active-Clip Context Bar (when outside Clips tab) */}
      {selectedClip && mobileTab !== "clips" && (
        <div className="border-b border-zinc-800/80 bg-[#121216] px-3.5 py-2 lg:hidden">
          <div className="flex items-center justify-between gap-2 text-xs">
            <div className="min-w-0 flex items-center gap-2">
              <span className="h-2 w-2 shrink-0 rounded-full bg-[#FE2C55]" />
              <span className="truncate font-semibold text-zinc-100">{selectedClip.title}</span>
              <span className="shrink-0 font-mono text-[10px] text-zinc-400">
                {formatTime(selectedClip.start_time)}–{formatTime(selectedClip.end_time)}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setMobileTab("clips")}
              className="shrink-0 rounded-md bg-zinc-800 px-2 py-1 text-[10px] font-medium text-zinc-300 hover:text-white"
            >
              Ganti Klip
            </button>
          </div>
        </div>
      )}

      {/* Main 3-Column Studio Grid */}
      <main className="mx-auto grid max-w-[1440px] grid-cols-1 gap-4 sm:gap-5 p-3 sm:p-4 lg:grid-cols-12">
        {/* Column 1: Clip Selection & Queue */}
        <section className={`lg:col-span-4 ${mobileTab === "clips" ? "block" : "hidden lg:block"}`}>
          <ClipSelectorPanel
            project={project}
            clips={clips}
            selectedClipId={selectedClipId}
            onSelectClip={(id) => {
              flushPendingSave();
              setSelectedClipId(id);
              setMobileTab("preview");
            }}
            onCreateClip={async (payload) => {
              const { clip, job } = await api.createClip(projectId, payload);
              setClips((prev) => [...prev, clip]);
              setSelectedClipId(clip.id);
              if (job) watchJob(job);
            }}
            onAutoSplit={async (payload) => {
              const { clips: created, jobs } = await api.autoSplit(projectId, payload);
              setClips((prev) => [...prev, ...created]);
              if (created[0]) setSelectedClipId(created[0].id);
              jobs.forEach(watchJob);
            }}
            onSuggestHighlights={(payload) => api.suggestHighlights(projectId, payload)}
            onDeleteClip={async (clipId) => {
              await api.deleteClip(clipId);
              setClips((prev) => {
                const next = prev.filter((c) => c.id !== clipId);
                if (selectedClipId === clipId) {
                  setSelectedClipId(next[0]?.id ?? null);
                }
                return next;
              });
            }}
            onRenderAll={handleRenderAll}
          />
        </section>

        {/* Column 2: 9:16 Live Preview */}
        <section className={`lg:col-span-4 ${mobileTab === "preview" ? "block" : "hidden lg:block"}`}>
          <VerticalPreview project={project} clip={selectedClip} seekRequest={seekRequest} />
        </section>

        {/* Column 3: Subtitle Editor & Style Studio */}
        <section
          className={`lg:col-span-4 ${
            mobileTab === "subtitle" || mobileTab === "style" ? "block" : "hidden lg:block"
          }`}
        >
          <div className="rounded-2xl border border-zinc-800/90 bg-[#121216] p-3.5 sm:p-4">
            {/* Desktop Right Panel Switcher */}
            <div className="mb-4 hidden grid-cols-2 gap-1 rounded-xl bg-zinc-900 p-1 text-xs lg:grid">
              <button
                type="button"
                onClick={() => setRightTab("subtitle")}
                className={`flex items-center justify-center gap-1.5 rounded-lg py-2 font-semibold transition ${
                  rightTab === "subtitle"
                    ? "bg-[#FE2C55] text-white shadow shadow-red-950/30"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                <Captions className="h-3.5 w-3.5" />
                Subtitle Editor
              </button>
              <button
                type="button"
                onClick={() => setRightTab("style")}
                className={`flex items-center justify-center gap-1.5 rounded-lg py-2 font-semibold transition ${
                  rightTab === "style"
                    ? "bg-[#FE2C55] text-white shadow shadow-red-950/30"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                <Palette className="h-3.5 w-3.5" />
                Gaya & Framing
              </button>
            </div>

            {!selectedClip ? (
              <div className="flex flex-col items-center py-14 text-center text-xs text-zinc-500">
                <Film className="mb-2 h-7 w-7 text-zinc-600" />
                Pilih atau buat klip terlebih dahulu untuk mengedit subtitle & gaya.
              </div>
            ) : (
              <>
                <div
                  className={
                    mobileTab === "subtitle"
                      ? "block lg:block"
                      : mobileTab === "style"
                        ? "hidden lg:block"
                        : "block"
                  }
                >
                  <div className={rightTab === "subtitle" ? "block" : "lg:hidden"}>
                    <SubtitleEditor
                      clip={selectedClip}
                      defaultLanguage={project.language}
                      defaultModel={project.whisper_model}
                      activeJob={activeClipJob}
                      onTranscribe={async (opts) => {
                        const { job } = await api.transcribeClip(selectedClip.id, opts);
                        watchJob(job);
                      }}
                      onUpdateWords={(words) => scheduleClipPatch(selectedClip.id, { words })}
                      onSeek={(relTime) =>
                        setSeekRequest({ relTime, nonce: Date.now() })
                      }
                    />
                  </div>
                </div>

                <div
                  className={
                    mobileTab === "style"
                      ? "block lg:block"
                      : mobileTab === "subtitle"
                        ? "hidden lg:block"
                        : "block"
                  }
                >
                  <div className={rightTab === "style" ? "block" : "lg:hidden"}>
                    <StyleControls
                      framingMode={selectedClip.framing_mode}
                      style={selectedClip.style}
                      onChangeFraming={(mode) =>
                        scheduleClipPatch(selectedClip.id, { framing_mode: mode })
                      }
                      onChangeStyle={(style) => scheduleClipPatch(selectedClip.id, { style })}
                    />
                  </div>
                </div>
              </>
            )}
          </div>
        </section>
      </main>

      {/* Mobile Fixed Bottom Navigation Bar (Native App Feel) */}
      <nav className="fixed inset-x-0 bottom-0 z-40 border-t border-zinc-800/90 bg-[#0d0d11]/95 backdrop-blur-md pb-[env(safe-area-inset-bottom)] lg:hidden">
        <div className="grid grid-cols-4 gap-1 px-2 py-1.5">
          {[
            { id: "clips", label: `Klip (${clips.length})`, icon: Scissors, dot: false },
            { id: "preview", label: "Preview", icon: Play, dot: Boolean(selectedClip?.output_url) },
            {
              id: "subtitle",
              label: "Subtitle",
              icon: Captions,
              dot: Boolean(selectedClip && selectedClip.words.length > 0),
            },
            { id: "style", label: "Gaya", icon: Palette, dot: false },
          ].map((item) => {
            const Icon = item.icon;
            const active = mobileTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setMobileTab(item.id as typeof mobileTab)}
                className={`relative flex flex-col items-center justify-center gap-1 rounded-xl py-2 text-[10px] font-semibold transition ${
                  active
                    ? "bg-[#FE2C55]/15 text-[#FF4D6D]"
                    : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                <div className="relative">
                  <Icon className="h-4 w-4" />
                  {item.dot && (
                    <span className="absolute -right-1 -top-0.5 h-1.5 w-1.5 rounded-full bg-emerald-400" />
                  )}
                </div>
                <span className="truncate">{item.label}</span>
                {active && (
                  <span className="absolute bottom-0.5 h-0.5 w-6 rounded-full bg-[#FE2C55]" />
                )}
              </button>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
