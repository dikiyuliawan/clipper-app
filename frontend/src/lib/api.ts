import {
  Clip,
  FramingMode,
  FramingTrackResponse,
  HealthInfo,
  Job,
  Project,
  SpeakerFocus,
  SubtitleStyle,
  SuggestedClip,
  WordItem,
} from "./types";

export const API_BASE =
  (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");

const TOKEN_STORAGE_KEY = "clipper_access_token";

export function getStoredToken(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem(TOKEN_STORAGE_KEY) || "";
}

export function setStoredToken(token: string): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export function buildMediaUrl(path: string | null | undefined, extraQuery = ""): string {
  if (!path) return "";
  const token = getStoredToken();
  const base = path.startsWith("http") ? path : `${API_BASE}${path}`;
  const params = new URLSearchParams(extraQuery);
  if (token) {
    params.set("token", token);
  }
  const qs = params.toString();
  return qs ? `${base}${base.includes("?") ? "&" : "?"}${qs}` : base;
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) message = String(data.detail);
    } catch {
      // ignore parse errors
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => apiFetch<HealthInfo>("/api/health"),

  authStatus: () =>
    apiFetch<{ auth_required: boolean; authenticated: boolean }>("/api/auth/status"),

  login: async (accessKey: string) => {
    const res = await apiFetch<{ authenticated: boolean; token: string }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ access_key: accessKey }),
    });
    if (res.token) setStoredToken(res.token);
    return res;
  },

  logout: async () => {
    setStoredToken("");
    return apiFetch<{ authenticated: boolean }>("/api/auth/logout", { method: "POST" });
  },

  listProjects: () => apiFetch<Project[]>("/api/projects"),

  createProject: (payload: {
    youtube_url: string;
    language: string;
    whisper_model: string;
  }) =>
    apiFetch<{ project: Project; job: Job }>("/api/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  uploadProject: (file: File, options: { title?: string; language: string; whisper_model: string }) => {
    const form = new FormData();
    form.append("file", file);
    if (options.title) form.append("title", options.title);
    form.append("language", options.language);
    form.append("whisper_model", options.whisper_model);
    return apiFetch<{ project: Project }>("/api/projects/upload", {
      method: "POST",
      body: form,
    });
  },

  getProject: (id: string) => apiFetch<{ project: Project; clips: Clip[] }>(`/api/projects/${id}`),

  deleteProject: (id: string) =>
    apiFetch<{ deleted: boolean }>(`/api/projects/${id}`, { method: "DELETE" }),

  createClip: (
    projectId: string,
    payload: {
      title: string;
      start_time: number;
      end_time: number;
      framing_mode: FramingMode;
      style: SubtitleStyle;
      auto_transcribe: boolean;
      language?: string;
      whisper_model?: string;
    }
  ) =>
    apiFetch<{ clip: Clip; job: Job | null }>(`/api/projects/${projectId}/clips`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  autoSplit: (
    projectId: string,
    payload: {
      segment_duration: number;
      start_time: number;
      end_time?: number;
      max_clips: number;
      framing_mode: FramingMode;
      style: SubtitleStyle;
      auto_transcribe: boolean;
    }
  ) =>
    apiFetch<{ clips: Clip[]; jobs: Job[] }>(`/api/projects/${projectId}/auto-split`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  suggestHighlights: (
    projectId: string,
    payload: { max_clips: number; min_duration: number; max_duration: number }
  ) =>
    apiFetch<{ suggestions: SuggestedClip[]; gemini_enabled: boolean }>(
      `/api/projects/${projectId}/suggest-highlights`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  renderAllClips: (projectId: string) =>
    apiFetch<{ jobs: Job[] }>(`/api/projects/${projectId}/render-all`, { method: "POST" }),

  updateClip: (
    clipId: string,
    payload: Partial<{
      title: string;
      start_time: number;
      end_time: number;
      framing_mode: FramingMode;
      style: SubtitleStyle;
      words: WordItem[];
    }>
  ) =>
    apiFetch<Clip>(`/api/clips/${clipId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteClip: (clipId: string) =>
    apiFetch<{ deleted: boolean }>(`/api/clips/${clipId}`, { method: "DELETE" }),

  transcribeClip: (clipId: string, payload?: { language?: string; whisper_model?: string }) =>
    apiFetch<{ job: Job }>(`/api/clips/${clipId}/transcribe`, {
      method: "POST",
      body: JSON.stringify(payload || {}),
    }),

  renderClip: (clipId: string) =>
    apiFetch<{ job: Job }>(`/api/clips/${clipId}/render`, { method: "POST" }),

  getFramingTrack: (clipId: string, focus: SpeakerFocus = "auto", refresh = false) =>
    apiFetch<FramingTrackResponse>(
      `/api/clips/${clipId}/framing-track?focus=${encodeURIComponent(focus)}&refresh=${refresh}`
    ),

  getJob: (jobId: string) => apiFetch<Job>(`/api/jobs/${jobId}`),
};

export function subscribeJob(
  jobId: string,
  onUpdate: (job: Job) => void,
  onError?: (err: Error) => void
): () => void {
  const url = buildMediaUrl(`/api/jobs/${jobId}/stream`);
  let closed = false;
  let pollTimer: ReturnType<typeof setInterval> | null = null;
  let es: EventSource | null = null;

  const stop = () => {
    closed = true;
    if (es) es.close();
    if (pollTimer) clearInterval(pollTimer);
  };

  const startPollingFallback = () => {
    if (pollTimer || closed) return;
    pollTimer = setInterval(async () => {
      try {
        const job = await api.getJob(jobId);
        onUpdate(job);
        if (job.status === "completed" || job.status === "failed") {
          stop();
        }
      } catch (e) {
        if (onError) onError(e instanceof Error ? e : new Error("Polling failed"));
      }
    }, 1500);
  };

  try {
    es = new EventSource(url, { withCredentials: true });
    es.onmessage = (event) => {
      try {
        const parsed = JSON.parse(event.data) as Job;
        if (parsed && parsed.id) {
          onUpdate(parsed);
          if (parsed.status === "completed" || parsed.status === "failed") {
            stop();
          }
        }
      } catch {
        // ignore keep-alive or malformed lines
      }
    };
    es.onerror = () => {
      if (es) es.close();
      es = null;
      startPollingFallback();
    };
  } catch {
    startPollingFallback();
  }

  return stop;
}
