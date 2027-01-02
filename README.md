# ContextBridge

**Meeting intelligence platform.** Paste a transcript — AI extracts every decision made, action item assigned, and implicit gap left unresolved. Ask natural-language questions across all your meetings or drill into a single one.

---

## What it does

| Feature | Detail |
|---------|--------|
| **Structured extraction** | GPT-4o-mini with strict JSON schema outputs decisions (+ owner, confidence), action items (+ assignee, blockers), and gaps (+ risk level) |
| **Gap detection** | Surfaces risks speakers did not flag themselves — unowned deadlines, unresolved disagreements, unacknowledged dependencies |
| **Cross-meeting agent** | Ask "who is holding up the launch?" across all your meetings; the model decides what to look up, using six read-only tools |
| **Meeting-scoped Q&A** | Ask questions scoped to a single meeting from the detail page |
| **Live answers** | Single-meeting answers stream token by token over SSE; the agent streams what it is looking up, then its answer |
| **Async processing** | Upload returns instantly; Celery worker handles the OpenAI calls in the background |
| **LLM retry logic** | Transient OpenAI errors (timeout, rate limit, 5xx) are retried with exponential backoff |
| **Rate limiting** | Redis-backed limits per visitor address on every route — tighter on auth and OpenAI-backed endpoints |

---

## Architecture

```
Browser (Next.js 14)
        |  REST/JSON
        v
FastAPI (Uvicorn)
        |
        |--- PostgreSQL (pgvector)
        |         |-- users
        |         |-- meetings
        |         |-- decisions / action_items / gaps
        |         +-- meeting_chunks  <- 1536-dim vectors for RAG
        |
        |--- Redis  <-- Celery broker + result backend
        |
        +--- Celery Worker
                  |
                  +--- OpenAI API
                            |-- gpt-4o-mini  (extraction + Q&A)
                            +-- text-embedding-3-small  (vectors)
```

### Request lifecycle: upload

```
POST /meetings/upload
  -> create Meeting row (status=pending)
  -> enqueue process_meeting_task via Celery
  -> return 201 immediately

[Celery worker picks up task]
  -> status = processing
  -> extract_meeting_intelligence(transcript)   <- GPT, strict JSON schema; long or busy meetings in parts
  -> write decisions / action_items / gaps to DB
  -> chunk_text(transcript)                     <- overlapping chunks
  -> embed_texts(chunks)                        <- OpenAI embeddings
  -> write MeetingChunk rows (pgvector)
  -> status = completed  (or failed on error)
```

### Request lifecycle: questions about all meetings (agent)

```
POST /meetings/query, /meetings/query/stream
  -> send the question and the tool list to GPT
  -> GPT replies with text?        that is the answer, stop
  -> GPT asks for tools?           run them for this user, add the results, ask again
                                   (at most 6 rounds and 12 lookups)
  -> the streaming route sends each lookup's name, then the answer and its source meetings
```

| Tool | Returns |
|------|---------|
| `search_transcripts` | The closest transcript excerpts (vector search) |
| `list_action_items` | Every matching action item, with totals per person |
| `list_decisions`, `list_risks`, `list_meetings` | Every matching row, newest first |
| `get_meeting` | One meeting's decisions, action items and risks |

### Request lifecycle: questions about one meeting (RAG)

```
POST /meetings/{id}/ask
  -> condense_question(history, question)          <- a follow-up becomes a full question
  -> transcript up to 90,000 characters: send all of it
     longer: embed the question, take the 15 closest chunks, in spoken order,
     and mark the answer `partial`
  -> answer_with_context(question, text, extracted summary)

POST /meetings/{id}/ask/stream
  -> the same, streamed token by token; a `partial` event comes first for a long meeting
```

---

## Tech stack

| Layer | Choice | Why |
|-------|--------|-----|
| API | FastAPI | Async, typed, auto-docs at `/docs` |
| ORM | SQLAlchemy 2.0 | Mature, explicit, good pgvector support |
| Vector search | pgvector | No extra infra; vectors live in the same Postgres instance |
| Async tasks | Celery + Redis | Decouples slow OpenAI calls from HTTP responses; queued tasks survive an API restart |
| LLM extraction | OpenAI structured outputs (`strict: true`) | Guarantees schema-valid JSON; no output-parsing hacks |
| Embeddings | `text-embedding-3-small` | Fast, cheap, 1536 dims, strong semantic quality |
| Frontend | Next.js 14 App Router + Tailwind | Modern React stack; SSR-ready |
| Auth | JWT (python-jose) + bcrypt | Stateless, standard |
| Rate limiting | `slowapi` + Redis | Shares the existing Redis instance; counts survive an API restart |

### Key design decisions

**Why an agent for questions across meetings?**
Vector search returns the *closest* excerpts, so it can't promise a complete list, and the answer to "who is handling the blocker?" is often in a different meeting from the question. On a 24-meeting test set, one search plus one prompt got 50% right and the agent got 100% (after tuning on it); see [evals](evals/README.md#agent). It takes about two seconds longer per answer. Questions about a single meeting do not need it: there is nowhere else to look.

**Why send the whole transcript for one meeting?**
A vector search on a 13,000-word test meeting found 41% of the facts that hard questions needed with 5 chunks and 56% with 15; sending the whole transcript found 88%, in the same 2 seconds (a one-off check, not one of the stored evals). Most meetings are short enough. Longer ones are searched, and the page says the answer may have missed something. Uploads over 400,000 characters are refused, to bound the time and cost of processing one. The limits are in `app/core/config.py`.

**Why read long meetings in parts?**
However long a meeting is, one call returns about 10 to 15 tasks and decisions and silently leaves out the rest: a 13,000-word planning meeting came back with 2 tasks. So a transcript is read in parts of 12,000 characters, and a part whose list comes back full is read again in halves. Something said twice, or changed later, is then in the list twice; similar items are paired up by embedding and the model says whether each pair is the same. It can only drop an item, never reword one, and if that step fails everything is kept. On held-out meetings with 19 planted items each, this cut what was lost from 4.3 to 1.3 on average; see [evals](evals/README.md#long-meetings). A typical short meeting is still one call.

**How is the agent kept safe?**
Its tools only read. The user id comes from the login, never from the model, so no argument it invents can reach someone else's meetings. Rounds and lookups are capped.

**Why pgvector instead of a dedicated vector DB?**
One less service to run, and keeping vectors in the same DB as structured data means one transaction boundary and no sync issues. There is no vector index: a search compares the question with every chunk of the user's own meetings. That is exact, and an index on `meeting_id` keeps other users' chunks out of the way. An approximate index (HNSW) would be faster with very large accounts, but it can miss close matches, especially when results are also filtered by user, so it should wait until searches are measurably slow.

**Why Celery instead of FastAPI `BackgroundTasks`?**
`BackgroundTasks` runs inside the API process, so a restart loses the job. With Celery the work waits in Redis and runs in its own process, so the API can restart without losing it, and more workers can be added. The cost is one Redis instance. One gap remains: if the worker itself is killed partway through, that meeting stays on `processing`.

**Why `strict: True` on the JSON schema?**
Without it, GPT sometimes adds commentary, renames fields, or returns malformed JSON. Strict mode makes the API enforce the exact schema, so the reply can be read as JSON without clean-up code. If a reply still can't be read, for example because it was cut off, the meeting is marked `failed` and can be retried from its page.

**Why overlapping chunks for embeddings?**
A decision that falls across a chunk boundary could be missed. Repeating 50 of every 300 tokens makes that less likely.

**Why rate limit with slowapi + Redis instead of an in-memory limiter?**
An in-memory counter resets on every restart and would be separate for each copy of the API. Redis keeps one shared count, at the cost of one round-trip per request. `swallow_errors=True` means that if Redis is down, requests are let through without a limit instead of failing. Visitors are told apart by the address nginx passes in `X-Real-IP`; people behind the same network address share a limit.

**Why are gaps found in a separate read?**
A gap is often two facts said far apart: the licence ends on the 15th, and the launch moves to the 18th. Asked for together with tasks and decisions, in parts, the model found 20% of the planted gaps in a meeting not used for tuning (5 gaps, 3 runs). A second read of the whole transcript, only for gaps, found 80% with the same model. It lists the dates first, and has to quote where the meeting dealt with something before dropping it. It runs at the same time as the first read, and if it fails, the gaps from the parts are kept.

**Why SSE instead of WebSockets for streaming Q&A?**
The data only flows one direction (server to client) and the request is already a plain HTTP POST. SSE over `StreamingResponse` gets token-by-token delivery without a second protocol, a connection upgrade, or extra infra — WebSockets would be solving a problem that isn't there.

---

## Running locally

### Prerequisites

- Docker Desktop
- An OpenAI API key

### 1. Clone and configure

```bash
git clone https://github.com/dhruvdeshpande02/contextbridge.git
cd contextbridge
cp .env.example .env
# open .env and set OPENAI_API_KEY
```

### 2. Start the stack

```bash
docker compose up --build
```

Five services start:

| Service | Port | Description |
|---------|------|-------------|
| `api` | 8000 | FastAPI + Uvicorn |
| `worker` | — | Celery worker (same image as api) |
| `db` | 5433 | Postgres 16 + pgvector |
| `redis` | 6379 | Celery broker |
| `frontend` | 3000 | Next.js 14 |

### 3. Run migrations

```bash
docker compose exec api alembic upgrade head
```

### 4. Open the app

- Frontend: http://localhost:3000
- API docs: http://localhost:8000/docs

### Running the frontend separately (faster dev HMR)

```bash
docker compose stop frontend
cd frontend
npm install
npm run dev   # http://localhost:3000
```

---

## Running tests

Tests use a real Postgres instance (the Docker stack) but an isolated `contextbridge_test` database that is created and destroyed each test session. No real OpenAI calls are made.

```bash
# Ensure the stack is running
docker compose up -d

# Run from inside the container
docker compose exec api pytest tests -v

# Or from your machine, using the published database port
pip install -r requirements.txt
TEST_DATABASE_URL=postgresql://contextbridge:contextbridge@127.0.0.1:5433/contextbridge_test pytest tests -v
```

### Test coverage

| File | What is tested |
|------|---------------|
| `test_auth.py` | Register, login, duplicate email, wrong password, protected route guard |
| `test_meetings.py` | Upload, Celery task dispatch, list isolation between users, 404 on wrong owner, empty list on pending meeting |
| `test_ask.py` | Meeting-scoped Q&A: happy path, 400 on unprocessed, 404 on wrong user, 404 on nonexistent, 401 without token |
| `test_calendar.py` | Date-range filtering, meeting_date vs created_at fallback, decisions/gaps/actions on the right day, user isolation, sorting |
| `test_streaming.py` | Streaming Q&A: token frames, the agent's `step` and `sources` frames, fallback messages, mid-stream error handling, 400/401 guards |
| `test_agent.py` | The agent loop: round and lookup limits, repeated lookups, runs only as the logged-in user |
| `test_agent_tools.py` | The six lookups: filters, totals, blockers, user isolation |
| `test_conversation.py` | Follow-up questions, conversation history, excerpt labels |
| `test_dates.py` | Turning "by next Wednesday" into a date |
| `test_process_meeting.py` | Processing a meeting twice replaces its rows instead of duplicating them |
| `test_rate_limit.py` | One visitor reaching the limit doesn't block another; a made-up address doesn't help |
| `test_transcript_limits.py` | Upload size limit; whole transcript or closest excerpts |
| `test_long_extraction.py` | Splitting loses nothing; long and busy meetings keep every task; repeated and changed items are dropped, and nothing is dropped if that check fails |
| `test_llm.py` | Retry logic: succeeds first try, recovers after transient failures, raises after max retries, 4xx not retried, 5xx retried; extract and embed mocked end-to-end |

Rate limiting is disabled in tests (`RATE_LIMIT_ENABLED=false`, set in `conftest.py`) — the fixtures re-register and re-login dozens of times per session, which would trip the limiter itself rather than testing real abuse.

---

## Environment variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DATABASE_URL` | yes | — | `postgresql://user:pass@host:port/db` |
| `REDIS_URL` | yes | — | `redis://host:port/0` |
| `SECRET_KEY` | yes | — | Random string for JWT signing |
| `OPENAI_API_KEY` | yes | — | Your OpenAI key |
| `OPENAI_EXTRACTION_MODEL` | no | `gpt-4o-mini` | Model used for extraction and Q&A |
| `OPENAI_RISK_MODEL` | no | `gpt-4o-mini` | Model used to find gaps |
| `OPENAI_EMBEDDING_MODEL` | no | `text-embedding-3-small` | Model used for embeddings |
| `RATE_LIMIT_ENABLED` | no | `true` | Disabled automatically in the test suite; set `false` to turn off locally |
| `CORS_ORIGINS` | no | `http://localhost:3000` | Comma-separated list of origins the API accepts browser requests from |
| `NEXT_PUBLIC_API_URL` | no | `http://localhost:8000` | Frontend's API base URL — a Docker **build arg**, not a runtime env var (see `docker-compose.yml`) |

---

## API reference

Full interactive docs at `/docs` when the server is running.

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/auth/register` | — | Create account |
| POST | `/auth/login` | — | Get JWT token |
| POST | `/meetings/upload` | yes | Upload transcript (pasted text), enqueue processing |
| POST | `/meetings/upload-file` | yes | Upload a `.vtt` / `.txt` / `.docx` file, enqueue processing |
| GET | `/meetings` | yes | List your meetings |
| GET | `/meetings/{id}` | yes | Get single meeting + status |
| GET | `/meetings/{id}/decisions` | yes | Extracted decisions with confidence |
| GET | `/meetings/{id}/actions` | yes | Extracted action items with assignees |
| GET | `/meetings/{id}/gaps` | yes | Detected gaps with risk levels |
| GET | `/meetings/undated-actions` | yes | Action items with no due date, across all completed meetings |
| GET | `/meetings/calendar` | yes | Meetings/decisions/gaps/actions in a date range |
| POST | `/meetings/reprocess-dates` | yes | Re-queue all completed meetings missing a `meeting_date` |
| POST | `/meetings/{id}/reprocess` | yes | Reset a failed meeting to pending and re-queue it |
| POST | `/meetings/{id}/ask` | yes | Q&A scoped to one meeting |
| POST | `/meetings/{id}/ask/stream` | yes | Same, streamed token-by-token over SSE |
| POST | `/meetings/query` | yes | Q&A across all meetings, answered by the agent |
| POST | `/meetings/query/stream` | yes | Same over SSE: each lookup, then the answer |

The four Q&A routes take `{"question": "...", "history": [{"role": "user"|"assistant", "content": "..."}]}`. `history` holds the earlier turns of the conversation, oldest first, and is optional; only the last 8 messages are used. For a single meeting, a follow-up such as "And Carol's?" is first rewritten into a standalone question. The answer model then sees the transcript (or the closest excerpts of a long one) labelled with the meeting's title and date, the decisions, action items and gaps already extracted, and today's date.

All routes are rate limited (100/minute default; 10/minute on auth, 30/hour on uploads, 20/minute on the Q&A endpoints) — a 429 comes back with `{"error": "Rate limit exceeded: ..."}` once the limit is passed. Each visitor address has its own count.

---

## Project structure

```
contextbridge/
├── app/
│   ├── api/
│   │   ├── auth.py             # /auth routes
│   │   └── meetings.py         # /meetings routes
│   ├── core/
│   │   ├── config.py           # env var settings (Pydantic)
│   │   ├── database.py         # SQLAlchemy engine + session
│   │   ├── security.py         # JWT create/verify
│   │   ├── deps.py             # get_current_user FastAPI dependency
│   │   ├── celery_app.py       # Celery instance
│   │   └── rate_limit.py       # slowapi Limiter (Redis-backed)
│   ├── models/                 # SQLAlchemy ORM models
│   ├── schemas/                # Pydantic request/response shapes
│   ├── services/
│   │   ├── llm.py              # Extraction, embeddings, single-meeting answers, retries
│   │   ├── agent.py            # The agent loop for questions across meetings
│   │   ├── agent_tools.py      # Its six read-only lookups
│   │   ├── retrieval.py        # Vector search
│   │   ├── rag_context.py      # Labels and summaries given to the answer model
│   │   ├── chunking.py         # Chunks for embeddings, parts for long meetings
│   │   ├── dates.py            # Deadline phrases to dates
│   │   └── transcript_parser.py # .vtt / .txt / .docx to plain text
│   └── tasks/
│       └── process_meeting.py  # Celery task: extract + embed
├── alembic/                    # DB migrations
├── tests/                      # pytest suite (see above)
├── evals/                      # Quality measurements (see evals/README.md)
├── infra/                      # Backup, manual deploy and server setup scripts
├── nginx/                      # Copy of the host nginx config
├── frontend/                   # Next.js 14 app
│   ├── app/                    # Pages (App Router)
│   ├── components/             # Navigation, logo, conversation, guided tour, etc.
│   └── lib/                    # API client, auth token helpers
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```
