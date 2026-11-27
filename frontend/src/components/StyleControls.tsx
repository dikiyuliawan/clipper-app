"use client";

import React from "react";
import { Crop, ScanFace, Sparkles } from "lucide-react";
import { FONT_OPTIONS, SUBTITLE_PRESETS } from "@/lib/presets";
import { FramingMode, SpeakerFocus, SubtitleStyle } from "@/lib/types";

interface Props {
  framingMode: FramingMode;
  style: SubtitleStyle;
  onChangeFraming: (mode: FramingMode) => void;
  onChangeStyle: (style: SubtitleStyle) => void;
}

const FRAMING_OPTIONS: {
  mode: FramingMode;
  title: string;
  desc: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  {
    mode: "face_track",
    title: "Smart Face",
    desc: "Ikuti wajah pembicara",
    icon: ScanFace,
  },
  {
    mode: "center_crop",
    title: "Center Crop",
    desc: "Potong tengah 9:16",
    icon: Crop,
  },
  {
    mode: "blur_bg",
    title: "Blur BG",
    desc: "Video utuh + blur",
    icon: Sparkles,
  },
];

export function StyleControls({
  framingMode,
  style,
  onChangeFraming,
  onChangeStyle,
}: Props) {
  const patch = (partial: Partial<SubtitleStyle>) => {
    onChangeStyle({ ...style, ...partial });
  };

  return (
    <div className="space-y-5 text-xs lg:max-h-[560px] lg:overflow-y-auto lg:pr-1">
      {/* Framing Mode */}
      <div>
        <h4 className="mb-2 font-semibold text-zinc-300">Mode Framing 9:16</h4>
        <div className="grid grid-cols-3 gap-2">
          {FRAMING_OPTIONS.map((opt) => {
            const Icon = opt.icon;
            const active = framingMode === opt.mode;
            return (
              <button
                key={opt.mode}
                type="button"
                onClick={() => onChangeFraming(opt.mode)}
                className={`flex flex-col items-start rounded-xl border p-2 sm:p-2.5 text-left transition ${
                  active
                    ? "border-[#FE2C55] bg-[#FE2C55]/15 text-white"
                    : "border-zinc-800 bg-zinc-950/70 text-zinc-400 hover:border-zinc-700 hover:text-zinc-200"
                }`}
              >
                <Icon className={`mb-1.5 h-4 w-4 ${active ? "text-[#FF4D6D]" : "text-zinc-500"}`} />
                <span className="font-semibold text-[11px] leading-tight">{opt.title}</span>
                <span className="mt-0.5 text-[10px] leading-tight text-zinc-500">{opt.desc}</span>
              </button>
            );
          })}
        </div>

        {/* Multi-person Speaker Focus Selector (only for Smart Face) */}
        {framingMode === "face_track" && (
          <div className="mt-2.5 rounded-xl border border-zinc-800/90 bg-zinc-950/70 p-2.5">
            <div className="mb-1.5 flex items-center justify-between text-[11px]">
              <span className="font-medium text-zinc-300">Fokus Pembicara (Shot 2+ Orang)</span>
              <span className="text-[10px] text-zinc-500">Deteksi bibir & rahang</span>
            </div>
            <div className="grid grid-cols-3 gap-1.5">
              {(
                [
                  { id: "auto", label: "Auto Pembicara" },
                  { id: "left", label: "Orang Kiri" },
                  { id: "right", label: "Orang Kanan" },
                ] as { id: SpeakerFocus; label: string }[]
              ).map((opt) => {
                const active = (style.speaker_focus || "auto") === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => patch({ speaker_focus: opt.id })}
                    className={`min-h-[34px] rounded-lg px-2 py-1.5 text-[11px] font-semibold transition ${
                      active
                        ? "bg-[#FE2C55] text-white shadow shadow-red-950/30"
                        : "border border-zinc-800 bg-zinc-900 text-zinc-400 hover:border-zinc-700 hover:text-zinc-200"
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {/* Subtitle Presets */}
      <div>
        <h4 className="mb-2 font-semibold text-zinc-300">Preset Gaya Subtitle</h4>
        <div className="grid grid-cols-2 gap-2">
          {SUBTITLE_PRESETS.map((preset) => {
            const active = style.preset_id === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => onChangeStyle({ ...preset.style })}
                className={`rounded-xl border p-2.5 text-left transition ${
                  active
                    ? "border-[#FE2C55] bg-[#FE2C55]/15"
                    : "border-zinc-800 bg-zinc-950/70 hover:border-zinc-700"
                }`}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="font-semibold text-zinc-100">{preset.name}</span>
                  <span
                    className="h-3.5 w-3.5 shrink-0 rounded-full ring-1 ring-white/20"
                    style={{ backgroundColor: preset.style.highlight_color }}
                  />
                </div>
                <p className="mt-1 text-[10px] text-zinc-400">{preset.tagline}</p>
              </button>
            );
          })}
        </div>
      </div>

      {/* Typography */}
      <div className="space-y-3.5 rounded-xl border border-zinc-800 bg-zinc-950/60 p-3">
        <div>
          <label className="mb-1 block text-zinc-400">Font</label>
          <select
            value={style.font_family}
            onChange={(e) => patch({ font_family: e.target.value, preset_id: "custom" })}
            className="w-full min-h-[38px] rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-2 text-zinc-100 focus:border-[#FE2C55] focus:outline-none"
          >
            {FONT_OPTIONS.map((f) => (
              <option key={f.value} value={f.value}>
                {f.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <div className="mb-1 flex justify-between text-zinc-400">
            <span>Ukuran Font</span>
            <span className="font-mono text-zinc-200">{style.font_size}px</span>
          </div>
          <input
            type="range"
            min={36}
            max={120}
            value={style.font_size}
            onChange={(e) => patch({ font_size: Number(e.target.value), preset_id: "custom" })}
            className="w-full accent-[#FE2C55]"
          />
        </div>

        <div>
          <div className="mb-1 flex justify-between text-zinc-400">
            <span>Kata Per Baris</span>
            <span className="font-mono text-zinc-200">{style.words_per_line} kata</span>
          </div>
          <input
            type="range"
            min={1}
            max={6}
            value={style.words_per_line}
            onChange={(e) => patch({ words_per_line: Number(e.target.value) })}
            className="w-full accent-[#FE2C55]"
          />
        </div>

        <div>
          <div className="mb-1 flex justify-between text-zinc-400">
            <span>Posisi Vertikal (Atas ↔ Bawah)</span>
            <span className="font-mono text-zinc-200">{Math.round(style.position_y * 100)}%</span>
          </div>
          <input
            type="range"
            min={0.18}
            max={0.86}
            step={0.01}
            value={style.position_y}
            onChange={(e) => patch({ position_y: Number(e.target.value) })}
            className="w-full accent-[#FE2C55]"
          />
        </div>

        {/* Colors */}
        <div className="grid grid-cols-3 gap-2 pt-1">
          <label className="flex flex-col gap-1 text-zinc-400">
            <span>Warna Aktif</span>
            <input
              type="color"
              value={style.highlight_color}
              onChange={(e) => patch({ highlight_color: e.target.value.toUpperCase(), preset_id: "custom" })}
              className="h-9 w-full cursor-pointer rounded-lg border border-zinc-700 bg-transparent"
            />
          </label>
          <label className="flex flex-col gap-1 text-zinc-400">
            <span>Teks Dasar</span>
            <input
              type="color"
              value={style.primary_color}
              onChange={(e) => patch({ primary_color: e.target.value.toUpperCase(), preset_id: "custom" })}
              className="h-9 w-full cursor-pointer rounded-lg border border-zinc-700 bg-transparent"
            />
          </label>
          <label className="flex flex-col gap-1 text-zinc-400">
            <span>Outline</span>
            <input
              type="color"
              value={style.outline_color}
              onChange={(e) => patch({ outline_color: e.target.value.toUpperCase(), preset_id: "custom" })}
              className="h-9 w-full cursor-pointer rounded-lg border border-zinc-700 bg-transparent"
            />
          </label>
        </div>

        <div>
          <div className="mb-1 flex justify-between text-zinc-400">
            <span>Ketebalan Outline</span>
            <span className="font-mono text-zinc-200">{style.outline_width}</span>
          </div>
          <input
            type="range"
            min={0}
            max={12}
            step={0.5}
            value={style.outline_width}
            onChange={(e) => patch({ outline_width: Number(e.target.value), preset_id: "custom" })}
            className="w-full accent-[#FE2C55]"
          />
        </div>

        {/* Toggles */}
        <div className="grid grid-cols-2 gap-2 pt-1">
          <label className="flex min-h-[40px] items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900/70 px-2.5 py-2 text-zinc-200 cursor-pointer">
            <input
              type="checkbox"
              checked={style.uppercase}
              onChange={(e) => patch({ uppercase: e.target.checked })}
              className="h-4 w-4 accent-[#FE2C55]"
            />
            UPPERCASE
          </label>
          <label className="flex min-h-[40px] items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900/70 px-2.5 py-2 text-zinc-200 cursor-pointer">
            <input
              type="checkbox"
              checked={style.pop_animation}
              onChange={(e) => patch({ pop_animation: e.target.checked })}
              className="h-4 w-4 accent-[#FE2C55]"
            />
            Efek Pop Kata
          </label>
          <label className="col-span-2 flex min-h-[40px] items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900/70 px-2.5 py-2 text-zinc-200 cursor-pointer">
            <input
              type="checkbox"
              checked={style.background_box}
              onChange={(e) => patch({ background_box: e.target.checked, preset_id: "custom" })}
              className="h-4 w-4 accent-[#FE2C55]"
            />
            Kotak Latar Subtitle (Style Clean Box)
          </label>
        </div>
      </div>
    </div>
  );
}
