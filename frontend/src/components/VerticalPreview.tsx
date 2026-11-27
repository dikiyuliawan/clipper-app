"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Eye,
  Heart,
  Loader2,
  MessageCircle,
  Pause,
  Play,
  RotateCcw,
  Share2,
  Shield,
  Sparkles,
} from "lucide-react";
import { api, buildMediaUrl } from "@/lib/api";
import { formatPreciseTime, getFontCss, groupWordsClient } from "@/lib/presets";
import {
  CameraKeyframe,
  Clip,
  FramingTrackResponse,
  Project,
} from "@/lib/types";

interface Props {
  project: Project;
  clip: Clip | null;
  seekRequest: { relTime: number; nonce: number } | null;
}

function computeObjectPositionPct(
  keyframes: CameraKeyframe[],
  relTime: number,
  srcW: number,
  srcH: number,
): number {
  if (!keyframes.length || srcW <= 0 || srcH <= 0) return 50;
  const cropW = srcH * (9 / 16);
  const maxX = srcW - cropW;
  if (maxX <= 8) return 50;

  let cx = keyframes[0].cx;
  if (relTime >= keyframes[keyframes.length - 1].t) {
    cx = keyframes[keyframes.length - 1].cx;
  } else {
    for (let i = 0; i < keyframes.length - 1; i++) {
      const curr = keyframes[i];
      const next = keyframes[i + 1];
      if (relTime >= curr.t && relTime < next.t) {
        if (next.is_cut || next.t <= curr.t) {
          cx = curr.cx;
        } else {
          const frac = (relTime - curr.t) / (next.t - curr.t);
          cx = curr.cx + (next.cx - curr.cx) * frac;
        }
        break;
      }
    }
  }

  const targetX = Math.max(0, Math.min(maxX, cx * srcW - cropW / 2));
  return (targetX / maxX) * 100;
}

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return `rgba(0,0,0,${alpha})`;
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export function VerticalPreview({ clip, seekRequest }: Props) {
  const fgVideoRef = useRef<HTMLVideoElement | null>(null);
  const bgVideoRef = useRef<HTMLVideoElement | null>(null);
  const frameRef = useRef<HTMLDivElement | null>(null);

  const [playing, setPlaying] = useState(false);
  const [buffering, setBuffering] = useState(true);
  const [relTime, setRelTime] = useState(0);
  const [showSafeZone, setShowSafeZone] = useState(false);
  const [previewMode, setPreviewMode] = useState<"live" | "rendered">("live");
  const [frameHeight, setFrameHeight] = useState(560);
  const [framingTrack, setFramingTrack] = useState<FramingTrackResponse | null>(
    null,
  );
  const [loadingTrack, setLoadingTrack] = useState(false);

  const speakerFocus = clip?.style.speaker_focus || "auto";

  // Fetch cached/computed Active Speaker framing track so Live Editor matches FFmpeg 1:1
  useEffect(() => {
    if (!clip || clip.framing_mode !== "face_track") {
      setFramingTrack(null);
      setLoadingTrack(false);
      return;
    }
    let active = true;
    setLoadingTrack(true);
    api
      .getFramingTrack(clip.id, speakerFocus)
      .then((res) => {
        if (active) setFramingTrack(res);
      })
      .catch(() => {
        if (active) setFramingTrack(null);
      })
      .finally(() => {
        if (active) setLoadingTrack(false);
      });
    return () => {
      active = false;
    };
  }, [
    clip?.id,
    clip?.start_time,
    clip?.end_time,
    clip?.framing_mode,
    speakerFocus,
  ]);

  useEffect(() => {
    if (!clip?.output_url) {
      setPreviewMode("live");
    }
  }, [clip?.id, clip?.output_url]);

  useEffect(() => {
    const el = frameRef.current;
    if (!el) return;
    const obs = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect.height > 0) {
          setFrameHeight(entry.contentRect.height);
        }
      }
    });
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  useEffect(() => {
    if (!clip || previewMode !== "live") return;
    setPlaying(false);
    setRelTime(0);
    setBuffering(true);
    const vid = fgVideoRef.current;
    if (vid) {
      vid.pause();
      vid.currentTime = 0;
    }
    if (bgVideoRef.current) {
      bgVideoRef.current.pause();
      bgVideoRef.current.currentTime = 0;
    }
  }, [clip?.id, clip?.start_time, clip?.end_time, previewMode]);

  useEffect(() => {
    if (!seekRequest || !clip || previewMode !== "live") return;
    const vid = fgVideoRef.current;
    if (!vid) return;
    const target = Math.min(clip.duration, Math.max(0, seekRequest.relTime));
    vid.currentTime = target;
    if (bgVideoRef.current) bgVideoRef.current.currentTime = target;
    setRelTime(target);
  }, [seekRequest, clip, previewMode]);

  useEffect(() => {
    if (previewMode !== "live" || !clip) return;
    let rafId = 0;
    const tick = () => {
      const vid = fgVideoRef.current;
      if (vid && !vid.paused) {
        setRelTime(Math.max(0, vid.currentTime));
      }
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [clip, previewMode]);

  const segments = useMemo(() => {
    if (!clip) return [];
    return groupWordsClient(clip.words, clip.style.words_per_line);
  }, [clip]);

  const activeSegment = useMemo(() => {
    return (
      segments.find(
        (seg) => relTime >= seg.start - 0.04 && relTime <= seg.end + 0.08,
      ) || null
    );
  }, [segments, relTime]);

  const togglePlay = () => {
    const vid = fgVideoRef.current;
    if (!vid || !clip) return;
    if (vid.paused) {
      if (vid.ended || vid.currentTime >= clip.duration - 0.05) {
        vid.currentTime = 0;
      }
      vid.play().catch(() => {});
      if (bgVideoRef.current && previewMode === "live") {
        bgVideoRef.current.currentTime = vid.currentTime;
        bgVideoRef.current.play().catch(() => {});
      }
      setPlaying(true);
    } else {
      vid.pause();
      if (bgVideoRef.current) bgVideoRef.current.pause();
      setPlaying(false);
    }
  };

  const handleScrub = (newRel: number) => {
    if (!clip || !fgVideoRef.current) return;
    const clamped = Math.max(0, Math.min(clip.duration, newRel));
    fgVideoRef.current.currentTime = clamped;
    if (bgVideoRef.current) bgVideoRef.current.currentTime = clamped;
    setRelTime(clamped);
  };

  const activeObjectPosPct = useMemo(() => {
    if (
      clip?.framing_mode !== "face_track" ||
      !framingTrack?.keyframes.length
    ) {
      return 50;
    }
    return computeObjectPositionPct(
      framingTrack.keyframes,
      relTime,
      framingTrack.src_w,
      framingTrack.src_h,
    );
  }, [clip?.framing_mode, framingTrack, relTime]);

  if (!clip) {
    return (
      <div className="flex min-h-[380px] sm:min-h-[460px] flex-col items-center justify-center rounded-2xl border border-dashed border-zinc-800 bg-[#121216] p-8 text-center">
        <Sparkles className="mb-3 h-8 w-8 text-[#FF4D6D]" />
        <h3 className="text-sm font-semibold text-white">
          Preview 9:16 Siap Digunakan
        </h3>
        <p className="mt-1 max-w-xs text-xs text-zinc-400">
          Tambahkan klip di tab Klip (Manual, Auto-Split, atau AI Suggest) untuk
          mulai mengedit subtitle dan melihat preview Reels/TikTok.
        </p>
      </div>
    );
  }

  const scaleFactor = frameHeight / 1920;
  const scaledFontSize = Math.max(
    12,
    Math.round(clip.style.font_size * scaleFactor),
  );
  const scaledStroke = Math.max(
    0,
    clip.style.outline_width * scaleFactor * 1.4,
  );
  const videoSrc = buildMediaUrl(
    `/api/clips/${clip.id}/preview`,
    `v=${clip.start_time}_${clip.end_time}`,
  );
  const renderedSrc = clip.output_url ? buildMediaUrl(clip.output_url) : "";

  return (
    <div className="flex flex-col items-center gap-3 rounded-2xl border border-zinc-800/90 bg-[#121216] p-3.5 sm:p-4">
      {/* Top Preview Mode Bar */}
      <div className="flex w-full items-center justify-between gap-2 text-xs">
        <div className="inline-flex rounded-lg bg-zinc-900 p-0.5 ring-1 ring-zinc-800">
          <button
            type="button"
            onClick={() => setPreviewMode("live")}
            className={`rounded-md px-2.5 py-1.5 font-semibold transition ${
              previewMode === "live"
                ? "bg-[#FE2C55] text-white"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            Live Editor
          </button>
          <button
            type="button"
            disabled={!clip.output_url}
            onClick={() => setPreviewMode("rendered")}
            className={`rounded-md px-2.5 py-1.5 font-semibold transition disabled:opacity-40 ${
              previewMode === "rendered"
                ? "bg-emerald-600 text-white"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            Hasil MP4
          </button>
        </div>

        <button
          type="button"
          onClick={() => setShowSafeZone((v) => !v)}
          className={`flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition ${
            showSafeZone
              ? "border-[#FE2C55]/45 bg-[#FE2C55]/15 text-[#FF6B88]"
              : "border-zinc-800 bg-zinc-900 text-zinc-400 hover:text-zinc-200"
          }`}
          title="Tampilkan panduan area tombol TikTok/Reels"
        >
          <Shield className="h-3 w-3" />
          Safe Zone
        </button>
      </div>

      {/* 9:16 Phone Canvas — adaptive sizing so controls fit cleanly on mobile screens */}
      <div
        ref={frameRef}
        className="relative aspect-[9/16] w-full max-w-[260px] sm:max-w-[310px] lg:max-w-[330px] overflow-hidden rounded-[24px] sm:rounded-[26px] border-2 border-zinc-800 bg-black shadow-2xl select-none"
      >
        {previewMode === "rendered" && renderedSrc ? (
          <video
            key={renderedSrc}
            src={renderedSrc}
            controls
            playsInline
            className="h-full w-full object-contain bg-black"
          />
        ) : (
          <>
            {clip.framing_mode === "blur_bg" && videoSrc && (
              <video
                key={`bg-${videoSrc}`}
                ref={bgVideoRef}
                src={videoSrc}
                muted
                loop
                playsInline
                preload="auto"
                className="pointer-events-none absolute inset-0 h-full w-full scale-110 object-cover blur-xl brightness-75"
              />
            )}

            {videoSrc && (
              <video
                key={`fg-${videoSrc}`}
                ref={fgVideoRef}
                src={videoSrc}
                loop
                playsInline
                preload="auto"
                onClick={togglePlay}
                onLoadedData={() => setBuffering(false)}
                onCanPlay={() => setBuffering(false)}
                onWaiting={() => setBuffering(true)}
                onPlaying={() => setBuffering(false)}
                onPause={() => {
                  setPlaying(false);
                  if (bgVideoRef.current) bgVideoRef.current.pause();
                }}
                onPlay={() => {
                  setPlaying(true);
                  if (bgVideoRef.current) {
                    bgVideoRef.current.currentTime =
                      fgVideoRef.current?.currentTime || 0;
                    bgVideoRef.current.play().catch(() => {});
                  }
                }}
                style={
                  clip.framing_mode === "face_track"
                    ? {
                        objectPosition: `${activeObjectPosPct.toFixed(2)}% 50%`,
                      }
                    : undefined
                }
                className={`relative z-10 h-full w-full cursor-pointer ${
                  clip.framing_mode === "blur_bg"
                    ? "object-contain"
                    : "object-cover"
                }`}
              />
            )}

            {buffering && (
              <div className="pointer-events-none absolute inset-0 z-20 flex flex-col items-center justify-center bg-black/55 backdrop-blur-xs">
                <Loader2 className="h-7 w-7 animate-spin text-[#FF4D6D]" />
                <span className="mt-2 text-[11px] text-zinc-300">
                  Menyiapkan preview klip...
                </span>
              </div>
            )}

            {/* Framing badge */}
            <div className="pointer-events-none absolute left-3 top-3 z-20 flex items-center gap-1.5 rounded-full bg-black/60 px-2.5 py-1 text-[10px] font-medium text-zinc-200 backdrop-blur">
              {loadingTrack ? (
                <Loader2 className="h-3 w-3 animate-spin text-[#FF4D6D]" />
              ) : (
                <Eye className="h-3 w-3 text-[#FF4D6D]" />
              )}
              {clip.framing_mode === "face_track"
                ? loadingTrack
                  ? "Smart Face • Menganalisis pembicara..."
                  : speakerFocus === "left"
                    ? "Smart Face • Kiri"
                    : speakerFocus === "right"
                      ? "Smart Face • Kanan"
                      : "Smart Face • Auto Pembicara"
                : clip.framing_mode === "blur_bg"
                  ? "Blur Background"
                  : "Center Crop 9:16"}
            </div>

            {/* Real-time Subtitle Overlay */}
            {activeSegment && (
              <div
                className="pointer-events-none absolute inset-x-3 z-30 flex justify-center text-center"
                style={{
                  top: `${Math.round(clip.style.position_y * 100)}%`,
                  transform: "translateY(-50%)",
                }}
              >
                <div
                  className="inline-flex flex-wrap items-center justify-center gap-x-1.5 gap-y-0.5 rounded-lg px-2.5 py-1 leading-tight"
                  style={{
                    fontFamily: getFontCss(clip.style.font_family),
                    fontSize: `${scaledFontSize}px`,
                    fontWeight: 800,
                    textTransform: clip.style.uppercase ? "uppercase" : "none",
                    backgroundColor: clip.style.background_box
                      ? hexToRgba(
                          clip.style.background_color,
                          clip.style.background_opacity,
                        )
                      : "transparent",
                  }}
                >
                  {activeSegment.words.map((w, idx) => {
                    const isActive =
                      relTime >= w.start - 0.03 && relTime <= w.end + 0.05;
                    const textShadow =
                      !clip.style.background_box && scaledStroke > 0
                        ? `0 0 ${Math.max(2, scaledStroke * 2)}px ${clip.style.outline_color}, ${scaledStroke}px ${scaledStroke}px 0 ${clip.style.outline_color}, -${scaledStroke}px -${scaledStroke}px 0 ${clip.style.outline_color}, ${scaledStroke}px -${scaledStroke}px 0 ${clip.style.outline_color}, -${scaledStroke}px ${scaledStroke}px 0 ${clip.style.outline_color}`
                        : "none";
                    return (
                      <span
                        key={`${idx}-${w.start}`}
                        className="inline-block transition-transform duration-75"
                        style={{
                          color: isActive
                            ? clip.style.highlight_color
                            : clip.style.primary_color,
                          transform:
                            isActive && clip.style.pop_animation
                              ? "scale(1.1)"
                              : "scale(1)",
                          textShadow,
                        }}
                      >
                        {w.word}
                      </span>
                    );
                  })}
                </div>
              </div>
            )}

            {/* TikTok / Reels Safe Zone Guide */}
            {showSafeZone && (
              <div className="pointer-events-none absolute inset-0 z-20">
                <div className="absolute bottom-14 right-2.5 flex flex-col items-center gap-3 opacity-45">
                  <Heart className="h-5 w-5 text-white" />
                  <MessageCircle className="h-5 w-5 text-white" />
                  <Share2 className="h-5 w-5 text-white" />
                </div>
                <div className="absolute inset-x-0 bottom-0 h-[14%] border-t border-dashed border-white/25 bg-black/25 px-3 pt-1.5">
                  <span className="text-[9px] uppercase tracking-wider text-white/60">
                    Panduan UI TikTok / Reels (tidak ikut dirender)
                  </span>
                </div>
              </div>
            )}
          </>
        )}
      </div>

      {/* Custom Playback Scrubber for Live Editor */}
      {previewMode === "live" && (
        <div className="w-full max-w-[260px] sm:max-w-[310px] lg:max-w-[330px] space-y-2">
          <input
            type="range"
            min={0}
            max={Math.max(0.1, clip.duration)}
            step={0.05}
            value={Math.min(relTime, clip.duration)}
            onChange={(e) => handleScrub(parseFloat(e.target.value))}
            className="w-full accent-[#FE2C55] cursor-pointer"
          />
          <div className="flex items-center justify-between text-xs text-zinc-400">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={togglePlay}
                className="flex h-10 w-10 sm:h-9 sm:w-9 items-center justify-center rounded-full bg-[#FE2C55] text-white shadow shadow-red-950/40 hover:bg-[#ff1f4b] transition"
              >
                {playing ? (
                  <Pause className="h-4 w-4" />
                ) : (
                  <Play className="h-4 w-4 ml-0.5" />
                )}
              </button>
              <button
                type="button"
                onClick={() => handleScrub(0)}
                className="flex h-10 w-10 sm:h-9 sm:w-9 items-center justify-center rounded-full bg-zinc-800 text-zinc-300 hover:bg-zinc-700"
                title="Ulang dari awal klip"
              >
                <RotateCcw className="h-4 w-4" />
              </button>
            </div>
            <span className="font-mono text-[11px]">
              {formatPreciseTime(relTime)} / {formatPreciseTime(clip.duration)}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
