<div align="center">

# Offscript

**Make space for your thoughts.**

Offscript is a personalized speaking and thinking companion that helps people articulate their thoughts, practise speaking, reflect on their communication, and track their progress.

[Live Application](https://offscript-mu.vercel.app) · [GitHub Repository](https://github.com/AkshayaReddyCh/OffScript) · [API Docs](https://offscript-l2hv.onrender.com/docs)

![React](https://img.shields.io/badge/React-19-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-7.x-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-8-646CFF?style=flat-square&logo=vite&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.166-009688?style=flat-square&logo=fastapi&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-PostgreSQL_%2B_Auth-3ECF8E?style=flat-square&logo=supabase&logoColor=white)
![Gemini BYOK](https://img.shields.io/badge/AI-Gemini_BYOK-4285F4?style=flat-square&logo=google&logoColor=white)

</div>

---

## Table of Contents

- [Product Experience](#product-experience)
- [Architecture and Technology Stack](#architecture-and-technology-stack)
- [Database Documentation](#database-documentation)
- [BYOK and AI Architecture](#byok-and-ai-architecture)
- [Privacy and Security](#privacy-and-security)
- [Local Installation and Setup](#local-installation-and-setup)
- [Testing and Quality](#testing-and-quality)
- [Production Deployment](#production-deployment)
- [Repository Structure](#repository-structure)
- [API Documentation](#api-documentation)
- [Roadmap, Contribution, and License](#roadmap-contribution-and-license)

---

## Product Experience

Offscript pairs structured thinking workflows with low-friction speaking practice and objective feedback.

### Off the Cuff
Practice thinking and speaking clearly on demand without over-preparing:
- **Topic Spinner**: 17-step animated spinner across 8 categories (`General`, `Technology`, `Philosophy`, `Society`, `Work`, `Creativity`, `Science`, `Everyday`).
- **Speaking Timer**: Configurable countdown from **1 to 10 minutes** (defaults to **1 minute**) with a wall-clock-anchored ring timer and optional subtle audio cues.
- **Browser Microphone Recording**: Captures audio locally via the browser's `MediaRecorder` API without blocking the session if microphone access is denied or unavailable.
- **Recording Download**: Lets you download your recorded audio directly from the browser (`offscript-recording.<ext>`) immediately after speaking.
- **In-Memory Transcription**: When signed in with a verified Gemini API key, audio is sent over HTTPS for verbatim transcription without permanent server-side audio storage.

### Deep Research
Build depth before speaking on complex topics through a two-stage workflow:
- **Stage 1 — Research Workspace**: Dedicated timer (**1 to 60 minutes**, defaults to **10 minutes**) with a distraction-free notes editor, live word count, and debounced autosave (cloud-synced when signed in, with local recovery drafts).
- **Stage 1 → Stage 2 Transition**: Review or refine notes and choose a follow-up speaking duration (**1 to 10 minutes**, defaults to **1 minute**).
- **Stage 2 — Speaking with Notes**: Speak alongside a read-only reference of your research notes. Supports multiple independent speaking attempts per research session, each with its own transcript, improvements, and speech analysis.

### AI-Powered Feedback
Review what you actually said alongside how it can be expressed more clearly:
- **Simultaneous Comparison**: Displays **Original transcript** (verbatim, preserving filler words, repetitions, and false starts) and **AI-improved transcript** side by side on desktop and stacked on mobile.
- **Tone Variations**: Generate and switch between multiple improved versions (`Concise`, `Structured`, `Conversational`, `Academic`) while keeping `original_text` immutable.
- **Structured Change Explanation**: Beneath the improved transcript, **"What changed in your speech?"** breaks down:
  - **What could be improved**: Specific weaknesses present in the original transcript (unclear construction, filler expressions, grammar, incomplete thoughts, awkward phrasing).
  - **What the improved version does better**: Concrete edits made while preserving the speaker's original meaning and facts.
- **Older Session Compatibility**: Gracefully handles earlier improved versions that predate structured feedback.

### Speech Analytics
Deterministic metrics computed strictly from the immutable `original_text` (no subjective AI scores):
- **Total words** and **Unique words**
- **Filler words** (count of identified fillers such as `um`, `uh`, `like`, `you know`, `i mean`, `actually`, `basically`, `literally`, `sort of`, `kind of`)
- **Filler rate** expressed clearly as **fillers per 100 words** (with percentage equivalence tooltip)
- **Speaking rate (WPM)** and **Average sentence length**
- **Vocabulary diversity** (`unique_words / total_words`) stored in detailed metrics

### Progress Tracking
Track consistency and communication trends over time using persisted database records:
- **Activity Heatmap**: Interactive calendar heatmap across months and years; hover or tap any day to view the exact date and completed speaking session count (research-only sessions are excluded).
- **Speaking Streaks & Totals**: Current streak, longest streak, total completed speaking sessions, total speaking duration, and total words spoken.
- **Performance Graphs**: Three interactive SVG charts with descriptive subtitles, axis labels, latest values, and per-session hover/tap tooltips:
  1. **Non-filler words** per session
  2. **Filler frequency** per 100 words
  3. **Speaking rate (WPM)** per session
- **Session History & Deletion**: Expand past speaking sessions to review transcripts, improvements, feedback, and metrics; expand research sessions to read saved notes; permanently delete speaking or research sessions with confirmation.

---

## Architecture and Technology Stack

| Layer | Technologies | Responsibilities |
| --- | --- | --- |
| **Frontend** | React 19, TypeScript, Vite 8, Tailwind CSS 4, Lucide Icons | UI, wall-clock timers, `MediaRecorder` audio capture, browser audio download, Supabase Auth REST calls, `sessionStorage` BYOK key management |
| **Backend** | Python 3, FastAPI, Pydantic v2, `httpx`, Supabase Python SDK | JWT verification, user-scoped DB reads/writes, `service_role` RPC orchestration, Gemini STT/LLM integration, deterministic speech analysis, progress aggregation |
| **Database & Auth** | Supabase (PostgreSQL, Supabase Auth, Row Level Security) | User accounts, JWT issuance/verification, relational storage across 8 tables, RLS policies, atomic `service_role` RPCs |
| **AI (BYOK)** | Google Gemini API (`gemini-3.5-transcribe`, `gemini-3.5-flash-lite`) | Per-user verbatim audio transcription, transcript improvement, and structured change feedback |
| **Deployment** | Vercel (Frontend), Render (Backend) | Static SPA hosting with rewrites (`frontend/vercel.json`) and Python Web Service hosting (`render.yaml`) |

### System Architecture

```mermaid
flowchart LR
    U["User Browser (React + Vite SPA)"]
    V["Vercel Edge (https://offscript-mu.vercel.app)"]
    SAuth["Supabase Auth"]
    R["Render FastAPI API (https://offscript-l2hv.onrender.com)"]
    SDB["Supabase PostgreSQL (RLS + RPCs)"]
    G["Google Gemini API (v1beta generateContent)"]

    U -->|Loads SPA| V
    U -->|Sign up / Sign in / Refresh| SAuth
    U -->|Bearer JWT + X-Gemini-Api-Key| R
    R -->|Verify JWT| SAuth
    R -->|User-scoped & RPC queries| SDB
    R -->|In-memory audio / text + user key| G
```

### Speaking Session Data Flow

```mermaid
sequenceDiagram
    actor User
    participant Browser as Browser (React + MediaRecorder)
    participant API as FastAPI Backend (Render)
    participant Gemini as Google Gemini API
    participant DB as Supabase PostgreSQL

    User->>Browser: Start speaking session
    Browser->>API: POST /api/v1/speaking-sessions (Bearer JWT)
    API->>DB: Insert speaking_sessions (in_progress)
    Browser->>Browser: Record audio chunks locally in memory
    User->>Browser: Finish speaking
    Browser->>API: PATCH /api/v1/speaking-sessions/{id} (completed)
    Browser->>API: POST /transcribe-audio (audio Blob + X-Gemini-Api-Key)
    API->>Gemini: gemini-3.5-transcribe (inlineData, in-memory)
    Gemini-->>API: Verbatim original_text
    API->>DB: rpc_create/update_session_transcript
    API->>Gemini: gemini-3.5-flash-lite (JSON improvement + feedback)
    Gemini-->>API: improved_text + feedback
    API->>DB: rpc_create_transcript_improvement
    API-->>Browser: Transcript + Improvement + Feedback
    User->>Browser: Click Analyze speech
    Browser->>API: POST /api/v1/speaking-sessions/{id}/analysis
    API->>DB: rpc_upsert_speech_feedback
    API-->>Browser: Deterministic SpeechFeedback
```

---

## Database Documentation

All schema definitions live in `supabase/migrations/`.

### Migrations

| Order | Migration File | Purpose |
| --- | --- | --- |
| 1 | `20261209104931_initial_schema.sql.sql` | Creates 8 tables, composite ownership FKs, indexes, `updated_at` triggers, `handle_new_user()` profile trigger, RLS policies, table grants, and private `offscript-recordings` bucket. |
| 2 | `20261209223000_transcript_write_rpcs.sql` | Adds `service_role`-only RPCs: `rpc_create_session_transcript`, `rpc_update_session_transcript`, `rpc_create_transcript_improvement`, `rpc_select_transcript_improvement`. |
| 3 | `20261209230000_recordings_feedback_rpcs.sql` | Adds `service_role`-only RPCs: `rpc_upsert_recording`, `rpc_delete_recording`, `rpc_upsert_speech_feedback`. |
| 4 | `20261211211500_session_delete_rpcs.sql` | Adds `service_role`-only RPCs: `rpc_delete_speaking_session`, `rpc_delete_research_session`. |

### Entity Relationships

```mermaid
erDiagram
    profiles ||--o{ research_sessions : owns
    profiles ||--o{ speaking_sessions : owns
    research_sessions ||--o| research_notes : has
    research_sessions ||--o{ speaking_sessions : informs
    speaking_sessions ||--o| session_transcripts : produces
    session_transcripts ||--o{ transcript_improvements : has
    speaking_sessions ||--o{ speech_feedback : analyzed_by
    speaking_sessions ||--o| recordings : optional_metadata
```

### Tables & Security Model

| Table | Purpose | Key Columns & Constraints |
| --- | --- | --- |
| `profiles` | User profile linked 1:1 to `auth.users` | `id` (PK/FK `auth.users`), `display_name`, `avatar_url`, auto-created on signup via `handle_new_user()` |
| `research_sessions` | Deep Research Stage 1 sessions | `id`, `user_id`, `topic`, `category_id`, `research_duration_minutes` (`1..60`), `actual_research_duration_seconds`, `status` |
| `research_notes` | Single autosaved note per research session | `id`, `research_session_id` (unique), `user_id`, `content`, composite owner FK |
| `speaking_sessions` | Off-the-cuff & Deep Research speaking attempts | `id`, `user_id`, `research_session_id` (nullable), `mode` (`off_the_cuff` / `deep_research`), `planned_duration_minutes` (`1..10`), `actual_duration_seconds`, `status`, `started_at`, `ended_at` |
| `session_transcripts` | Immutable canonical original transcript (1 per session) | `id`, `speaking_session_id` (unique), `user_id`, `original_text`, `transcription_status`, `transcription_provider`, `attempt_count`, `processed_at` |
| `transcript_improvements` | AI-improved versions & structured feedback | `id`, `transcript_id`, `user_id`, `improved_text`, `improvement_preferences` (JSONB storing `tone` + `feedback`), `status`, `provider`, `model`, `prompt_version`, `is_selected` (partial unique index for at most one selected) |
| `speech_feedback` | Deterministic speech metrics | `id`, `speaking_session_id`, `user_id`, `transcript_hash`, `total_words`, `unique_words`, `filler_word_count`, `filler_frequency`, `speaking_rate_wpm`, `active_speaking_rate_wpm`, `average_sentence_length`, `pause_count`, `total_pause_duration_seconds`, `detailed_metrics`, `analysis_version` |
| `recordings` | Metadata for optional opted-in recordings | `id`, `speaking_session_id` (unique), `user_id`, `storage_path`, `mime_type`, `file_size_bytes`, `duration_seconds`, `consented_at` (unused in default browser-only audio flow) |

**Row Level Security (RLS) & Ownership**:
- RLS is enabled on all 8 tables with `auth.uid()` ownership policies (`user_id = (SELECT auth.uid())`).
- `authenticated` users can read/insert/update their own `research_sessions`, `research_notes`, and `speaking_sessions`.
- Server-owned tables (`session_transcripts`, `transcript_improvements`, `speech_feedback`, `recordings`) and session deletions are written exclusively through `service_role`-restricted PostgreSQL RPCs after backend JWT verification and ownership checks.

---

## BYOK and AI Architecture

Offscript uses a **Bring Your Own Key (BYOK)** model for Google Gemini so public users do not share a single server-side API key:

1. **No shared production Gemini key**: When `STT_PROVIDER=gemini` and `LLM_PROVIDER=gemini`, the backend requires a user-supplied `X-Gemini-Api-Key` header on Gemini-powered requests (`POST /api/v1/gemini/validate`, `POST /api/v1/speaking-sessions/{id}/transcribe-audio`, `POST /api/v1/speaking-sessions/{id}/transcribe`, `POST /api/v1/speaking-sessions/{id}/transcript/improvements/generate`). If missing, the API returns `422` and **never** falls back to server environment keys.
2. **In-browser storage**: The key is held in memory and `sessionStorage` (`frontend/src/lib/geminiKey.ts`) so it survives page refreshes within the same browser tab and clears automatically when the tab closes, on explicit removal, on sign-out, or on session expiration. It is **never** stored in `localStorage`, Supabase, PostgreSQL, URLs, or logs.
3. **Security limitation**: Because `sessionStorage` is readable by same-origin JavaScript, standard XSS defenses (such as strict CSP headers and avoiding untrusted scripts) are important in production.
4. **Celery/Redis isolation**: In `gemini` mode, `transcribe_speaking_session` runs in memory rather than enqueueing jobs to Celery/Redis, ensuring user API keys never enter background task payloads or broker storage.
5. **Signed-out vs. signed-in experience**:
   - **Signed out**: Users can spin topics, run speaking/research timers, capture microphone audio locally, download recordings from the browser, and keep local recovery drafts.
   - **Signed in**: Enables cloud persistence for sessions and research notes, Gemini key verification, transcription, AI improvements, structured feedback, deterministic speech analysis, Progress dashboard, and session deletion.
6. **Usage & billing**: Each user is responsible for their own Gemini API usage, rate limits, quotas, and any applicable Google AI Studio billing.

---

## Privacy and Security

- **Browser-side audio & zero server retention**: During standard practice, `MediaRecorder` captures audio in the browser and sends it to `POST /api/v1/speaking-sessions/{id}/transcribe-audio`, which forwards the bytes in memory (`inlineData`) to Gemini and discards them after transcription. Audio is not persisted to Supabase Storage or the `recordings` table by this flow.
- **Transcript & session persistence**: When signed in, session metadata, research notes, original transcripts, improved versions, structured feedback, and deterministic speech metrics are persisted in Supabase PostgreSQL under your user account.
- **JWT & RLS enforcement**: Every protected backend route validates the `Authorization: Bearer <token>` JWT via `supabase.auth.get_user(jwt=...)` and executes user-scoped queries with that token, backed by PostgreSQL RLS policies and composite `(user_id, id)` foreign keys.
- **Secure deletion**: `DELETE /api/v1/speaking-sessions/{id}` and `DELETE /api/v1/research-sessions/{id}` verify ownership and atomically delete the user's session and dependent transcripts, improvements, feedback, and notes via `service_role` RPCs.
- **Secret protection**: `.env` files are excluded from Git via `.gitignore`, `SUPABASE_SERVICE_ROLE_KEY` is never exposed to the frontend, and provider HTTP errors are mapped to safe messages without logging API keys.

---

## Local Installation and Setup

### Prerequisites
- **Node.js** 20+ and **npm**
- **Python** 3.12+
- A **Supabase** project
- A **Google Gemini API key** from [Google AI Studio](https://aistudio.google.com/apikey) (entered in the app UI)

### 1. Clone the Repository

```bash
git clone https://github.com/AkshayaReddyCh/OffScript.git
cd OffScript
```

### 2. Configure Supabase & Apply Migrations

In your Supabase Dashboard → **SQL Editor**, run the four files in `supabase/migrations/` in exact order:
1. `supabase/migrations/20261209104931_initial_schema.sql.sql`
2. `supabase/migrations/20261209223000_transcript_write_rpcs.sql`
3. `supabase/migrations/20261209230000_recordings_feedback_rpcs.sql`
4. `supabase/migrations/20261211211500_session_delete_rpcs.sql`

In **Authentication → URL Configuration**, add `http://localhost:5173/**` to **Redirect URLs**.

### 3. Backend Setup (`backend/`)

Create a virtual environment and install dependencies:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Copy `backend/.env.example` to `backend/.env` and configure your values:

| Variable | Description | Example / Default |
| --- | --- | --- |
| `ENVIRONMENT` | Runtime environment | `development` |
| `DEBUG` | Boolean debug flag | `false` |
| `LOG_LEVEL` | Logging verbosity | `INFO` |
| `CORS_ORIGINS` | JSON array of allowed frontend origins | `["http://localhost:5173","http://127.0.0.1:5173"]` |
| `SUPABASE_URL` | Supabase project URL | `https://<project-ref>.supabase.co` |
| `SUPABASE_ANON_KEY` | Supabase public anon key | `<your-supabase-anon-key>` |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service-role key (server-only) | `<your-supabase-service-role-key>` |
| `SUPABASE_RECORDINGS_BUCKET` | Private Storage bucket name | `offscript-recordings` |
| `MAX_AUDIO_UPLOAD_BYTES` | Max audio size in bytes | `26214400` |
| `STT_PROVIDER` | Speech-to-text provider | `gemini` |
| `STT_API_BASE_URL` | Gemini or OpenAI-compatible base URL | `https://generativelanguage.googleapis.com/v1beta` |
| `STT_API_KEY` | Leave empty for BYOK `gemini` mode | `""` |
| `STT_MODEL` | STT model ID | `gemini-3.5-transcribe` |
| `LLM_PROVIDER` | Improvement LLM provider | `gemini` |
| `LLM_API_BASE_URL` | Gemini or OpenAI-compatible base URL | `https://generativelanguage.googleapis.com/v1beta` |
| `LLM_API_KEY` | Leave empty for BYOK `gemini` mode | `""` |
| `LLM_MODEL` | LLM model ID | `gemini-3.5-flash-lite` |
| `CELERY_BROKER_URL` | Optional Redis broker (unused in Gemini BYOK) | `""` |
| `CELERY_RESULT_BACKEND` | Optional Redis backend (unused in Gemini BYOK) | `""` |

Start the backend server:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Backend URLs: `http://127.0.0.1:8000` (health: `/health`, Swagger docs: `/docs`).

### 4. Frontend Setup (`frontend/`)

```powershell
cd ../frontend
npm install
```

Copy `frontend/.env.example` to `frontend/.env`:

| Variable | Description | Example |
| --- | --- | --- |
| `VITE_API_BASE_URL` | Backend API base URL | `http://127.0.0.1:8000` |
| `VITE_SUPABASE_URL` | Supabase project URL | `https://<project-ref>.supabase.co` |
| `VITE_SUPABASE_ANON_KEY` | Supabase public anon key | `<your-supabase-anon-key>` |

Start the frontend dev server:

```powershell
npm run dev
```

Frontend URL: `http://localhost:5173`.

### 5. Connect Your Gemini API Key in the App

1. Open `http://localhost:5173` and sign up / sign in.
2. Click **Gemini key** in the top-right header.
3. Visit [Google AI Studio](https://aistudio.google.com/apikey), sign in with Google, create an API key, and copy it.
4. Paste the key into Offscript and click **Verify API key**.

---

## Testing and Quality

Run backend tests (`backend/`):

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests
```

Run frontend lint and production build (`frontend/`):

```powershell
npm run lint
npm run build
```

**Latest verified results**:
- **Backend (`pytest`)**: **45 passed, 0 failed, 0 skipped** (mocked HTTP/Supabase unit & integration tests covering health, auth/JWT, speaking sessions, research sessions & notes, transcripts, improvements, deterministic speech analysis, BYOK isolation, progress aggregation, and session deletion).
- **Frontend lint (`oxlint`)**: **0 warnings, 0 errors** across 24 files.
- **Frontend build (`tsc -b && vite build`)**: **Passed** cleanly.
- **Live production smoke verification**: Verified `GET /health` (`200`), CORS preflight (`200`), Vercel SPA (`200`), Supabase JWT acceptance/rejection, BYOK validation, speaking/research CRUD, Progress summary, cross-user `404` isolation, and session deletion against the deployed services.

---

## Production Deployment

| Service | Platform | URL / Configuration |
| --- | --- | --- |
| **Frontend** | Vercel | https://offscript-mu.vercel.app (Root: `frontend`, Build: `npm run build`, Output: `dist`, SPA rewrite in `frontend/vercel.json`) |
| **Backend** | Render | https://offscript-l2hv.onrender.com (Root: `backend`, Build: `pip install -r requirements.txt`, Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, Health: `/health`, Blueprint: `render.yaml`) |
| **Database & Auth** | Supabase | https://gpwbuiounikcjenehjui.supabase.co |

Required production environment configuration:
- **Vercel**: `VITE_API_BASE_URL=https://offscript-l2hv.onrender.com`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` (never add `SUPABASE_SERVICE_ROLE_KEY` or any Gemini key).
- **Render**: `ENVIRONMENT=production`, `DEBUG=false`, `LOG_LEVEL=INFO`, `CORS_ORIGINS=["https://offscript-mu.vercel.app"]`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `STT_PROVIDER=gemini`, `STT_MODEL=gemini-3.5-transcribe`, `LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-3.5-flash-lite` (leave `STT_API_KEY` and `LLM_API_KEY` unset for BYOK).
- **Supabase Auth**: Set **Site URL** to `https://offscript-mu.vercel.app` and **Redirect URLs** to include `https://offscript-mu.vercel.app/**`.

---

## Repository Structure

```text
OffScript/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── dependencies.py         # Bearer JWT & X-Gemini-Api-Key dependencies
│   │   │   └── routes/                 # health, gemini, speaking_sessions, research_sessions,
│   │   │                               # recordings, transcripts, analysis, progress
│   │   ├── core/                       # config.py, logging.py, supabase.py
│   │   ├── providers/                  # stt.py (Gemini / Whisper), llm.py (Gemini / OpenAI)
│   │   ├── schemas/                    # Pydantic request/response models
│   │   ├── services/                   # Business logic & deterministic speech_analysis.py
│   │   ├── workers/                    # Optional Celery/Redis task scaffolding
│   │   └── main.py                     # FastAPI app factory & CORS middleware
│   ├── tests/                          # Pytest suite (45 tests)
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/                 # AuthModal, GeminiSetupModal, Header, Selectors,
│   │   │                               # TopicArea, SpeakingControls, SpeakingSession,
│   │   │                               # DeepResearchSession, SessionReviewPanel,
│   │   │                               # ProgressView, ProgressCharts
│   │   ├── data/questions.ts           # Practice modes, categories, and topic pools
│   │   ├── hooks/useSpeakingSession.ts # Wall-clock timer & MediaRecorder capture
│   │   ├── lib/                        # api.ts, auth.ts, geminiKey.ts, persistence.ts,
│   │   │                               # sound.ts, theme.ts, time.ts, topics.ts
│   │   └── App.tsx
│   ├── .env.example
│   ├── package.json
│   ├── vercel.json
│   └── vite.config.ts
├── supabase/migrations/                # 4 ordered PostgreSQL + RLS + RPC migrations
├── render.yaml                         # Render Web Service blueprint
├── .gitignore
└── README.md
```

---

## API Documentation

Interactive Swagger documentation is available at [https://offscript-l2hv.onrender.com/docs](https://offscript-l2hv.onrender.com/docs) (and ReDoc at `/redoc`).

All `/api/v1/*` endpoints require `Authorization: Bearer <supabase_access_token>`. Routes marked **BYOK** also require `X-Gemini-Api-Key: <user_key>` when Gemini is configured.

| Group | Method & Path | Auth / Headers | Description |
| --- | --- | --- | --- |
| **System** | `GET /`, `GET /health` | Public | Service metadata and health check |
| **Gemini BYOK** | `POST /api/v1/gemini/validate` | JWT + `X-Gemini-Api-Key` | Validates user Gemini API key with a minimal request |
| **Speaking Sessions** | `POST /api/v1/speaking-sessions` | JWT | Create a speaking session (`off_the_cuff` or `deep_research`) |
| | `GET /api/v1/speaking-sessions` | JWT | List user's speaking sessions (paginated) |
| | `GET /api/v1/speaking-sessions/{session_id}` | JWT | Get a speaking session by ID |
| | `PATCH /api/v1/speaking-sessions/{session_id}` | JWT | Update status, duration, and `ended_at` |
| | `DELETE /api/v1/speaking-sessions/{session_id}` | JWT | Delete speaking session & cascaded records via RPC |
| **Research Sessions** | `POST /api/v1/research-sessions` | JWT | Create a Deep Research session |
| | `GET /api/v1/research-sessions` | JWT | List user's research sessions (paginated) |
| | `GET /api/v1/research-sessions/{session_id}` | JWT | Get a research session by ID |
| | `PATCH /api/v1/research-sessions/{session_id}` | JWT | Update research status and duration |
| | `DELETE /api/v1/research-sessions/{session_id}` | JWT | Delete research session, notes, and linked speaking attempts |
| | `GET /api/v1/research-sessions/{session_id}/notes` | JWT | Retrieve saved research notes |
| | `PUT /api/v1/research-sessions/{session_id}/notes` | JWT | Upsert research notes |
| **Transcription & AI** | `POST /api/v1/speaking-sessions/{session_id}/transcribe-audio` | JWT + BYOK | Transcribe uploaded audio in memory and auto-generate improved transcript + feedback |
| | `POST /api/v1/speaking-sessions/{session_id}/transcribe` | JWT + BYOK | Transcribe audio from Storage path |
| | `POST /api/v1/speaking-sessions/{session_id}/transcript` | JWT | Create canonical original transcript |
| | `GET /api/v1/speaking-sessions/{session_id}/transcript` | JWT | Get original transcript |
| | `PATCH /api/v1/speaking-sessions/{session_id}/transcript` | JWT | Update transcription metadata/status |
| | `GET /api/v1/speaking-sessions/{session_id}/transcript/improvements` | JWT | List improved transcript versions |
| | `POST /api/v1/speaking-sessions/{session_id}/transcript/improvements` | JWT | Create an improved transcript record |
| | `POST /api/v1/speaking-sessions/{session_id}/transcript/improvements/generate` | JWT + BYOK | Generate & save an improved transcript + structured feedback |
| | `PATCH /api/v1/transcript-improvements/{improvement_id}/select` | JWT | Atomically mark an improved version as selected |
| **Speech Analysis** | `POST /api/v1/speaking-sessions/{session_id}/analysis` | JWT | Compute and save deterministic speech feedback from `original_text` |
| | `GET /api/v1/speaking-sessions/{session_id}/analysis` | JWT | Get saved deterministic speech feedback |
| **Progress** | `GET /api/v1/progress/summary` | JWT | Aggregated streaks, totals, daily heatmap, and per-session metrics |
| **Recordings** | `POST /api/v1/speaking-sessions/{session_id}/recording` | JWT | Upload audio (consent-gated; unused in browser-only flow) |
| | `GET /api/v1/speaking-sessions/{session_id}/recording` | JWT | Get retained recording metadata |
| | `GET /api/v1/speaking-sessions/{session_id}/recording/url` | JWT | Get short-lived signed playback URL |
| | `DELETE /api/v1/speaking-sessions/{session_id}/recording` | JWT | Delete retained recording from Storage and DB |

---

## Roadmap, Contribution, and License

### Roadmap
- **Implemented**: Off the Cuff & Deep Research workflows, browser `MediaRecorder` capture & audio download, BYOK Gemini transcription + side-by-side improvement + structured change feedback, deterministic speech metrics, interactive Progress heatmap & 3 performance graphs, session deletion, Supabase Auth & RLS.
- **Potential Future Improvements**: Custom user topic lists, frontend unit/E2E test suite (Vitest/Playwright), optional audio playback in session history, and exportable session summaries.

### Contributing
1. Fork the repository and create a feature branch from `master`.
2. Keep changes scoped and ensure `pytest -v tests` (in `backend/`) and `npm run lint && npm run build` (in `frontend/`) pass.
3. Never commit `.env` files, API keys, or service-role credentials.

### License
No `LICENSE` file has been specified in this repository. All rights remain with the repository owner unless a license is added.
