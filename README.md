# Offscript

> *Make space for your thoughts.*

Offscript is a minimal, editorial speaking and thinking companion built with React, TypeScript, Vite, Tailwind CSS, FastAPI, Supabase, and Google Gemini.

## Features

- **Off the Cuff**: 17-step topic spinner across 8 categories, configurable speaking timer (default 1 min, 1–10 min), live microphone capture, and post-session review.
- **Deep Research**: Two-stage workflow — Stage 1 distraction-free research workspace (default 10 min, 1–60 min) with cloud-synced notes and local recovery drafts, followed by Stage 2 speaking with notes reference (default 1 min, 1–10 min) and independent multi-attempt tracking.
- **Browser-Only Audio Privacy**: Audio is captured in the browser via `MediaRecorder`, transcribed in memory via `POST /api/v1/speaking-sessions/{id}/transcribe-audio` (zero server/Storage retention), and downloadable directly from the browser.
- **Simultaneous Transcript Comparison & AI Feedback (BYOK Gemini)**: Side-by-side **Original transcript** (verbatim, immutable) and **AI-improved transcript** with **"What changed in your speech?"** (*What could be improved* and *What the improved version does better*). Each user connects their own Google Gemini API key via the in-app **Gemini key** setup (`gemini-3.5-transcribe` and `gemini-3.5-flash-lite`).
- **Deterministic Speech Metrics**: Repeatable word counts, unique words, filler word count, filler rate per 100 words, speaking rate (WPM), and average sentence length computed strictly from `original_text`.
- **Progress Dashboard**: Interactive calendar activity heatmap across months and years, current and longest speaking streaks (research-only time excluded), 3 real-data performance graphs (non-filler words, filler frequency, speaking rate), session history with notes review, and confirmed session deletion.

## Technology Stack

- **Frontend**: React 19, TypeScript, Vite 8, Tailwind CSS 4, Lucide Icons, `oxlint`
- **Backend**: Python 3, FastAPI, Pydantic v2, `httpx`, Supabase Python SDK, Celery/Redis (optional)
- **Database & Auth**: Supabase PostgreSQL (RLS + ownership-verified RPCs) & Supabase Auth
- **AI Providers**: Google Gemini (`gemini-3.5-transcribe` / `gemini-3.5-flash-lite`) or OpenAI/Whisper-compatible APIs

## Project Structure

```text
Offscript/
├── frontend/               # React + TypeScript + Vite + Tailwind CSS
├── backend/                # FastAPI + Providers (Gemini / OpenAI) + Supabase SDK
├── supabase/migrations/    # PostgreSQL schema, RLS policies, and RPC migrations
└── render.yaml             # Render Blueprint (API + optional Celery worker + Redis)
```

## Local Development

### 1. Database Setup (Supabase)

Review and apply the SQL migrations in `supabase/migrations/` in order via the Supabase SQL Editor or Supabase CLI:

1. `20261209104931_initial_schema.sql.sql`
2. `20261209223000_transcript_write_rpcs.sql`
3. `20261209230000_recordings_feedback_rpcs.sql`
4. `20261211211500_session_delete_rpcs.sql`

### 2. Backend (`backend/`)

Copy `backend/.env.example` to `backend/.env` and fill in your credentials (never commit `.env`):

```env
ENVIRONMENT=development
DEBUG=false
CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]

SUPABASE_URL=https://<your-project-ref>.supabase.co
SUPABASE_ANON_KEY=<your-supabase-anon-key>
SUPABASE_SERVICE_ROLE_KEY=<your-supabase-service-role-key>

STT_PROVIDER=gemini
STT_MODEL=gemini-3.5-transcribe
# Leave STT_API_KEY unset for public BYOK deployments

LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.5-flash-lite
# Leave LLM_API_KEY unset for public BYOK deployments
```

### Bring Your Own Key (BYOK) Model

- **Per-user Gemini keys**: In `gemini` mode, Offscript does not use a shared server-side Gemini API key. Each user enters and verifies their own key from Google AI Studio (`https://aistudio.google.com/apikey`).
- **Browser-session storage**: Keys are stored only in browser memory and `sessionStorage` (cleared automatically on sign-out or tab close—never in `localStorage`, URLs, Supabase, PostgreSQL, Celery/Redis, or logs). Because `sessionStorage` is accessible to same-origin JavaScript, standard XSS protections (CSP, no untrusted scripts) apply.
- **Usage & billing**: Each user is responsible for their own Gemini API usage, rate limits, quotas, and any applicable Google AI Studio billing.

Start the API server:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Run backend tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests
```

### 3. Frontend (`frontend/`)

Copy `frontend/.env.example` to `frontend/.env` and fill in your public Supabase & API URLs:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_SUPABASE_URL=https://<your-project-ref>.supabase.co
VITE_SUPABASE_ANON_KEY=<your-supabase-anon-key>
```

Install dependencies and start the dev server:

```powershell
cd frontend
npm install
npm run dev
```

Lint and build:

```powershell
npm run lint
npm run build
```

## Deployment

- **Frontend (Vercel)**: Import `frontend/` using [frontend/vercel.json](frontend/vercel.json) and configure `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, and `VITE_SUPABASE_ANON_KEY`.
- **Backend (Render)**: Deploy using [render.yaml](render.yaml), setting `CORS_ORIGINS` to your Vercel origin and supplying your Supabase and AI provider secrets in the Render dashboard.
