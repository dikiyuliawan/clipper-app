"use client";

import React, { useMemo, useState } from "react";
import {
  AlertCircle,
  Captions,
  Loader2,
  RefreshCw,
  Sparkles,
  Trash2,
} from "lucide-react";
import { formatPreciseTime, groupWordsClient } from "@/lib/presets";
import { Clip, Job, WordItem } from "@/lib/types";

interface Props {
  clip: Clip;
  defaultLanguage: string;
  defaultModel: string;
  activeJob: Job | null;
  onTranscribe: (opts: {
    language: string;
    whisper_model: string;
  }) => Promise<void>;
  onUpdateWords: (words: WordItem[]) => void;
  onSeek: (relTime: number) => void;
}

export function SubtitleEditor({
  clip,
  defaultLanguage,
  defaultModel,
  activeJob,
  onTranscribe,
  onUpdateWords,
  onSeek,
}: Props) {
  const [language, setLanguage] = useState(defaultLanguage || "auto");
  const [model, setModel] = useState(defaultModel || "small");

  const isTranscribing =
    clip.status === "transcribing" ||
    (activeJob?.type === "transcribe" &&
      (activeJob.status === "queued" || activeJob.status === "running"));

  const segments = useMemo(
    () => groupWordsClient(clip.words, clip.style.words_per_line),
    [clip.words, clip.style.words_per_line],
  );

  const handleWordEdit = (globalIndex: number, newValue: string) => {
    const next = [...clip.words];
    if (!next[globalIndex]) return;
    next[globalIndex] = { ...next[globalIndex], word: newValue };
    onUpdateWords(next);
  };

  const handleDeleteWord = (globalIndex: number) => {
    const next = clip.words.filter((_, idx) => idx !== globalIndex);
    onUpdateWords(next);
  };

  let cursor = 0;
  const segmentOffsets = segments.map((seg) => {
    const startIdx = cursor;
    cursor += seg.words.length;
    return startIdx;
  });

  return (
    <div className="space-y-4 text-xs">
      {/* Generate / Regenerate Controls */}
      <div className="rounded-xl border border-zinc-800 bg-zinc-950/70 p-3 space-y-2.5">
        <div className="grid grid-cols-2 gap-2">
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            disabled={isTranscribing}
            className="min-h-[38px] rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-zinc-200 focus:border-[#FE2C55] focus:outline-none"
          >
            <option value="auto">Bahasa: Auto</option>
            <option value="id">Indonesia</option>
            <option value="en">English</option>
          </select>
          <select
            value={model}
            onChange={(e) => setModel(e.target.value)}
            disabled={isTranscribing}
            className="min-h-[38px] rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-zinc-200 focus:border-[#FE2C55] focus:outline-none"
          >
            <option value="tiny">Tiny (Cepat)</option>
            <option value="base">Base</option>
            <option value="small">Small (Seimbang)</option>
            <option value="medium">Medium (Akurat)</option>
          </select>
        </div>

        <button
          type="button"
          onClick={() => onTranscribe({ language, whisper_model: model })}
          disabled={isTranscribing}
          className="flex min-h-[42px] w-full items-center justify-center gap-2 rounded-xl bg-[#FE2C55] py-2.5 font-semibold text-white shadow-md shadow-red-950/30 transition hover:bg-[#ff1f4b] disabled:opacity-60"
        >
          {isTranscribing ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Mentranskrip ({Math.round(activeJob?.progress ?? 15)}%)...
            </>
          ) : clip.words.length > 0 ? (
            <>
              <RefreshCw className="h-3.5 w-3.5" />
              Generate Ulang Subtitle (Whisper)
            </>
          ) : (
            <>
              <Sparkles className="h-3.5 w-3.5" />
              Generate Subtitle Otomatis
            </>
          )}
        </button>

        {isTranscribing && activeJob && (
          <div className="space-y-1">
            <div className="flex justify-between text-[11px] text-zinc-400">
              <span className="truncate">{activeJob.message}</span>
              <span className="font-mono text-[#FF4D6D]">
                {Math.round(activeJob.progress)}%
              </span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-800">
              <div
                className="h-full bg-gradient-to-r from-[#FF0033] to-[#FE2C55] transition-all duration-300"
                style={{ width: `${Math.max(6, activeJob.progress)}%` }}
              />
            </div>
          </div>
        )}

        {(clip.error_message || activeJob?.error) && !isTranscribing && (
          <div className="flex items-start gap-2 rounded-lg border border-amber-500/35 bg-red-950/55 px-3 py-2 text-[11px] text-red-200">
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
            <span className="break-words">
              <strong className="font-semibold">Error:</strong>{" "}
              {clip.error_message || activeJob?.error}
            </span>
          </div>
        )}
      </div>

      {/* Editable Word Segments */}
      {segments.length === 0 ? (
        <div className="flex flex-col items-center rounded-xl border border-dashed border-zinc-800 py-8 px-4 text-center text-zinc-500">
          <Captions className="mb-2 h-6 w-6 text-zinc-600" />
          <p className="font-medium text-zinc-400">Belum ada subtitle</p>
          <p className="mt-1 text-[11px]">
            Klik tombol di atas untuk menghasilkan subtitle word-by-word secara
            lokal dengan faster-whisper.
          </p>
        </div>
      ) : (
        <div className="space-y-2 lg:max-h-[450px] lg:overflow-y-auto lg:pr-1">
          <div className="flex items-center justify-between text-[11px] text-zinc-400">
            <span>
              {clip.words.length} kata dalam {segments.length} baris
            </span>
            <span>Klik waktu untuk loncat</span>
          </div>

          {segments.map((seg, segIdx) => {
            const baseIdx = segmentOffsets[segIdx];
            return (
              <div
                key={seg.id}
                className="rounded-xl border border-zinc-800/90 bg-zinc-950/70 p-2.5 space-y-2"
              >
                <div className="flex items-center justify-between">
                  <button
                    type="button"
                    onClick={() => onSeek(seg.start)}
                    className="rounded bg-[#FE2C55]/15 px-2 py-0.5 font-mono text-[11px] text-[#FF6B88] hover:bg-[#FE2C55]/25 transition"
                  >
                    {formatPreciseTime(seg.start)} –{" "}
                    {formatPreciseTime(seg.end)}
                  </button>
                  <span className="text-[10px] text-zinc-500">
                    Baris #{segIdx + 1}
                  </span>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {seg.words.map((w, wIdx) => {
                    const globalIdx = baseIdx + wIdx;
                    return (
                      <div
                        key={globalIdx}
                        className="group flex items-center rounded-lg border border-zinc-800 bg-zinc-900 focus-within:border-[#FE2C55]"
                      >
                        <input
                          type="text"
                          value={w.word}
                          onChange={(e) =>
                            handleWordEdit(globalIdx, e.target.value)
                          }
                          onFocus={() => onSeek(w.start)}
                          size={Math.max(3, w.word.length + 1)}
                          className="bg-transparent px-2 py-1.5 text-xs text-zinc-100 focus:outline-none"
                        />
                        <button
                          type="button"
                          onClick={() => handleDeleteWord(globalIdx)}
                          className="pr-1.5 pl-0.5 text-zinc-500 opacity-65 sm:opacity-0 sm:group-hover:opacity-100 hover:text-red-400 transition"
                          title="Hapus kata"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
