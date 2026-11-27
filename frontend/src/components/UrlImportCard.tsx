"use client";

import React, { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, Loader2, Sparkles, Upload, Youtube } from "lucide-react";
import { api, subscribeJob } from "@/lib/api";
import { Job, Project } from "@/lib/types";

interface Props {
  onProjectCreated?: (project: Project) => void;
  onRefreshProjects?: () => void;
}

export function UrlImportCard({ onProjectCreated, onRefreshProjects }: Props) {
  const router = useRouter();
  const [mode, setMode] = useState<"youtube" | "upload">("youtube");
  const [url, setUrl] = useState("");
  const [language, setLanguage] = useState("auto");
  const [whisperModel, setWhisperModel] = useState("small");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleYoutubeSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim()) return;
    setError("");
    setBusy(true);
    setJob(null);

    try {
      const { project, job: createdJob } = await api.createProject({
        youtube_url: url.trim(),
        language,
        whisper_model: whisperModel,
      });
      setJob(createdJob);
      if (onProjectCreated) onProjectCreated(project);

      subscribeJob(
        createdJob.id,
        (updated) => {
          setJob(updated);
          if (updated.status === "completed") {
            setBusy(false);
            router.push(`/projects/${project.id}`);
          } else if (updated.status === "failed") {
            setBusy(false);
            const cleanErr = (updated.error || "Gagal mengunduh video YouTube.").replace(
              /\u001b\[[0-9;]*m/g,
              ""
            );
            setError(cleanErr);
            if (onRefreshProjects) onRefreshProjects();
          }
        },
        (err) => {
          setBusy(false);
          setError(err.message);
        }
      );
    } catch (err) {
      setBusy(false);
      setError(err instanceof Error ? err.message : "Terjadi kesalahan saat import.");
    }
  };

  const handleFileUpload = async (file: File | undefined) => {
    if (!file) return;
    setError("");
    setBusy(true);
    try {
      const { project } = await api.uploadProject(file, {
        title: file.name.replace(/\.[^.]+$/, ""),
        language,
        whisper_model: whisperModel,
      });
      if (onProjectCreated) onProjectCreated(project);
      router.push(`/projects/${project.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload gagal.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-2xl border border-zinc-800/90 bg-[#121216] p-4 sm:p-7 shadow-2xl">
      <div className="mb-4 sm:mb-5 flex flex-col sm:flex-row sm:flex-wrap sm:items-center sm:justify-between gap-3">
        <div className="grid grid-cols-2 w-full sm:inline-flex sm:w-auto rounded-xl bg-zinc-900 p-1 ring-1 ring-zinc-800">
          <button
            type="button"
            onClick={() => setMode("youtube")}
            className={`flex items-center justify-center gap-2 rounded-lg px-3.5 py-2.5 sm:py-2 text-xs sm:text-sm font-semibold transition ${
              mode === "youtube"
                ? "bg-[#FE2C55] text-white shadow shadow-red-950/30"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <Youtube className="h-4 w-4 shrink-0" />
            <span>Link YouTube</span>
          </button>
          <button
            type="button"
            onClick={() => setMode("upload")}
            className={`flex items-center justify-center gap-2 rounded-lg px-3.5 py-2.5 sm:py-2 text-xs sm:text-sm font-semibold transition ${
              mode === "upload"
                ? "bg-[#FE2C55] text-white shadow shadow-red-950/30"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <Upload className="h-4 w-4 shrink-0" />
            <span>Upload MP4</span>
          </button>
        </div>

        <div className="grid grid-cols-2 gap-2 w-full sm:flex sm:w-auto sm:items-center text-xs">
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            disabled={busy}
            className="w-full sm:w-auto min-h-[38px] rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-zinc-200 focus:border-[#FE2C55] focus:outline-none"
            title="Bahasa Subtitle"
          >
            <option value="auto">Bahasa: Auto</option>
            <option value="id">Indonesia</option>
            <option value="en">English</option>
          </select>

          <select
            value={whisperModel}
            onChange={(e) => setWhisperModel(e.target.value)}
            disabled={busy}
            className="w-full sm:w-auto min-h-[38px] rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-zinc-200 focus:border-[#FE2C55] focus:outline-none"
            title="Model Whisper Lokal"
          >
            <option value="tiny">Whisper Tiny</option>
            <option value="base">Whisper Base</option>
            <option value="small">Whisper Small</option>
            <option value="medium">Whisper Medium</option>
          </select>
        </div>
      </div>

      {mode === "youtube" ? (
        <form onSubmit={handleYoutubeSubmit} className="space-y-3">
          <div className="flex flex-col sm:flex-row gap-2.5 sm:gap-3">
            <input
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              disabled={busy}
              placeholder="Tempel link YouTube di sini (https://youtube.com/watch?v=...)"
              className="flex-1 min-h-[46px] rounded-xl border border-zinc-700/90 bg-zinc-950 px-4 py-3 text-sm text-white placeholder-zinc-500 focus:border-[#FE2C55] focus:outline-none"
              required
            />
            <button
              type="submit"
              disabled={busy || !url.trim()}
              className="flex min-h-[46px] w-full sm:w-auto items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#FF0033] to-[#FE2C55] px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-red-950/40 transition hover:brightness-110 disabled:opacity-50"
            >
              {busy ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Memproses...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Ambil Video
                </>
              )}
            </button>
          </div>
        </form>
      ) : (
        <div
          onClick={() => !busy && fileInputRef.current?.click()}
          className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-zinc-700 bg-zinc-950/70 px-5 py-9 sm:py-10 text-center transition hover:border-[#FE2C55]/70 hover:bg-zinc-900/50"
        >
          <input
            ref={fileInputRef}
            type="file"
            accept="video/mp4,video/quicktime,video/x-matroska,video/webm"
            className="hidden"
            onChange={(e) => handleFileUpload(e.target.files?.[0])}
          />
          {busy ? (
            <Loader2 className="mb-2 h-8 w-8 animate-spin text-[#FF4D6D]" />
          ) : (
            <Upload className="mb-2 h-8 w-8 text-[#FF4D6D]" />
          )}
          <p className="text-sm font-medium text-white">
            {busy ? "Mengunggah dan menganalisis video..." : "Klik untuk pilih video MP4 / MOV / MKV"}
          </p>
          <p className="mt-1 text-xs text-zinc-400">
            Cocok sebagai alternatif cepat jika video sudah tersimpan di perangkat Anda.
          </p>
        </div>
      )}

      {job && (
        <div className="mt-4 rounded-xl border border-zinc-800 bg-zinc-950/80 p-3.5">
          <div className="mb-2 flex items-center justify-between gap-2 text-xs">
            <span className="truncate font-medium text-zinc-200">{job.message}</span>
            <span className="shrink-0 font-mono text-[#FF4D6D]">{Math.round(job.progress)}%</span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-800">
            <div
              className="h-full rounded-full bg-gradient-to-r from-[#FF0033] to-[#FE2C55] transition-all duration-300"
              style={{ width: `${Math.max(4, Math.min(100, job.progress))}%` }}
            />
          </div>
        </div>
      )}

      {error && (
        <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-amber-500/35 bg-red-950/55 px-3.5 py-3 text-xs text-red-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          <span className="break-words">{error}</span>
        </div>
      )}
    </div>
  );
}
