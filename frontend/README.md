# ContextBridge — Frontend

The Next.js 14 (App Router) web client for ContextBridge. Talks to the FastAPI
backend over REST + Server-Sent Events. Styling is Tailwind; server state is
managed with TanStack Query; the auth token lives in `localStorage`.

> For the full picture (backend, RAG pipeline, deployment) see the
> [root README](../README.md) and the [Developer Guide](../DEVELOPER_GUIDE.md).

## Run it

The normal way is via Docker Compose from the repo root (`docker compose up`),
which serves the frontend on http://localhost:3000.

For a faster HMR loop, run it standalone against the already-running API:

```bash
docker compose stop frontend      # from the repo root, if the stack is up
cd frontend
npm install
npm run dev                        # http://localhost:3000
```

## Configuration

| Variable | Purpose |
|----------|---------|
| `NEXT_PUBLIC_API_URL` | Base URL of the API. **Baked in at `next build`** (a `NEXT_PUBLIC_*` var), so it's passed as a Docker **build arg**, not a runtime env var. Defaults to `http://localhost:8000`. |

## Layout

```
app/            App Router pages (dashboard, calendar, query, meetings/*, auth)
components/     Navigation, page layouts, conversation, logo, status badge, walkthrough/, ui/
lib/            api.ts (the only file that calls fetch), auth.ts, dates, utils, tour steps
```
