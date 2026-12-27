import json
import logging
import time
from datetime import date, datetime, timezone

from openai import OpenAI, APITimeoutError, APIConnectionError, RateLimitError, APIStatusError

from app.core.config import settings
from app.services.dates import normalize_extraction

logger = logging.getLogger(__name__)

client = OpenAI(api_key=settings.openai_api_key)

EXTRACTION_SCHEMA = {
    "name": "meeting_extraction",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "meeting_date": {"type": ["string", "null"]},
            "decisions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "owner": {"type": ["string", "null"]},
                        "confidence": {"type": "number"},
                    },
                    "required": ["text", "owner", "confidence"],
                    "additionalProperties": False,
                },
            },
            "action_items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "assignee": {"type": ["string", "null"]},
                        "depends_on": {"type": ["string", "null"]},
                        "due_phrase": {"type": ["string", "null"]},
                        "due_date": {"type": ["string", "null"]},
                    },
                    "required": ["text", "assignee", "depends_on", "due_phrase", "due_date"],
                    "additionalProperties": False,
                },
            },
            "gaps": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {"type": "string"},
                        "risk_level": {"type": "string", "enum": ["low", "medium", "high"]},
                    },
                    "required": ["description", "risk_level"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["meeting_date", "decisions", "action_items", "gaps"],
        "additionalProperties": False,
    },
}

def _extraction_system_prompt(reference_date: date | None = None) -> str:
    # reference_date pins "today" so relative dates ("last Thursday") resolve
    # deterministically — the eval harness passes the transcript's own date.
    today = (reference_date or datetime.now(timezone.utc).date()).strftime("%Y-%m-%d")
    return (
        f"Today's date is {today}. "
        "You analyze meeting transcripts for a team intelligence tool. Extract:\n"
        "1. meeting_date: the date the meeting took place, as ISO-8601 (YYYY-MM-DD). "
        "Infer from explicit dates in the transcript (e.g. 'Monday June 23rd', '2026-06-27'). "
        "If only a weekday or relative phrase is given (e.g. 'last Thursday'), resolve it relative to today's date. "
        "Return null if not determinable.\n"
        "2. decisions: explicit decisions made, with an owner if named (else null) and a confidence score "
        "0-1 reflecting how clearly the transcript states the decision.\n"
        "3. action_items: concrete tasks assigned, with an assignee if named (else null), depends_on noting "
        "any blocking item mentioned (else null), due_phrase = the deadline words exactly as said "
        "(e.g. 'by next Wednesday', 'end of the month', 'by July 8th'; else null), and due_date as ISO-8601 "
        "if a deadline is mentioned — resolve relative phrases against the meeting date — else null.\n"
        "4. gaps: risks or unresolved issues that were NOT explicitly flagged by speakers but are implied — "
        "e.g. a deadline with no owner, a disagreement left unresolved, a dependency nobody acknowledged. "
        "Rate each gap's risk_level as low, medium, or high.\n"
        "Only extract what is actually supported by the transcript. Return empty arrays if nothing qualifies."
    )

def _sampling_kwargs() -> dict:
    """Only send temperature when configured, so the default request is unchanged."""
    if settings.openai_temperature is None:
        return {}
    return {"temperature": settings.openai_temperature}


# Errors that are safe to retry (transient). 4xx client errors are not retried.
_RETRYABLE = (APITimeoutError, APIConnectionError, RateLimitError)


def _call_with_retry(fn, *, retries: int = 3, backoff: float = 2.0):
    """
    Call fn(), retrying on transient OpenAI errors with exponential backoff.
    RateLimitError uses the retry-after header when available.
    Raises the last exception if all attempts fail.
    """
    last_exc = None
    for attempt in range(1, retries + 1):
        try:
            return fn()
        except _RETRYABLE as exc:
            last_exc = exc
            wait = backoff ** attempt
            # Honour the retry-after header from rate-limit responses
            if isinstance(exc, RateLimitError) and hasattr(exc, "response"):
                try:
                    wait = float(exc.response.headers.get("retry-after", wait))
                except (TypeError, ValueError):
                    pass
            logger.warning("OpenAI transient error (attempt %d/%d): %s — retrying in %.1fs", attempt, retries, exc, wait)
            time.sleep(wait)
        except APIStatusError as exc:
            # 5xx server errors are retryable; 4xx are not (bad request, auth, etc.)
            if exc.status_code >= 500:
                last_exc = exc
                wait = backoff ** attempt
                logger.warning("OpenAI server error %d (attempt %d/%d) — retrying in %.1fs", exc.status_code, attempt, retries, wait)
                time.sleep(wait)
            else:
                raise
    raise last_exc


def extract_meeting_intelligence(transcript: str, reference_date: date | None = None) -> dict:
    def _call():
        response = client.chat.completions.create(
            model=settings.openai_extraction_model,
            messages=[
                {"role": "system", "content": _extraction_system_prompt(reference_date)},
                {"role": "user", "content": transcript},
            ],
            response_format={"type": "json_schema", "json_schema": EXTRACTION_SCHEMA},
            timeout=60,
            **_sampling_kwargs(),
        )
        return json.loads(response.choices[0].message.content)

    result = _call_with_retry(_call)
    # Weekday arithmetic is done in code, not by the model (see app/services/dates.py).
    return normalize_extraction(result, reference_date or datetime.now(timezone.utc).date())


def embed_texts(texts: list[str]) -> list[list[float]]:
    def _call():
        response = client.embeddings.create(
            model=settings.openai_embedding_model,
            input=texts,
            timeout=30,
        )
        return [item.embedding for item in response.data]

    return _call_with_retry(_call)


# How many earlier messages (user + assistant) of a conversation are used.
HISTORY_MESSAGES = 8


def _answer_system_prompt(today: date | None = None) -> str:
    today_str = (today or datetime.now(timezone.utc).date()).isoformat()
    return (
        f"You are a meeting intelligence assistant. Today's date is {today_str}.\n"
        "You are given (1) a summary of the user's meetings with the decisions, action items and unresolved "
        "risks already extracted from them, and (2) transcript excerpts, each labelled with the meeting it "
        "comes from and that meeting's date.\n"
        "- Use the extracted summary for listing, ownership and deadline questions; use the excerpts for "
        "details, reasons and quotes. For counts, use the counts and totals stated in the summary.\n"
        "- The same first name in different meetings may be different people, and similar project names may "
        "be different projects. When a name or topic appears in more than one meeting, group your answer by "
        "meeting and never combine them into one person's or one project's list or closing summary; say that "
        "they may be different people.\n"
        "- Someone suggesting who should do a task is not ownership. A task is owned only if a person accepted "
        "it or was clearly assigned it; otherwise say it is unowned and describe what was said.\n"
        "- Dates: a meeting happened on its 'meeting date'. Upload dates are NOT meeting dates; never say a "
        "meeting happened on its upload date. Resolve relative deadlines ('next Wednesday', 'today', 'by "
        "Monday') only against the date of the meeting they were said in; if that date is unknown, say the "
        "calendar date can't be determined. Never resolve them against today's date: today's date is only for "
        "comparing with absolute due dates (e.g. what is overdue or due this week).\n"
        "- Earlier turns of the conversation are included. Use them to understand follow-up questions "
        "('and Carol's?', 'what is he doing about it?', 'that meeting').\n"
        "- The summary was extracted automatically and can contain mistakes. If an excerpt contradicts it (a "
        "different date, owner or task), trust the excerpt's own words and answer from them.\n"
        "- Before saying something isn't mentioned, check every excerpt and the summary for it, including "
        "wording that differs from the question's. If it truly is not there, say plainly that the meetings "
        "don't mention it. Do not guess, and do not offer a loosely related fact as if it answered the question."
    )


def _answer_messages(question: str, context_chunks: list[str], metadata: str,
                     history: list[dict] | None = None, today: date | None = None,
                     interpreted: str | None = None) -> list[dict]:
    """`interpreted` is the standalone rewrite of a follow-up (condense_question);
    stating it explicitly makes the model resolve 'that meeting' reliably."""
    context = "\n\n---\n\n".join(context_chunks) if context_chunks else "(no excerpts found)"
    metadata_block = f"Meeting summary (extracted):\n{metadata}\n\n" if metadata else ""
    prior = [{"role": t["role"], "content": t["content"]} for t in (history or [])[-HISTORY_MESSAGES:]]
    question_block = f"Question: {question}"
    if interpreted and interpreted.strip() != question.strip():
        question_block += f"\n(Given the conversation so far, this means: {interpreted})"
    return [
        {"role": "system", "content": _answer_system_prompt(today)},
        *prior,
        {"role": "user", "content": f"{metadata_block}Meeting excerpts:\n\n{context}\n\n{question_block}"},
    ]


def answer_with_context(question: str, context_chunks: list[str], metadata: str = "",
                        history: list[dict] | None = None, today: date | None = None,
                        interpreted: str | None = None) -> str:
    def _call():
        response = client.chat.completions.create(
            model=settings.openai_extraction_model,
            messages=_answer_messages(question, context_chunks, metadata, history, today, interpreted),
            timeout=60,
            **_sampling_kwargs(),
        )
        return response.choices[0].message.content

    return _call_with_retry(_call)


def stream_answer_with_context(question: str, context_chunks: list[str], metadata: str = "",
                               history: list[dict] | None = None, today: date | None = None,
                               interpreted: str | None = None):
    """
    Same prompt as answer_with_context, but yields the answer token-by-token
    as it's generated instead of waiting for the full completion.

    Retries only cover opening the stream (transient connection/rate-limit
    errors before any tokens have been sent) — once tokens start flowing to
    the client, a retry would mean silently duplicating output, so a mid-stream
    error just ends the generator and lets the caller surface it.
    """
    def _open_stream():
        return client.chat.completions.create(
            model=settings.openai_extraction_model,
            messages=_answer_messages(question, context_chunks, metadata, history, today, interpreted),
            timeout=60,
            stream=True,
            **_sampling_kwargs(),
        )

    stream = _call_with_retry(_open_stream)
    for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta


_CONDENSE_SYSTEM_PROMPT = (
    "You rewrite the user's latest message in a conversation about their meetings as a standalone question "
    "that can be understood without the conversation. Replace pronouns and references (he, she, it, they, "
    "that meeting, those, 'and Carol's?') with the specific people, meetings and topics they refer to, using "
    "the earlier turns. Do not answer the question and do not add facts. If the message is already "
    "standalone, return it unchanged. Output only the rewritten question."
)


def condense_question(question: str, history: list[dict] | None) -> str:
    """
    Turn a follow-up ("And Carol's?") into a standalone question ("What is
    Carol's deadline for the ECS task definitions?") so vector search can find
    the right chunks. No history means no LLM call. Any failure falls back to
    the original question rather than failing the request.
    """
    turns = (history or [])[-HISTORY_MESSAGES:]
    if not turns:
        return question
    convo = "\n".join(
        f"{'User' if t['role'] == 'user' else 'Assistant'}: {t['content'][:1500]}" for t in turns
    )

    def _call():
        response = client.chat.completions.create(
            model=settings.openai_extraction_model,
            messages=[
                {"role": "system", "content": _CONDENSE_SYSTEM_PROMPT},
                {"role": "user", "content": f"Conversation so far:\n{convo}\n\nLatest message: {question}"},
            ],
            timeout=20,
            **_sampling_kwargs(),
        )
        return (response.choices[0].message.content or "").strip()

    try:
        rewritten = _call_with_retry(_call)
    except Exception as exc:  # degrade to the raw question, never fail the request
        logger.warning("condense_question failed, using the raw question: %s", exc)
        return question
    return rewritten or question
