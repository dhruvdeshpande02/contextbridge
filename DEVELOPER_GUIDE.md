# ContextBridge — Developer Guide

Welcome. This doc is written for someone who has repo access and needs to get from "I can clone this" to "I can confidently ship a change" without having to reverse-engineer the codebase from scratch. It goes deeper than the [README](./README.md) — read that first for the elevator pitch, then use this for the actual mechanics.

**Repo:** https://github.com/dhruvdeshpande02/contextbridge

---

## Table of contents

1. [What this thing does](#1-what-this-thing-does)
2. [High-level architecture](#2-high-level-architecture)
3. [Repository layout](#3-repository-layout)
4. [Database schema](#4-database-schema)
5. [Backend code tour](#5-backend-code-tour)
6. [API reference](#6-api-reference)
7. [Frontend code tour](#7-frontend-code-tour)
8. [The processing pipeline, end to end](#8-the-processing-pipeline-end-to-end)
9. [Local development setup](#9-local-development-setup)
10. [Testing](#10-testing)
11. [Infrastructure & deployment](#11-infrastructure--deployment)
12. [CI/CD](#12-cicd)
13. [Key design decisions (the "why")](#13-key-design-decisions-the-why)
14. [Known quirks / things that will trip you up](#14-known-quirks--things-that-will-trip-you-up)
15. [Common tasks — where to start](#15-common-tasks--where-to-start)

---

## 1. What this thing does

ContextBridge is a **meeting intelligence platform**. A user pastes or uploads a meeting transcript; an AI pipeline extracts three things from it:

- **Decisions** — explicit choices made, with an owner (if named) and a confidence score
- **Action items** — concrete tasks assigned, with an assignee, a blocking dependency (if any), and a due date
- **Gaps** — risks or unresolved issues that were *never explicitly flagged by speakers* but are implied (an unowned deadline, a disagreement nobody circled back on, a dependency nobody acknowledged)

On top of that, the user can ask natural-language questions — either scoped to one meeting, or across every meeting they've uploaded (an agent that looks things up with six read-only tools). Single-meeting answers stream token by token; the agent streams the name of each lookup, then the whole answer.

There's also a calendar view (meetings/decisions/gaps/actions plotted by date) and a first-run guided product tour.

---

## 2. High-level architecture

```
Browser (Next.js 14, App Router)
        │  REST/JSON + SSE (Server-Sent Events)
        ▼
FastAPI (Uvicorn)
        │
        ├── PostgreSQL 16 + pgvector extension
        │     ├─ users, meetings, decisions, action_items, gaps
        │     └─ meeting_chunks  (1536-dim vectors, for RAG)
        │
        ├── Redis
        │     ├─ Celery broker + result backend
        │     └─ slowapi rate-limit counters
        │
        └── Celery Worker (separate process, same codebase/image)
                 │
                 └── OpenAI API
                       ├─ gpt-4o-mini            (extraction + Q&A)
                       └─ text-embedding-3-small (vectors, 1536 dims)
```

Five services run locally via Docker Compose: `api`, `worker`, `db`, `redis`, `frontend`. In production, nginx on the host sits in front of them — see [§11](#11-infrastructure--deployment).

**Why a separate worker instead of `BackgroundTasks`?** FastAPI's built-in `BackgroundTasks` runs in-process and dies if the process restarts mid-job. With Celery the work waits in Redis and runs in its own process, so the API can restart without losing it, and more workers can be added. The cost is running one more service (Redis), which the app already needs for rate limiting anyway. One gap remains: a worker killed partway through leaves its meeting on `processing`, and nothing re-queues it.

---

## 3. Repository layout

```
contextbridge/
├── app/                          # FastAPI backend
│   ├── api/
│   │   ├── auth.py               # /auth routes (register, login)
│   │   └── meetings.py           # /meetings routes — the bulk of the API
│   ├── core/
│   │   ├── config.py             # Settings (env vars), pydantic-settings
│   │   ├── database.py           # SQLAlchemy engine + session factory
│   │   ├── security.py           # JWT create/verify, bcrypt hashing
│   │   ├── deps.py               # get_current_user FastAPI dependency
│   │   ├── celery_app.py         # Celery app instance
│   │   └── rate_limit.py         # slowapi Limiter (Redis-backed)
│   ├── models/                   # SQLAlchemy ORM models (one file per table)
│   ├── schemas/                  # Pydantic request/response shapes
│   ├── services/
│   │   ├── llm.py                # Extraction, embeddings, single-meeting answers, retry logic
│   │   ├── agent.py              # The agent loop for questions across meetings
│   │   ├── agent_tools.py        # Its six read-only lookups
│   │   ├── retrieval.py          # Vector search over meeting_chunks
│   │   ├── rag_context.py        # Labels and summaries given to the answer model
│   │   ├── dates.py              # Deadline phrases ("by next Wednesday") to dates
│   │   ├── chunking.py           # Chunks for embeddings, parts for long meetings
│   │   └── transcript_parser.py  # .vtt / .txt / .docx → plain text
│   └── tasks/
│       └── process_meeting.py    # The Celery task: extract → chunk → embed → save
├── alembic/                      # DB migrations (4 so far — see §4)
├── tests/                        # pytest suite (see §10)
├── evals/                        # Quality measurements (see evals/README.md)
├── frontend/                     # Next.js 14 app (see §7)
├── nginx/
│   └── contextbridge.conf        # HOST nginx config (TLS + routing) — copied to /etc/nginx on the server
├── infra/
│   ├── deploy.sh                 # Manual deploy script (sync, build, migrate)
│   ├── setup_ec2.sh              # One-time server setup (installs Docker); named from before the move to Oracle
│   └── backup.sh                 # DB backup, run before every deploy
├── .github/workflows/
│   ├── ci.yml                    # Lightweight: builds the api image, smoke-tests import
│   └── deploy.yml                # Full test suite → SSH deploy to Oracle Cloud on push to main
├── docker-compose.yml            # The stack (5 services) — ports bound to 127.0.0.1; host nginx fronts it
├── Dockerfile                    # API + worker image (same image, different command)
├── requirements.txt
└── README.md
```

---

## 4. Database schema

Four migrations so far, applied in order:

| Revision | File | What it does |
|---|---|---|
| `ef701521675a` | `initial_schema.py` | Creates `users`, `meetings`, `action_items`, `decisions`, `gaps` |
| `adb157b2c243` | `add_meeting_chunks_for_rag.py` | Adds `meeting_chunks` (with a `pgvector` `VECTOR(1536)` column) |
| `c3f892a1d047` | `add_calendar_dates.py` | Adds `meetings.meeting_date` and `action_items.due_date` |
| `d71e5a9c4b20` | `index_foreign_keys.py` | Indexes `meetings.user_id`, and `meeting_id` on the four tables below it |

### Tables (as currently defined in `app/models/`)

**`users`**
| Column | Type | Notes |
|---|---|---|
| `id` | UUID (PK) | |
| `email` | String | unique, indexed |
| `hashed_password` | String | bcrypt |

**`meetings`**
| Column | Type | Notes |
|---|---|---|
| `id` | UUID (PK) | |
| `user_id` | UUID (FK → users.id) | indexed |
| `title` | String | |
| `raw_transcript` | Text | the full pasted/uploaded text |
| `status` | Enum: `pending`/`processing`/`completed`/`failed` | |
| `created_at` | DateTime (tz-aware) | defaults to `now(UTC)` |
| `meeting_date` | Date, nullable | explicit or AI-inferred; falls back to `created_at.date()` when null |

Relationships: `decisions`, `action_items`, `gaps`, `chunks` — all `cascade="all, delete-orphan"`, so deleting a meeting cleans up everything under it.

**`decisions`** — `id`, `meeting_id` (FK, indexed), `text`, `owner` (nullable), `confidence` (float, app-level default `0.0`)

**`action_items`** — `id`, `meeting_id` (FK, indexed), `text`, `assignee` (nullable), `depends_on` (nullable string describing a blocker), `due_date` (nullable)

**`gaps`** — `id`, `meeting_id` (FK, indexed), `description`, `risk_level` (string: `"low"`/`"medium"`/`"high"`, app-level default `"medium"`)

**`meeting_chunks`** — `id`, `meeting_id` (FK, indexed), `chunk_index` (int, order within the transcript), `text`, `embedding` (`pgvector` `Vector(1536)`)

`status` is the only database enum, so a new status needs a migration. `risk_level` is a plain string in the database; the extraction schema limits it to low, medium or high, so a new level means changing that schema and the page that shows it.

---

## 5. Backend code tour

### `app/core/` — the plumbing

- **`config.py`** — one `Settings` class (pydantic-settings), reads from `.env`. Fields: `database_url`, `redis_url`, `secret_key`, `algorithm`, `access_token_expire_minutes`, `openai_api_key`, `openai_extraction_model`, `openai_embedding_model`, `openai_temperature`, the chunking, retrieval and transcript-size settings, `rate_limit_enabled`, `cors_origins` (comma-separated string, with a `.cors_origins_list` property that splits it). `settings = Settings()` is instantiated once at import time and imported everywhere else — there's no dependency injection for config, it's a plain module-level singleton.
- **`database.py`** — `engine`, `SessionLocal`, `Base`, and the `get_db()` FastAPI dependency (yields a session, closes it in `finally`).
- **`security.py`** — `hash_password` / `verify_password` (bcrypt via passlib), `create_access_token` / `decode_access_token` (JWT via python-jose).
- **`deps.py`** — `get_current_user`: decodes the bearer token, loads the `User` row, raises 401 if anything's wrong. Used as `Depends(get_current_user)` on every protected route.
- **`celery_app.py`** — the `Celery` instance, pointed at Redis for both broker and result backend.
- **`rate_limit.py`** — the `slowapi` `Limiter`, backed by the same Redis instance, `default_limits=["100/minute"]`, `swallow_errors=True` (so a Redis outage degrades to "unlimited" instead of a 500 on every request), counted per visitor address (`visitor_address`: nginx's `X-Real-IP`, else the connection's own address), `enabled=settings.rate_limit_enabled` (forced `false` in tests via `conftest.py`).

### `app/models/` — one file per table, described in [§4](#4-database-schema).

### `app/schemas/` — Pydantic I/O shapes

- **`auth.py`**: `UserCreate` (email, password), `UserOut` (id, email), `Token` (access_token, token_type).
- **`meeting.py`**: `MeetingUpload`, `MeetingOut`, `DecisionOut`, `ActionItemOut`, `GapOut`, `MeetingQuery` (`question`, and the optional `history` of earlier turns; shared by both ask and query endpoints), `MeetingQueryOut` (answer + source meeting IDs), `MeetingAskOut` (answer, and `partial` when a long meeting was answered from excerpts), `CalendarEvent` / `CalendarOut` (the unified calendar feed — `type` is a `Literal["meeting","action","decision","gap"]`, with a free-form `meta` dict for type-specific extras like `risk_level` or `assignee`).

### `app/services/llm.py` — extraction, embeddings and single-meeting answers

- `extract_meeting_intelligence(transcript, reference_date=None)` — reads the transcript in parts of up to 12,000 characters, and reads a part again in halves if its list comes back full. Similar items from different parts are paired up by embedding and the model says which are repeats or out of date. Each call uses structured outputs (`strict: true` inside `EXTRACTION_SCHEMA`), so the reply follows the schema and needs no clean-up code. Gaps come from `_find_risks`, a separate read of the whole transcript at the same time; if it fails, those from the parts are kept. Deadline phrases are then turned into dates by `dates.py`.
- `embed_texts(texts)` — batched embedding calls.
- `condense_question(question, history)` — rewrites a follow-up as a standalone question; with no history it makes no call.
- `answer_with_context(...)` / `stream_answer_with_context(...)` — the single-meeting Q&A call, non-streaming and streaming variants, sharing `_answer_messages()` so the prompt can't drift between the two.
- `_call_with_retry(fn, retries=3, backoff=2.0)` — wraps the OpenAI calls. Retries `APITimeoutError`, `APIConnectionError`, `RateLimitError` (honoring the `Retry-After` header when present), and 5xx `APIStatusError`s with exponential backoff. Other 4xx errors are **not** retried — they raise immediately. For the streaming path, only the *opening* of the stream is retried; once tokens have started reaching the client, a retry would duplicate output, so the route turns a mid-stream failure into an `{"type": "error"}` SSE frame.

### `app/services/agent.py` and `agent_tools.py` — questions across meetings

`agent_events(...)` sends the question and the tool list to the model, runs the lookups it asks for, adds the results and asks again, until it answers with text. The first round must look something up. It stops at 6 rounds and 12 lookups. `run_agent(...)` is the same without the progress events.

The tools only read, and `user_id` comes from the login, never from the model. They are `search_transcripts`, `list_action_items`, `list_decisions`, `list_risks`, `list_meetings` and `get_meeting`.

### `app/services/chunking.py`

- `chunk_text` — splits by tokens (`tiktoken`, `cl100k_base`) for embeddings: 300 per chunk, 50 of them shared with the next, so a fact that falls across a boundary is less likely to be missed.
- `split_into_parts` — splits a long transcript between lines for extraction, with nothing repeated or lost.

### `app/services/transcript_parser.py`

Turns an uploaded file into plain text based on its extension:
- `.txt` — decoded as-is
- `.vtt` — strips the `WEBVTT` header, cue-identifier numbers, and timestamp lines, keeping only speaker-attributed content lines
- `.docx` — reads paragraph text via `python-docx`

### `app/tasks/process_meeting.py` — the Celery task

`process_meeting_task(meeting_id)`:
1. Loads the `Meeting`, flips status to `processing`, commits (so the frontend's polling sees the state change).
2. Calls `extract_meeting_intelligence`, then chunks the transcript and embeds the chunks. Nothing is written yet.
3. Locks the meeting row and deletes any rows from an earlier run, so processing twice replaces instead of duplicating.
4. Writes the `Decision` / `ActionItem` / `Gap` / `MeetingChunk` rows, fills in `meeting_date` if the user gave none, sets status to `completed`, and commits it all together.

If anything fails, everything from that run is rolled back, the status becomes `failed`, and the error is raised again so it shows in the worker log.

### `app/api/auth.py`

Two routes: `POST /auth/register`, `POST /auth/login` — both rate-limited at `10/minute`.

### `app/api/meetings.py` — the bulk of the routes

Everything meeting-related lives here. See [§6](#6-api-reference) for the full route list. Worth knowing going in:

- `_get_owned_meeting(meeting_id, db, user)` — the shared "load this meeting, 404 if it doesn't exist or belongs to someone else" helper, used by nearly every meeting-scoped route. This is the authorization boundary — there's no row-level security at the DB layer, it's enforced in Python: here for one meeting, and by a `user_id` filter in the queries that span meetings.
- `_sse(payload: dict)` — formats one Server-Sent-Events frame (`f"data: {json.dumps(payload)}\n\n"`), used by both streaming endpoints.
- The calendar endpoint (`get_calendar`) filters by date **in SQL** (`func.coalesce(meeting_date, func.date(created_at))` compared against the query range), not by loading everything and filtering in Python — see [§13](#13-key-design-decisions-the-why) for why that distinction mattered enough to be a dedicated fix.

---

## 6. API reference

Auth routes have no `/meetings` prefix; everything else is under `/meetings`. "Auth" column: whether a bearer token is required.

| Method | Path | Auth | Rate limit | Purpose |
|---|---|---|---|---|
| POST | `/auth/register` | — | 10/min | Create account |
| POST | `/auth/login` | — | 10/min | OAuth2 password flow → JWT |
| POST | `/meetings/upload` | yes | 30/hour | Upload via pasted text, enqueue processing |
| POST | `/meetings/upload-file` | yes | 30/hour | Upload via `.vtt`/`.txt`/`.docx` file |
| GET | `/meetings` | yes | 100/min (default) | List the caller's meetings |
| GET | `/meetings/{id}` | yes | 100/min | Single meeting + status |
| GET | `/meetings/{id}/decisions` | yes | 100/min | Extracted decisions |
| GET | `/meetings/{id}/actions` | yes | 100/min | Extracted action items |
| GET | `/meetings/{id}/gaps` | yes | 100/min | Detected gaps |
| GET | `/meetings/undated-actions` | yes | 100/min | Action items with no `due_date`, across all completed meetings |
| GET | `/meetings/calendar` | yes | 100/min | Unified feed of meetings/decisions/gaps/actions in a `start`–`end` date range |
| POST | `/meetings/reprocess-dates` | yes | 100/min | Re-queue all completed meetings missing a `meeting_date` |
| POST | `/meetings/{id}/reprocess` | yes | 100/min | Reset a `failed` meeting to `pending` and re-queue it (deletes stale child rows first) |
| POST | `/meetings/{id}/ask` | yes | 20/min | Meeting-scoped Q&A, full answer in one response |
| POST | `/meetings/{id}/ask/stream` | yes | 20/min | Same, streamed as SSE (`partial`/`token`/`done`/`error` frames) |
| POST | `/meetings/query` | yes | 20/min | Q&A across meetings, answered by the agent, in one response |
| POST | `/meetings/query/stream` | yes | 20/min | Same over SSE (`step`/`sources`/`token`/`done`/`error` frames) |

Interactive Swagger docs are auto-generated at `/docs` whenever the API is running.

**SSE frame shapes:**
```
data: {"type": "partial"}                                       ← ask/stream only, first: a long meeting answered from excerpts
data: {"type": "step", "tool": "list_action_items"}             ← query/stream only, before each lookup
data: {"type": "sources", "sources": ["<meeting-uuid>", ...]}   ← query/stream only, just before the answer
data: {"type": "token", "text": "..."}                          ← ask/stream: one per token; query/stream: the whole answer at once
data: {"type": "error", "message": "..."}                       ← only on failure
data: {"type": "done"}                                          ← always sent last
```

Exceeding a rate limit returns `429` with body `{"error": "Rate limit exceeded: <limit>"}`.

---

## 7. Frontend code tour

Next.js 14, App Router, Tailwind, TanStack Query for data fetching. No global state library — auth token lives in `localStorage` via `lib/auth.ts`, server data is fetched per-page via TanStack Query.

```
frontend/
├── app/
│   ├── page.tsx                  # "/" — just redirects to /dashboard or /login based on auth.isLoggedIn()
│   ├── layout.tsx                # Root layout: QueryClientProvider + WalkthroughProvider/Overlay/WelcomeGate
│   ├── (auth)/
│   │   ├── login/page.tsx        # Form beside the green brand panel, which sits on top on phones
│   │   └── register/page.tsx     # Same pattern
│   ├── dashboard/page.tsx        # Meeting list, refreshes every 5s while the page is open
│   ├── meetings/
│   │   ├── upload/page.tsx       # Paste-text or drag-drop-file upload form
│   │   └── [id]/page.tsx         # Meeting detail: minutes beside Ask, or a switch between them on smaller screens
│   ├── calendar/page.tsx         # Month grid, day detail and the list of undated actions
│   └── query/page.tsx            # Cross-meeting Ask AI page
├── components/
│   ├── site-nav.tsx               # THE nav component — top bar, plus a bottom tab bar on phones
│   ├── page-shell.tsx             # Page header and layout shared by the signed-in pages
│   ├── auth-shell.tsx             # Layout shared by login and register
│   ├── conversation.tsx           # Questions and streamed answers, used by both Ask pages
│   ├── arches.tsx                 # The arch artwork in the headers
│   ├── bridge-logo.tsx            # The logo
│   ├── date-block.tsx             # A date in a list
│   ├── reading-progress.tsx       # Shown while a meeting is being processed
│   ├── status-badge.tsx           # A meeting's status
│   ├── walkthrough/
│   │   ├── walkthrough-context.tsx   # State machine: active/stepIndex, start/next/prev/skip
│   │   ├── walkthrough-overlay.tsx   # The actual spotlight + tooltip UI
│   │   └── welcome-gate.tsx          # First-visit "take the tour?" modal
│   └── ui/
│       ├── button.tsx             # Used everywhere
│       ├── input.tsx              # Input + Textarea
│       ├── segmented.tsx          # Two-way switch
│       └── error-note.tsx         # Error message
└── lib/
    ├── api.ts                     # Every backend call lives here — the only file that knows about fetch()
    ├── auth.ts                    # localStorage token get/set/clear/isLoggedIn
    ├── dates.ts                   # Date formatting
    ├── utils.ts                   # `cn()` — clsx + tailwind-merge, standard shadcn-style helper
    └── walkthrough-steps.ts       # The tour's step definitions (target selector, copy, placement)
```

### `lib/api.ts` — the API client

Every backend call goes through here — pages never call `fetch()` directly. Two shapes:

- **Plain JSON calls** (`request<T>()`) — attaches the bearer token, throws on non-2xx with the backend's `detail` message.
- **Streaming calls** (`streamSSE()`) — used by `streamAskMeeting()` and `streamQueryMeetings()`. Deliberately **not** `EventSource`, because `EventSource` can't send a POST body or an `Authorization` header. Instead it's `fetch()` + manually reading `response.body.getReader()`, buffering partial chunks across reads and splitting on `\n\n` to find complete SSE frames.

The non-streaming `askMeeting`/`queryMeetings` client functions were removed once the UI switched to streaming — the backend routes still exist and are still tested, just nothing in the frontend calls them anymore.

### The walkthrough system

Three pieces working together:
- `WalkthroughProvider` (context) holds `{active, stepIndex}` and exposes `start/next/prev/skip`. Navigation between pages is a **side effect** of `stepIndex` changing (a `useEffect` watching `[active, stepIndex]`), not something the click handlers do directly — this was a deliberate fix after an earlier version called `router.push` from inside a state updater, which React can invoke during render and which triggered a "cannot update a component while rendering" warning.
- `WalkthroughOverlay` finds the current step's target element via `data-tour="..."` attributes, draws a spotlight cutout (a box-shadow trick: a transparent box with `box-shadow: 0 0 0 9999px rgba(...)` darkens everything except the cutout), and positions a tooltip near it — falling back to centered if there's no target, and adaptively flipping left/right placement to top/bottom if there isn't room (relevant on mobile).
- Since the phone tab bar and the desktop top bar both have `data-tour="nav-meetings"` etc. (one is always `display: none` depending on viewport), the overlay's target-finding logic uses `querySelectorAll` + picks whichever match has a non-zero bounding box, rather than blindly grabbing the first DOM match.

### Mobile responsiveness

Below the `md` Tailwind breakpoint, `SiteNav` moves Meetings/Calendar/Ask AI from the top bar to a fixed bottom tab bar, and Help and Log out into a menu. Two-column layouts stack vertically on small screens.

---

## 8. The processing pipeline, end to end

**Upload:**
```
POST /meetings/upload (or /upload-file)
  → create Meeting row, status="pending"
  → process_meeting_task.delay(meeting_id)   [Celery, async]
  → return 201 immediately — the frontend redirects to the meeting detail page
```

**In the worker:**
```
status → "processing" (committed immediately, so polling clients see it)
extract_meeting_intelligence(transcript)     — GPT, strict JSON schema; long or busy meetings in parts
chunk_text(transcript)                        — tiktoken, 300 tok / 50 tok overlap
embed_texts(chunks)                           — OpenAI embeddings, batched
  → in one transaction: delete rows from an earlier run, write
    Decision / ActionItem / Gap / MeetingChunk rows
status → "completed"  (or "failed" if any step above raised)
```

The frontend's meeting detail page polls `GET /meetings/{id}` every 3 seconds while status is `pending`/`processing` (via TanStack Query's `refetchInterval`), and stops polling once it hits a terminal state.

**Asking about one meeting (streaming):**
```
POST /meetings/{id}/ask/stream
  → rewrite a follow-up as a standalone question
  → transcript up to 90,000 characters: use all of it
    longer: embed the question, take the 15 closest chunks, send a `partial` frame
  → open the OpenAI chat completion with stream=True
  → forward each token as a `token` frame, then `done` (or `error` first if it broke)
```

**Asking across meetings (streaming):**
```
POST /meetings/query/stream
  → send the question and the tool list to the model
  → for each lookup it asks for: send a `step` frame, run it for this user, add the result
  → repeat until it answers (at most 6 rounds and 12 lookups)
  → send `sources`, the answer as one `token` frame, then `done`
```

---

## 9. Local development setup

**Prerequisites:** Docker Desktop, an OpenAI API key.

```bash
git clone https://github.com/dhruvdeshpande02/contextbridge.git
cd contextbridge
cp .env.example .env
# edit .env — at minimum set OPENAI_API_KEY

docker compose up --build
docker compose exec api alembic upgrade head
```

- Frontend: http://localhost:3000
- API + interactive docs: http://localhost:8000/docs

Five containers: `api` (port 8000), `worker` (no exposed port), `db` (port 5433 → container's 5432), `redis` (6379), `frontend` (3000). `api` bind-mounts `./app` and `./alembic`, and `worker` bind-mounts `./app`, so no rebuild is needed after editing backend code. The api reloads by itself (uvicorn's `--reload` flag); **the worker does not**, so run `docker compose restart worker` after changing code it uses. **`tests/` and `requirements.txt` are NOT bind-mounted** — changes there require `docker compose build api` before they'll show up in the running container. This bit us during a recent commit-splitting exercise: editing `tests/conftest.py` on the host had zero effect on the running container until an explicit rebuild.

**Faster frontend iteration** (skip the Docker rebuild loop for frontend-only changes):
```bash
docker compose stop frontend
cd frontend && npm install && npm run dev
```

---

## 10. Testing

Zero real OpenAI calls: everything that would reach OpenAI is mocked.

| File | Covers |
|---|---|
| `test_auth.py` | Register/login happy path, duplicate email, wrong password, protected-route 401 |
| `test_meetings.py` | Upload, Celery dispatch, user isolation, 404 on wrong owner |
| `test_ask.py` | Meeting-scoped Q&A: happy path, 400 on unprocessed meeting, 404s, 401 |
| `test_calendar.py` | Date-range filtering, `meeting_date` vs `created_at` fallback, per-type event shape, user isolation, sorting |
| `test_streaming.py` | SSE frames and their order, fallback messages, mid-stream error handling |
| `test_agent.py`, `test_agent_tools.py` | The agent's limits, its six lookups, user isolation |
| `test_conversation.py` | Follow-up questions, history, excerpt labels |
| `test_long_extraction.py` | Long and busy meetings keep their items; repeats and changes are dropped |
| `test_rate_limit.py` | Each visitor has their own limit |
| `test_dates.py`, `test_process_meeting.py`, `test_transcript_limits.py` | Deadline phrases, processing twice, size limits |
| `test_llm.py` | Retry logic across timeout/rate-limit/4xx/5xx, extraction and embedding mocked end-to-end |

```bash
docker compose up -d
docker compose exec api pytest tests -v

# or from the host, using the published database port:
pip install -r requirements.txt
TEST_DATABASE_URL=postgresql://contextbridge:contextbridge@127.0.0.1:5433/contextbridge_test pytest tests -v
```

Test fixtures create/drop an isolated `contextbridge_test` database per session and roll back each test's transaction — so tests don't touch your dev data and don't leak state between runs. **Rate limiting is force-disabled in tests** (`RATE_LIMIT_ENABLED=false`, set in `conftest.py` before the app is imported) — the `registered_user`/`auth_headers` fixtures re-register and re-login on nearly every test, which would trip even a generous real-world rate limit within one pytest session.

---

## 11. Infrastructure & deployment

**Current production target:** a single Oracle Cloud Always Free server (`VM.Standard.E2.1.Micro`, 1 GB RAM + 6 GB swap, Mumbai, Ubuntu 22.04) at `contextbridge.dhruvdeshpande.in`. The topology is:

```
Internet ──▶ nginx (on the HOST, apt-installed) ── TLS :443, certbot certs
                 │  proxy_pass
                 ├─ /      → localhost:3000  (frontend container)
                 └─ /api/  → localhost:8000  (api container, prefix stripped)
                          │
                 docker compose stack (docker-compose.yml)
                 api · worker · frontend · db · redis
                 — all published ports bound to 127.0.0.1 only —
```

The key point: **nginx runs directly on the host, not in Docker.** It owns :80/:443, terminates TLS, and reverse-proxies to the container stack on localhost. That is why the containers only publish to `127.0.0.1` (in `docker-compose.yml`) — the host nginx is the sole public entrypoint, and Postgres/Redis must never be reachable from the internet.

- `infra/setup_ec2.sh` — one-time bootstrap: installs Docker + Compose plugin + git on a fresh Ubuntu server. (nginx + certbot are installed/configured separately on the host.)
- `infra/deploy.sh` — manual deploy: `git fetch` + `git reset --hard origin/main`, `docker compose up -d --build`, wait for DB healthcheck, run migrations, curl the health endpoint. Unlike the pipeline, it takes no backup.
- `infra/backup.sh` — dumps the database to `~/contextbridge_backups` on the same server and keeps the last 7. The pipeline runs it before each deploy; nothing runs it on a schedule, and no copy leaves the server.
- `nginx/contextbridge.conf` — the **host** nginx config. The *live* file is `/etc/nginx/sites-available/contextbridge`. Its proxy rules are the same, but certbot manages its TLS and redirect lines, so make changes there by hand instead of copying this file over it, then `sudo nginx -t && sudo systemctl reload nginx`. It sets `proxy_buffering off` on `/api/` (so SSE answers stream instead of being buffered into one lump) and `client_max_body_size 20M` (so transcript uploads over 1 MB don't 413).
- There is intentionally **no containerized nginx and no separate prod compose file** — an earlier `docker-compose.prod.yml` + `infra/nginx.conf` described an in-Docker nginx that would collide with the host nginx on :80/:443, so both were removed.

**Security posture / things to keep true:** the Oracle VCN Security List and the host's iptables should allow only 22 (SSH), 80, and 443 inbound. Even so, the compose ports bind to `127.0.0.1` as defense-in-depth so a loosened firewall can't accidentally expose Postgres (5433) or the unauthenticated Redis (6379).

**Environment variables** (the main ones, from `.env.example` / `.env.prod.example`):

| Variable | Required | Default | Notes |
|---|---|---|---|
| `DATABASE_URL` | yes | — | `postgresql://user:pass@host:port/db` |
| `REDIS_URL` | yes | — | `redis://host:port/0` |
| `SECRET_KEY` | yes | — | JWT signing secret |
| `OPENAI_API_KEY` | yes | — | |
| `OPENAI_EXTRACTION_MODEL` | no | `gpt-4o-mini` | |
| `OPENAI_RISK_MODEL` | no | `gpt-4o-mini` | finds gaps |
| `OPENAI_EMBEDDING_MODEL` | no | `text-embedding-3-small` | |
| `RATE_LIMIT_ENABLED` | no | `true` | forced `false` in tests |
| `CORS_ORIGINS` | no | `http://localhost:3000` | comma-separated; add your deployed frontend's origin here |
| `NEXT_PUBLIC_API_URL` | no | `http://localhost:8000` | **Docker build arg**, not a runtime env var — see [§14](#14-known-quirks--things-that-will-trip-you-up) |

---

## 12. CI/CD

Two separate GitHub Actions workflows, both triggered on push-to-main and PRs-to-main — they run independently and you'll see two separate check runs for one push:

- **`ci.yml`** — lightweight: builds the `api` Docker image, runs `python -c "import app.main"` inside it as a smoke test. No pytest, no deploy.
- **`deploy.yml`** — the real pipeline: spins up Postgres+pgvector and Redis as service containers, runs the full `pytest tests/ -v` suite, and — **only on push to `main`, not on PRs** — SSHes into the Oracle Cloud server with the `ORACLE_SSH_KEY` repo secret (the server's public host key is pinned in the workflow) and, stopping at the first failure:
  1. backs up the database with `infra/backup.sh` (last 7 kept in `~/contextbridge_backups`)
  2. resets the checkout to the exact commit that was tested
  3. builds the images one at a time (1 GB of RAM), then runs `alembic upgrade head`
  4. recreates the services and waits for the api, frontend and Celery worker to respond

The deploy syncs with `git fetch` + `git reset --hard <tested commit>` (not `git pull`) **on purpose**: a hand-edit made directly to a tracked file on the server used to wedge the pipeline (`git pull` refuses to overwrite local changes). `reset --hard` makes the server checkout an exact mirror of the pushed commit every deploy — so if you ever need to change something on the box, change it in the repo and push, never edit in place. (The deploy does **not** touch the host nginx config or `.env`, which are not tracked / live outside the checkout.)

---

## 13. Key design decisions (the "why")

**pgvector instead of a dedicated vector DB.** One less service to run, and keeping vectors in the same Postgres instance as structured data means one transaction boundary, no cross-service sync issues. There is no vector index: a search compares the question with every chunk of the user's own meetings. That is exact, and an index on `meeting_id` keeps other users' chunks out of the way. An approximate index (HNSW) would be faster with very large accounts, but it can miss close matches, especially when results are also filtered by user, so it should wait until searches are measurably slow.

**Celery instead of FastAPI `BackgroundTasks`.** Covered in [§2](#2-high-level-architecture).

**`strict: true` on the extraction JSON schema.** Without it, GPT occasionally adds commentary, renames fields, or returns malformed JSON. Strict mode makes the API itself enforce the schema. A reply that still can't be read, for example because it was cut off, is not retried: the meeting is marked `failed`.

**Overlapping chunks for embeddings.** A decision that falls across a chunk boundary could be missed by similarity search. Repeating 50 of every 300 tokens makes that less likely.

**Redis-backed rate limiting via `slowapi`, not in-memory.** An in-process counter resets on every restart and would be separate for each copy of the API (there is one today). `swallow_errors=True` is a deliberate choice: a Redis blip should degrade to "unlimited" rather than take the whole API down.

**SSE instead of WebSockets for streaming Q&A.** Data only flows one direction (server → client) and the request is already a plain HTTP POST. `StreamingResponse` gets token-by-token delivery without a second protocol or a connection upgrade — WebSockets would solve a problem that doesn't exist here.

**Calendar events filtered in SQL, not Python.** The endpoint used to load every completed meeting (with decisions/gaps eagerly joined) and discard most of them in a Python loop comparing dates. It now filters with `COALESCE(meeting_date, DATE(created_at))` directly in the `WHERE` clause, so out-of-range meetings — and their child rows — are never fetched in the first place.

---

## 14. Known quirks / things that will trip you up

- **The rate limiter trusts `X-Real-IP`.** That is safe only while nginx sets it and the API port stays on 127.0.0.1. Opening port 8000 to the internet would let anyone avoid the limits by sending a different address each time.
- **A meeting can get stuck on `processing`** if the worker is killed partway through. Only `failed` meetings can be retried from the page.
- **`tests/` and `requirements.txt` are not bind-mounted into the running containers.** Editing them on the host has zero effect until you `docker compose build api` (and `worker`, if relevant) and recreate the containers. `app/` and `alembic/` *are* mounted, so those changes need no rebuild (restart the worker after changing code it uses).
- **`NEXT_PUBLIC_API_URL` must be a Docker build arg, not a container `environment:` entry.** Next.js inlines `NEXT_PUBLIC_*` variables into the JS bundle at `next build` time — by the time a container is actually running, it's too late for a runtime env var to change anything already baked into the served JS. `docker-compose.yml`'s frontend service passes it via `build.args`, sourced from `.env` with a `localhost:8000` fallback for local dev.
- **CORS origins and the frontend build URL used to be hardcoded directly in `app/main.py` and `docker-compose.yml` on the production server**, applied as a manual SSH edit rather than committed to the repo. This is exactly the kind of thing that causes the automated deploy's `git pull` to fail with "local changes would be overwritten." Both are now environment-driven (`CORS_ORIGINS`, `NEXT_PUBLIC_API_URL`) specifically so this can't happen the same way again — if you ever find yourself hand-editing a tracked file on the server to make something work, that's a signal the value needs to become a `.env` var instead, not a one-off patch.
- **TLS is terminated by nginx on the host, not in Docker.** There is one compose file (`docker-compose.yml`) and it contains no nginx service — that's correct, not an oversight. The reverse proxy + certs live on the host (`/etc/nginx/sites-available/contextbridge`, certbot). Editing the repo's nginx config changes nothing on the server. Don't reintroduce a containerized nginx unless you also stop the host one — they both want :80/:443.
- **The compose stack publishes only to `127.0.0.1`.** If you add a service that genuinely needs to be reachable from outside, route it through the host nginx — do **not** publish it on `0.0.0.0`. Postgres and Redis in particular must stay private.
- **Windows/Linux line-ending noise.** There's no `.gitattributes` in this repo. If you're developing on Windows and the remote server is Linux, `git diff` can occasionally show a file as "entirely changed" when only one real line differs — that's CRLF vs LF, not a real conflict. Diff with `-b` (ignore whitespace) to see the actual change.
- **Two GitHub Actions workflows fire on every push to `main`.** `ci.yml` checks that the Docker image builds and the app imports; `deploy.yml` runs the tests and deploys — seeing two separate check runs for one push is expected, not a sign something's misconfigured.

---

## 15. Common tasks — where to start

**Add a new extracted field (e.g., a "priority" on action items):**
1. Add the column to `app/models/action_item.py`, generate a migration (`alembic revision --autogenerate -m "add priority to action items"`), review the generated file, `alembic upgrade head`.
2. Add it to `EXTRACTION_SCHEMA` in `app/services/llm.py` (required field, so add it to `required: [...]` too — `strict: true` schemas require every property to be listed as required, using `["string", "null"]` union types for "optional").
3. Update `app/tasks/process_meeting.py`'s `ActionItem(...)` construction to pass the new field through.
4. Add it to `ActionItemOut` in `app/schemas/meeting.py`.
5. Update the frontend's `ActionItem` interface in `lib/api.ts` and wherever it's rendered (`meetings/[id]/page.tsx`, `calendar/page.tsx`).
6. Add test coverage — probably extending `test_meetings.py` or `test_calendar.py`'s fixtures.

**Add a new API route:** put it in `app/api/meetings.py` (or `auth.py` for account-related things) next to the routes it's most related to. Add `request: Request` as the first param and a `@limiter.limit(...)` decorator if it's expensive or abuse-prone — check the existing limits in [§6](#6-api-reference) for what tier makes sense. Add a Pydantic response model. Write a test.

**Add a new frontend page:** create `app/<route>/page.tsx`, add a `useEffect` redirect-if-not-logged-in guard (copy the pattern from any existing page), add a nav entry to `components/site-nav.tsx`'s `NAV_ITEMS` array if it needs a permanent nav link (this automatically updates both the desktop top bar and the phone tab bar, since both render from the same array).

**Add a step to the onboarding tour:** add an entry to `frontend/lib/walkthrough-steps.ts` (path, selector, title, body, placement), and add the matching `data-tour="..."` attribute to the target element. If the target is in the navigation, both the desktop and phone versions render from the same `NAV_ITEMS` array in `site-nav.tsx`, so one `data-tour` value naturally covers both.

**Debug a failed meeting:** check `docker compose logs worker` for the exception (the task re-raises after setting status to `failed`, so the traceback is there). The "Try Again" button on the meeting detail page calls `POST /meetings/{id}/reprocess`, which deletes the meeting's `Decision`/`ActionItem`/`Gap`/`MeetingChunk` rows and re-queues the task from scratch.
