"""
Shared plumbing for the eval runners: settings, a disk cache, the Gemini
client (generator + judge), dataset I/O and result writing.

Import this module BEFORE anything from `app.*`: it pins the pipeline's
OpenAI temperature to 0 so runs are comparable.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
EVALS_DIR = ROOT / "evals"
DATASETS_DIR = EVALS_DIR / "datasets"
RESULTS_DIR = EVALS_DIR / "results"
CACHE_DIR = EVALS_DIR / ".cache"

# Run from the repo root so the app's Settings finds .env.
os.chdir(ROOT)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENAI_TEMPERATURE", "0")


class EvalSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gemini_api_key: str
    # Comma-separated fallback chains, tried in order. The free tier allows
    # ~20 requests/day PER MODEL, so when one model's daily quota runs out the
    # next takes over (and stays skipped until its quota resets). Each role
    # starts on a different model so they don't drain the same pool. Gemini
    # Pro has no free-tier quota; with billing enabled, put a Pro model first.
    eval_generator_model: str = "gemini-3.5-flash,gemini-3-flash-preview,gemini-3.6-flash,gemini-3.7-flash,gemini-3.8-flash"
    eval_judge_model: str = "gemini-3-flash-preview,gemini-3.5-flash,gemini-3.6-flash,gemini-3.7-flash,gemini-3.8-flash"
    eval_matcher_model: str = "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3-flash-preview,gemini-3.5-flash"
    # The Docker Postgres as seen from the host. A separate database, so
    # evals never touch app data; dropped and recreated on every run.
    eval_database_url: str = "postgresql://contextbridge:contextbridge@127.0.0.1:5433/contextbridge_eval"
    # Rough OpenAI prices (USD per 1M tokens) for the cost estimate in reports.
    price_chat_input: float = 0.15
    price_chat_output: float = 0.60
    price_embedding: float = 0.02


eval_settings = EvalSettings()

T = TypeVar("T", bound=BaseModel)


# ── Disk cache ───────────────────────────────────────────────────────────────

def cache_key(*parts: Any) -> str:
    raw = json.dumps(parts, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def cached(namespace: str, key: str, fn, *, refresh: bool = False):
    """Return the JSON-serialisable result of fn(), memoised on disk."""
    path = CACHE_DIR / namespace / f"{key}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    value = fn()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Written elsewhere and moved into place, so a parallel run never reads half a file.
    part = path.with_suffix(f".{os.getpid()}.part")
    part.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    try:
        part.replace(path)
    except PermissionError:  # Windows: another run is using the same entry, which holds the same value
        part.unlink()
    return value


# ── Gemini ───────────────────────────────────────────────────────────────────

class Usage:
    """Counts calls/tokens per model across a run (for the report)."""

    def __init__(self) -> None:
        self.by_model: dict[str, dict[str, int]] = {}

    def add(self, model: str, inp: int, out: int) -> None:
        u = self.by_model.setdefault(model, {"calls": 0, "input_tokens": 0, "output_tokens": 0})
        u["calls"] += 1
        u["input_tokens"] += inp
        u["output_tokens"] += out


gemini_usage = Usage()
_gemini_client = None


def _client():
    global _gemini_client
    if _gemini_client is None:
        from google import genai
        from google.genai import types

        # Without a timeout a dropped connection can hang a request forever.
        _gemini_client = genai.Client(api_key=eval_settings.gemini_api_key,
                                      http_options=types.HttpOptions(timeout=120_000))  # milliseconds
    return _gemini_client


class QuotaExhausted(RuntimeError):
    """Every model in a fallback chain is out of daily quota."""


_QUOTA_FILE = CACHE_DIR / "gemini_quota.json"


def _exhausted_until() -> dict[str, float]:
    try:
        return json.loads(_QUOTA_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _mark_exhausted(model: str, seconds: float) -> None:
    state = _exhausted_until()
    state[model] = time.time() + seconds
    _QUOTA_FILE.parent.mkdir(parents=True, exist_ok=True)
    _QUOTA_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _retry_delay(exc) -> float | None:
    """Seconds from the error's RetryInfo detail ('74682s'), if present."""
    import re

    m = re.search(r"retryDelay'?:\s*'(\d+(?:\.\d+)?)s'", str(exc))
    return float(m.group(1)) if m else None


def model_chain(spec: str | list[str]) -> list[str]:
    return [m.strip() for m in spec.split(",") if m.strip()] if isinstance(spec, str) else list(spec)


def gemini_json(models: str | list[str], prompt: str, schema: type[T], *, system: str | None = None,
                max_attempts: int = 5) -> tuple[T, str]:
    """
    One Gemini call that must return JSON matching `schema` (a pydantic
    model). Returns (parsed, model_used). `models` is a fallback chain:
      * daily quota exhausted (429 ...PerDay) -> remember it, move to next model
      * per-minute limit (429)                -> wait as instructed, retry same model
      * overloaded / server error (5xx)       -> back off; after a few tries, next model
      * model not available (404)             -> next model
    """
    import httpx
    from google.genai import errors, types

    config = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json",
        response_schema=schema,
        temperature=0,
    )
    chain = model_chain(models)
    now = time.time()
    skipped = {m: t for m, t in _exhausted_until().items() if t > now}
    for model in chain:
        if model in skipped:
            continue
        delay = 5.0
        for attempt in range(1, max_attempts + 1):
            try:
                resp = _client().models.generate_content(model=model, contents=prompt, config=config)
                meta = resp.usage_metadata
                gemini_usage.add(model, (meta.prompt_token_count or 0) if meta else 0,
                                 (meta.candidates_token_count or 0) if meta else 0)
                if not resp.text:
                    raise ValueError(f"Empty response from {model}")
                return schema.model_validate_json(resp.text), model
            except errors.APIError as exc:
                text_ = str(exc)
                if exc.code == 429 and "PerDay" in text_:
                    wait = _retry_delay(exc) or 24 * 3600
                    _mark_exhausted(model, wait)
                    print(f"    {model}: daily quota used up (resets in {wait / 3600:.1f}h), trying next model", flush=True)
                    break
                if exc.code == 404:
                    print(f"    {model}: not available, trying next model", flush=True)
                    break
                if exc.code == 429:
                    wait = _retry_delay(exc) or delay
                    print(f"    {model}: rate limited, waiting {wait:.0f}s", flush=True)
                    time.sleep(wait + 1)
                    continue
                if exc.code in (500, 502, 503, 504) and attempt < max_attempts:
                    print(f"    {model}: {exc.code}, retrying in {delay:.0f}s", flush=True)
                    time.sleep(delay)
                    delay = min(delay * 2, 60)
                    continue
                if exc.code in (500, 502, 503, 504):
                    print(f"    {model}: still {exc.code}, trying next model", flush=True)
                    break
                raise
            except ValueError:
                if attempt == max_attempts:
                    break
                print(f"    {model}: invalid JSON (attempt {attempt}), retrying", flush=True)
            except (httpx.TransportError, ConnectionError) as exc:
                # Dropped connections / timeouts on a flaky network: back off and retry.
                if attempt == max_attempts:
                    break
                print(f"    {model}: network error ({type(exc).__name__}), retrying in {delay:.0f}s", flush=True)
                time.sleep(delay)
                delay = min(delay * 2, 60)
    resets = {m: f"{(t - time.time()) / 3600:.1f}h" for m, t in _exhausted_until().items() if m in chain and t > time.time()}
    raise QuotaExhausted(f"No model in {chain} could answer. Daily quota resets in: {resets or 'n/a'}")


def gemini_json_cached(namespace: str, role: str, prompt: str, schema: type[T], *,
                       system: str | None = None, refresh: bool = False) -> tuple[T, str]:
    """Cached gemini_json. The cache key is the ROLE (e.g. "judge"), not the
    model, so falling back to another model doesn't invalidate past verdicts;
    the model that answered is stored alongside each result."""
    chain = {"generator": eval_settings.eval_generator_model, "judge": eval_settings.eval_judge_model,
             "matcher": eval_settings.eval_matcher_model}[role]
    key = cache_key(role, system, prompt, schema.model_json_schema())

    def run():
        obj, used = gemini_json(chain, prompt, schema, system=system)
        return {"model": used, "data": obj.model_dump()}

    entry = cached(namespace, key, run, refresh=refresh)
    return schema.model_validate(entry["data"]), entry["model"]


# ── OpenAI cost estimate (the pipeline's own calls) ──────────────────────────

class PipelineUsage:
    """Estimated token counts for the pipeline's OpenAI calls (tiktoken)."""

    def __init__(self) -> None:
        self.chat_in = self.chat_out = self.embed = 0
        self.chat_calls = self.embed_calls = 0

    def chat(self, prompt_text: str, output_text: str) -> None:
        from app.services.chunking import ENCODING

        self.chat_calls += 1
        self.chat_in += len(ENCODING.encode(prompt_text))
        self.chat_out += len(ENCODING.encode(output_text))

    def embedding(self, texts: list[str]) -> None:
        from app.services.chunking import ENCODING

        self.embed_calls += 1
        self.embed += sum(len(ENCODING.encode(t)) for t in texts)

    def summary(self) -> dict:
        s = eval_settings
        cost = (self.chat_in * s.price_chat_input + self.chat_out * s.price_chat_output
                + self.embed * s.price_embedding) / 1_000_000
        return {
            "chat_calls": self.chat_calls, "chat_input_tokens": self.chat_in,
            "chat_output_tokens": self.chat_out, "embedding_calls": self.embed_calls,
            "embedding_tokens": self.embed, "estimated_cost_usd": round(cost, 4),
            "note": "estimate for uncached calls only (tiktoken counts x list prices)",
        }


# ── Dataset & results I/O ────────────────────────────────────────────────────

def load_dataset(name: str) -> list[dict]:
    path = DATASETS_DIR / f"{name}.jsonl"
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_results(kind: str, payload: dict, markdown: str) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = RESULTS_DIR / f"{kind}-{stamp}"
    payload = {"kind": kind, "created_at": stamp, **payload}
    base.with_suffix(".json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    base.with_suffix(".md").write_text(markdown, encoding="utf-8")
    return base.with_suffix(".md")


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"
