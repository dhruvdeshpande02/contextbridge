"""
Thin, cached wrappers around the PRODUCTION pipeline functions, plus the
throwaway eval database. Runners call these so they measure exactly what
the app runs, while reruns stay cheap.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from evals.common import PipelineUsage, cache_key, cached, eval_settings

from app.core.config import settings  # noqa: E402  (after evals.common pins temperature)
from app.core.database import Base
from app.models.meeting import Meeting, MeetingStatus
from app.models.meeting_chunk import MeetingChunk
from app.models.user import User
from app.services import llm
from app.services.chunking import ENCODING, chunk_text
from app.services.retrieval import retrieve_chunks

usage = PipelineUsage()


# ── Cached production calls ──────────────────────────────────────────────────

def embed(texts: list[str], *, refresh: bool = False) -> list[list[float]]:
    """llm.embed_texts, cached per text; only uncached texts hit the API."""
    model = settings.openai_embedding_model
    keys = [cache_key(model, t) for t in texts]
    missing = [i for i, k in enumerate(keys) if refresh or not (cache_dir("embeddings") / f"{k}.json").exists()]
    if missing:
        batch = [texts[i] for i in missing]
        usage.embedding(batch)
        vectors = llm.embed_texts(batch)
        for i, v in zip(missing, vectors):
            cached("embeddings", keys[i], lambda v=v: v, refresh=True)
    return [cached("embeddings", k, lambda: None) for k in keys]


def cache_dir(namespace: str):
    from evals.common import CACHE_DIR

    return CACHE_DIR / namespace


def extract(transcript: str, reference_date, *, refresh: bool = False) -> dict:
    """llm.extract_meeting_intelligence, cached on everything that shapes the call."""
    from datetime import date

    ref = date.fromisoformat(reference_date) if isinstance(reference_date, str) else reference_date
    system = llm._extraction_system_prompt(ref)
    key = cache_key("extract", settings.openai_extraction_model, settings.openai_temperature,
                    system, llm.EXTRACTION_SCHEMA, transcript, settings.extraction_part_chars, llm._FULL_LIST, llm._PAIRS_PROMPT,
                    settings.openai_risk_model, llm._RISKS_PROMPT, llm._RISKS_SCHEMA)

    def run():
        t0 = time.perf_counter()
        result = llm.extract_meeting_intelligence(transcript, reference_date=ref)
        import json
        usage.chat(system + transcript, json.dumps(result))
        return {"result": result, "latency_s": round(time.perf_counter() - t0, 2)}

    return cached("extractions", key, run, refresh=refresh)


def answer(question: str, chunks: list[str], metadata: str = "", *, history: list[dict] | None = None,
           today=None, refresh: bool = False) -> dict:
    """llm.answer_with_context, cached on the exact messages sent."""
    messages = llm._answer_messages(question, chunks, metadata, history, today)
    key = cache_key("answer", settings.openai_extraction_model, settings.openai_temperature, messages)

    def run():
        t0 = time.perf_counter()
        text_out = llm.answer_with_context(question, chunks, metadata, history, today)
        usage.chat("".join(m["content"] for m in messages), text_out or "")
        return {"answer": text_out, "latency_s": round(time.perf_counter() - t0, 2)}

    return cached("answers", key, run, refresh=refresh)


# ── Chunking with character spans ────────────────────────────────────────────

def chunks_with_spans(transcript: str, chunk_tokens: int, overlap: int) -> list[tuple[str, tuple[int, int]]]:
    """Production chunk_text output, plus each chunk's character span in the
    transcript (needed to decide which chunks contain the evidence)."""
    chunks = chunk_text(transcript, chunk_tokens, overlap)
    tokens = ENCODING.encode(transcript)
    out = []
    for n, chunk in enumerate(chunks):
        start_tok = n * (chunk_tokens - overlap)
        start = len(ENCODING.decode(tokens[:start_tok]))
        end = start + len(chunk)
        if transcript[start:end] != chunk:  # token split inside a multi-byte char
            found = transcript.find(chunk[5:-5]) if len(chunk) > 10 else -1
            start, end = (found - 5, found - 5 + len(chunk)) if found >= 0 else (start, end)
        out.append((chunk, (max(0, start), end)))
    return out


# ── Eval database ────────────────────────────────────────────────────────────

def fresh_eval_db() -> sessionmaker:
    """Drop and recreate the eval database with the app's schema."""
    url = eval_settings.eval_database_url
    db_name = url.rsplit("/", 1)[1]
    admin = create_engine(url.rsplit("/", 1)[0] + "/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '{db_name}'"))
        conn.execute(text(f"DROP DATABASE IF EXISTS {db_name}"))
        conn.execute(text(f"CREATE DATABASE {db_name}"))
    admin.dispose()

    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


@dataclass
class IndexedCase:
    case: dict
    meeting_id: uuid.UUID
    chunk_spans: dict[uuid.UUID, tuple[int, int]] = field(default_factory=dict)


def _store_extraction(db: Session, meeting: Meeting, case: dict) -> None:
    """Save the pipeline's own (cached) extraction for this transcript, as the
    Celery task would, so Q&A sees the same extracted summary as production."""
    from datetime import date

    from app.models.action_item import ActionItem
    from app.models.decision import Decision
    from app.models.gap import Gap

    def iso(s):
        try:
            return date.fromisoformat(s) if s else None
        except ValueError:
            return None

    result = extract(case["transcript"], case["reference_date"])["result"]
    meeting.meeting_date = iso(result.get("meeting_date"))
    for d in result["decisions"]:
        db.add(Decision(meeting_id=meeting.id, text=d["text"], owner=d["owner"], confidence=d["confidence"]))
    for a in result["action_items"]:
        db.add(ActionItem(meeting_id=meeting.id, text=a["text"], assignee=a["assignee"],
                          depends_on=a["depends_on"], due_date=iso(a.get("due_date"))))
    for g in result["gaps"]:
        db.add(Gap(meeting_id=meeting.id, description=g["description"], risk_level=g["risk_level"]))


def index_cases(db: Session, cases: list[dict], chunk_tokens: int, overlap: int, *,
                with_extractions: bool = False) -> tuple[uuid.UUID, dict[str, IndexedCase]]:
    """Store every case as a completed meeting of one eval user, chunked and
    embedded exactly as the Celery task does (and, optionally, with the
    extracted decisions / action items / gaps)."""
    user = User(email="eval@contextbridge.local", hashed_password="!")
    db.add(user)
    db.flush()
    indexed: dict[str, IndexedCase] = {}
    for case in cases:
        meeting = Meeting(user_id=user.id, title=case["title"], raw_transcript=case["transcript"],
                          status=MeetingStatus.completed)
        db.add(meeting)
        db.flush()
        if with_extractions:
            _store_extraction(db, meeting, case)
        pieces = chunks_with_spans(case["transcript"], chunk_tokens, overlap)
        vectors = embed([p[0] for p in pieces])
        ic = IndexedCase(case=case, meeting_id=meeting.id)
        for idx, ((chunk, span), vec) in enumerate(zip(pieces, vectors)):
            row = MeetingChunk(meeting_id=meeting.id, chunk_index=idx, text=chunk, embedding=vec)
            db.add(row)
            db.flush()
            ic.chunk_spans[row.id] = span
        indexed[case["id"]] = ic
    db.commit()
    return user.id, indexed


def search(db: Session, question: str, *, meeting_id=None, user_id=None, k: int) -> list[MeetingChunk]:
    [q_vec] = embed([question])
    return retrieve_chunks(db, q_vec, meeting_id=meeting_id, user_id=user_id, k=k)
