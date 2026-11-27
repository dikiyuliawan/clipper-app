"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Clock, Film, Scissors, Sparkles, Trash2, Video } from "lucide-react";
import { api, buildMediaUrl } from "@/lib/api";
import { formatTime } from "@/lib/presets";
import { HealthInfo, Project } from "@/lib/types";
import { UrlImportCard } from "@/components/UrlImportCard";

export default function HomePage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [backendOffline, setBackendOffline] = useState(false);

  const loadData = async () => {
    try {
      const [h, list] = await Promise.all([api.health(), api.listProjects()]);
      setHealth(h);
      setProjects(list);
      setBackendOffline(false);
    } catch {
      setBackendOffline(true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleDelete = async (e: React.MouseEvent, id: string) => {
    e.preventDefault();
    e.stopPropagation();
    if (!confirm("Hapus proyek beserta semua klipnya?")) return;
    await api.deleteProject(id);
    setProjects((prev) => prev.filter((p) => p.id !== id));
  };

  return (
    <main className="mx-auto max-w-6xl px-3.5 py-5 sm:px-6 sm:py-8 lg:py-12">
      {/* Header */}
      <header className="mb-6 sm:mb-8 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3.5">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 sm:h-11 sm:w-11 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-[#FF0033] to-[#FE2C55] text-white shadow-lg shadow-red-950/40">
            <Scissors className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <h1 className="text-lg sm:text-2xl font-bold tracking-tight text-white">
              Clipper Studio
            </h1>
            <p className="text-[11px] sm:text-xs text-zinc-400">
              YouTube → Reels & TikTok 9:16 dengan Subtitle Otomatis
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          {health ? (
            <>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-emerald-300">
                <span className="h-2 w-2 rounded-full bg-emerald-400" />
                Backend Aktif
              </span>
              {health.gemini_configured && (
                <span className="inline-flex items-center gap-1 rounded-full border border-[#FE2C55]/35 bg-[#FE2C55]/10 px-3 py-1 text-[#FF6B88]">
                  <Sparkles className="h-3 w-3" /> Gemini AI Aktif
                </span>
              )}
            </>
          ) : backendOffline ? (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-red-950/60 px-3 py-1 text-red-200">
              Backend tidak terjangkau (cek server port 8000)
            </span>
          ) : null}
        </div>
      </header>

      {/* Import Box */}
      <section className="mb-8 sm:mb-10">
        <UrlImportCard
          onProjectCreated={(proj) => setProjects((prev) => [proj, ...prev])}
          onRefreshProjects={loadData}
        />
      </section>

      {/* Project Library */}
      <section>
        <div className="mb-3.5 sm:mb-4 flex items-center justify-between">
          <h2 className="text-xs sm:text-sm font-semibold uppercase tracking-wider text-zinc-400">
            Proyek Terbaru ({projects.length})
          </h2>
        </div>

        {loading ? (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <div
                key={i}
                className="h-56 animate-pulse rounded-2xl border border-zinc-800 bg-zinc-900/60"
              />
            ))}
          </div>
        ) : projects.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-zinc-800 bg-[#121216]/60 px-6 py-14 sm:py-16 text-center">
            <Video className="mb-3 h-10 w-10 text-zinc-600" />
            <h3 className="text-sm font-semibold text-zinc-200">
              Belum ada proyek video
            </h3>
            <p className="mt-1 max-w-md text-xs text-zinc-500">
              Tempel link YouTube atau unggah file MP4 di atas untuk mulai
              membuat klip vertikal Reels & TikTok lengkap dengan subtitle.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3.5 sm:gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {projects.map((p) => (
              <Link
                key={p.id}
                href={`/projects/${p.id}`}
                className="group overflow-hidden rounded-2xl border border-zinc-800/90 bg-[#121216] transition hover:border-[#FE2C55]/60 hover:shadow-xl hover:shadow-red-950/20"
              >
                <div className="relative aspect-video w-full bg-zinc-900 overflow-hidden">
                  {p.thumbnail_url ? (
                    <img
                      src={buildMediaUrl(p.thumbnail_url)}
                      alt={p.title}
                      className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
                    />
                  ) : (
                    <div className="flex h-full w-full items-center justify-center text-zinc-600">
                      <Film className="h-8 w-8" />
                    </div>
                  )}
                  <span className="absolute bottom-2 right-2 rounded-md bg-black/75 px-2 py-0.5 font-mono text-[11px] text-white backdrop-blur">
                    {formatTime(p.duration)}
                  </span>
                  <span
                    className={`absolute left-2 top-2 rounded-md px-2 py-0.5 text-[10px] font-semibold uppercase ${
                      p.status === "ready"
                        ? "bg-emerald-500/85 text-white"
                        : p.status === "downloading"
                          ? "bg-amber-500/85 text-black"
                          : "bg-red-600/90 text-white"
                    }`}
                  >
                    {p.status}
                  </span>
                </div>

                <div className="p-3.5 sm:p-4">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="line-clamp-2 text-sm font-semibold text-zinc-100 group-hover:text-[#FF6B88] transition">
                      {p.title}
                    </h3>
                    <button
                      type="button"
                      onClick={(e) => handleDelete(e, p.id)}
                      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-zinc-500 hover:bg-red-500/15 hover:text-red-400 transition"
                      title="Hapus proyek"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                  <div className="mt-2 flex items-center justify-between text-[11px] text-zinc-400">
                    <span className="truncate">{p.channel || "YouTube"}</span>
                    <span className="flex items-center gap-1 shrink-0">
                      <Clock className="h-3 w-3" /> {p.clip_count} klip
                    </span>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
