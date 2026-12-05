# YouTube → MP3/MP4 Converter — Design

Date: 2026-12-05 · Status: draft, awaiting owner approval

## Intent and why

A private converter for the owner and their friends to save songs from YouTube
for offline listening. It works like ytmp3.gl (paste a link → convert →
download) but with the owner's own look. It must be always reachable, fast,
and "accurate": good audio, and files that show the right title, artist and
cover art in a phone's music player.

## Goals

- Paste a YouTube link (or use a Paste button) and see the video's title,
  channel and thumbnail.
- Choose **MP3** (128k / 192k / 320k) or **MP4** (360p / 720p / 1080p).
- See conversion progress, then download the file with a clean file name
  (`Song Title - Artist.mp3`).
- MP3 files carry embedded title, artist and cover art.
- Mobile-first web page (most use is on phones), works on laptops too.
- Simple shared access code so only friends can use it.
- Recent downloads list (the history button in the mockup), stored in the
  browser only.

## Non-goals (v1)

- Whole-playlist downloads (a playlist link converts only the one video in it).
- User accounts, ads, SEO, a public landing page.
- A native Android/iOS app.

## Anti-goals (failure even if it "works")

- Anyone on the internet can use it.
- Slow or unclear: no progress shown, or the page looks stuck.
- Files that land in the music player as "videoplayback.mp3" with no cover.

## Constraints

- Hosting: ethiodeploy, which deploys this GitHub repo to **Fly.io**
  ("Launch from GitHub", Docker-based, Fly machine). Default machine shown is
  shared-cpu-1x / 256MB / iad; **use 512MB** (ffmpeg merging MP4 at 256MB risks
  out-of-memory).
- Free/cheap shared hosting uses data-center IPs, which YouTube sometimes
  blocks ("Sign in to confirm you're not a bot"). The app must support an
  optional cookies secret and show a clear error when blocked.
- Fly machines may auto-stop when idle; first request after idle wakes it in
  a few seconds. Acceptable.
- YouTube's best audio is roughly 128–160 kbps Opus/AAC. "320k" re-encodes to
  a higher bitrate but cannot add quality the source doesn't have. The UI keeps
  the choice (owner wants it like ytmp3.gl); 192k is the default.

## Approaches considered

1. **Small VPS (~$4–6/mo)**: most reliable, always on. Not chosen (owner
   prefers free/cheap platform hosting).
2. **Owner's home computer + tunnel**: free, fewer YouTube blocks, but offline
   whenever the computer is off. Not chosen.
3. **Platform hosting (ethiodeploy / Fly.io)** — **chosen by the owner.**
   Packaged as a Docker image, so it can move to a VPS later with no code
   change if YouTube blocking becomes a problem.

## How it is built (decided)

- **Backend:** Python 3.12, FastAPI + uvicorn, **yt-dlp** for fetching,
  **ffmpeg** (installed in the Docker image) for MP3 encoding, MP4 merging and
  cover-art embedding.
- **Frontend:** one static HTML/CSS/JS page served by FastAPI. No framework.
- **Look:** theme 3 "Sunset Warm" from the samples canvas
  (https://claude.ai/artifact/SWwwyg8VAqFRYr94a3FFF5): background `#FFF6EC`,
  cards `#FFFFFF`, text `#2B1A10`, muted `#6E5646`, lines `#F0DCC8`,
  accent `#E2561B` (white text on it), selected chips `#2B1A10` on cream,
  22px corner radius, DM Sans font.
- **Deploy:** `Dockerfile` + `fly.toml` at repo root (internal port 8080,
  512MB, auto-stop/auto-start on).

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/login` | `{code}` → sets a signed, HTTP-only cookie (30 days) |
| POST | `/api/info` | `{url}` → `{id, title, artist, duration, thumbnail, heights[]}` |
| POST | `/api/convert` | `{url, format: "mp3"\|"mp4", quality}` → `{job_id}` |
| GET | `/api/jobs/{id}` | `{status: queued\|working\|done\|error, progress 0–100, error?, filename?}` |
| GET | `/api/jobs/{id}/file` | the finished file, `Content-Disposition: attachment` |
| GET | `/healthz` | health check for Fly |

All `/api/*` except login require the cookie.

## Behaviour

- **Jobs:** in-memory job table, worker pool of **2 concurrent conversions**
  (fits 512MB); extra jobs queue. Progress comes from yt-dlp's progress hook
  (download share) plus a final "processing" step for ffmpeg.
- **MP3:** best audio → ffmpeg MP3 at chosen bitrate; embed title, artist
  (channel or yt-dlp's `artist` field when present) and thumbnail as cover.
- **MP4:** best video ≤ chosen height (prefer H.264/mp4) + best m4a audio,
  merged to MP4; falls back to the nearest available height.
- **Limits:** max video length 2 hours (MP3) / 1 hour (MP4); reject longer with
  a clear message. Only YouTube URLs accepted (youtube.com, youtu.be,
  music.youtube.com, shorts).
- **Cleanup:** finished files deleted after 1 hour; a background task sweeps
  every 10 minutes.
- **Secrets (Fly / ethiodeploy env):** `ACCESS_CODE` (required), `SECRET_KEY`
  (cookie signing), optional `YT_COOKIES` (Netscape cookies.txt contents,
  written to a temp file at startup and passed to yt-dlp).
- **Errors shown to the user:** not a YouTube link; video unavailable/private;
  too long; YouTube blocked the server (with a hint to add cookies);
  conversion failed — try again.
- **Keeping it working:** YouTube changes often; yt-dlp is pinned to a recent
  version and the fix for most breakages is bumping it and redeploying.
  README explains this in plain steps.

## Screens

1. **Access code** — one field + "Enter" button.
2. **Main** — as the theme 3 mockup: header (name + history button), heading,
   link field with Paste, MP3/MP4 toggle, quality chips (change with format),
   Convert, result card (thumbnail, title, artist · length · format,
   progress bar, Download button). Empty, loading and error states included.
3. **History** — slide-up panel listing the last 10 conversions from
   localStorage, each with a re-download link while the file still exists.

## Testing

- pytest for API and job logic with yt-dlp mocked (no network in tests).
- One manual end-to-end check after deploy with a real link (MP3 and MP4).

## Left to the builder

- Exact file/module layout, copy wording, small spacing details.
- App name: placeholder "TuneGrab" until the owner picks one.

## Update 2026-12-05: TakeAudio branding, open access

Owner's request after launch:

- **Name:** TakeAudio, "by Harry Khan". Logo: "TA" monogram on #C2410C with a sound wave.
- **Owner photo:** cropped face from the owner's own cartoon sketch, shown round in the top bar.
- **Welcome:** "Welcome to TakeAudio" chip, then an animated headline that flows in word by word:
  "Take your audio, fast and easy." → "Are you waiting? Why? Let's go, do it!" (9 s loop;
  reduced-motion users see the first line only).
- **Top bar:** dark (#2B1A10) floating, sticky pill with logo, name, history button and avatar.
- **Footer:** "Developed by Hasnain Maqsood · © 2026 TakeAudio · All rights reserved".
- **Access code removed** (overrides the earlier anti-goal "anyone can use it"). Replaced by a
  per-IP limit: 15 conversions and 120 link checks per hour (IP from `Fly-Client-IP`).
