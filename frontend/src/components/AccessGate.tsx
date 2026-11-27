"use client";

import React, { useEffect, useState } from "react";
import { Lock, LogOut, Scissors } from "lucide-react";
import { api } from "@/lib/api";

export function AccessGate({ children }: { children: React.ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [authRequired, setAuthRequired] = useState(false);
  const [authenticated, setAuthenticated] = useState(true);
  const [passcode, setPasscode] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .authStatus()
      .then((res) => {
        if (!active) return;
        setAuthRequired(res.auth_required);
        setAuthenticated(res.authenticated);
      })
      .catch(() => {
        if (!active) return;
        setAuthRequired(false);
        setAuthenticated(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleUnlock = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await api.login(passcode);
      setAuthenticated(true);
      setPasscode("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Passcode salah");
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogout = async () => {
    try {
      await api.logout();
    } finally {
      setAuthenticated(false);
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#09090b]">
        <div className="flex items-center gap-3 text-zinc-400">
          <div className="h-5 w-5 animate-spin rounded-full border-2 border-[#FE2C55] border-t-transparent" />
          <span className="text-sm">Memuat Clipper Studio...</span>
        </div>
      </div>
    );
  }

  if (authRequired && !authenticated) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#09090b] p-4">
        <div className="w-full max-w-sm rounded-2xl border border-zinc-800 bg-[#121216] p-6 sm:p-7 shadow-2xl">
          <div className="mb-6 flex flex-col items-center text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-[#FE2C55]/15 text-[#FF4D6D] ring-1 ring-[#FE2C55]/35">
              <Lock className="h-6 w-6" />
            </div>
            <h1 className="text-xl font-bold text-white">Clipper Studio</h1>
            <p className="mt-1 text-xs text-zinc-400">
              Masukkan Personal Access Key untuk mengakses studio pribadi Anda.
            </p>
          </div>
          <form onSubmit={handleUnlock} className="space-y-4">
            <input
              type="password"
              value={passcode}
              onChange={(e) => setPasscode(e.target.value)}
              placeholder="Personal PIN / Access Key"
              className="w-full min-h-[46px] rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-3 text-sm text-white placeholder-zinc-500 focus:border-[#FE2C55] focus:outline-none"
              autoFocus
              required
            />
            {error && <p className="text-xs text-amber-300">{error}</p>}
            <button
              type="submit"
              disabled={submitting}
              className="w-full min-h-[46px] rounded-xl bg-gradient-to-r from-[#FF0033] to-[#FE2C55] py-3 text-sm font-semibold text-white shadow-lg shadow-red-950/40 transition hover:brightness-110 disabled:opacity-60"
            >
              {submitting ? "Memverifikasi..." : "Buka Studio"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col">
      {authRequired && authenticated && (
        <div className="flex items-center justify-between border-b border-zinc-800/80 bg-zinc-950/90 px-4 py-1.5 text-xs text-zinc-400">
          <span className="flex items-center gap-1.5">
            <Scissors className="h-3.5 w-3.5 text-[#FF4D6D]" />
            Mode Akses Pribadi Aktif
          </span>
          <button
            onClick={handleLogout}
            className="flex items-center gap-1 text-zinc-400 hover:text-white"
          >
            <LogOut className="h-3.5 w-3.5" /> Kunci
          </button>
        </div>
      )}
      <div className="flex-1">{children}</div>
    </div>
  );
}
