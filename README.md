# Clipper Studio — YouTube to Reels & TikTok

Aplikasi web modern untuk mengubah link YouTube (atau file MP4/MOV) menjadi klip vertikal **9:16 (1080×1920)** lengkap dengan **subtitle word-by-word** bergaya TikTok/CapCut.

## Fitur Utama

- **Import Instan**: Tempel link YouTube (`yt-dlp`) atau upload video MP4/MOV langsung.
- **Pemilihan Klip Fleksibel**:
  - **Manual Timestamp** (pilih Start/End langsung dari player).
  - **Auto-Split** (potong otomatis per 15s / 30s / 45s / 60s).
  - **AI Suggest Highlights** (opsional pakai Gemini API jika `GEMINI_API_KEY` diisi, dengan fallback heuristik lokal).
- **Subtitle Lokal Gratis (`faster-whisper`)**: Transkripsi cepat di CPU (`int8`) dengan _word-level timestamps_ untuk bahasa Indonesia, Inggris, maupun auto-detect.
- **Multi-Mode 9:16 Framing**:
  - **Smart Face Track** (OpenCV face tracking + EMA smoothing).
  - **Center Crop 9:16**.
  - **Blur Background** (video 16:9 utuh di tengah + latar blur).
- **Live 9:16 WYSIWYG Preview & Editor**: Edit teks per kata, ganti preset (_Hormozi Bold_, _TikTok Neon_, _CapCut Pop_, _Clean Box_), font, warna, ukuran, posisi vertikal, dan panduan _Safe Zone_ TikTok/Reels.
- **Personal-Cloud Ready**: Mendukung kunci PIN pribadi (`APP_ACCESS_KEY`), UI mobile-responsive, dan Docker siap deploy.

<!-- ## Menjalankan Secara Lokal (Windows)
1. Pastikan file opsional `backend/.env` sudah disalin dari `backend/.env.example` jika ingin mengisi `GEMINI_API_KEY` atau `APP_ACCESS_KEY`.
2. Jalankan 1 klik lewat PowerShell:
   ```powershell
   .\start.ps1
   ```
3. Buka **http://localhost:3000** di browser.

## Deploy Public untuk Pemakaian Pribadi
Lihat panduan lengkap di [DEPLOY.md](./DEPLOY.md) untuk opsi deploy ke **VPS / Google Compute Engine**, **Vercel + Google Cloud Run**, atau **akses gratis dari rumah via Tailscale / Cloudflare Tunnel**. -->
