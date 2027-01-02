import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone

import numpy as np
from openai import OpenAI, APITimeoutError, APIConnectionError, RateLimitError, APIStatusError

from app.core.config import settings
from app.services.chunking import split_into_parts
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


def _extract_part(transcript: str, reference_date: date | None) -> dict:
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

    return _call_with_retry(_call)


# Lines repeated from the part before, so "I'll do it" still has something to refer to.
_CONTEXT_CHARS = 600
_CALLS_AT_ONCE = 8
# However much is said, the model stops at about 10 to 15 tasks and decisions. A part
# that returns this many has probably left some out, so its halves are read instead.
_FULL_LIST = 10
_SMALLEST_PART_CHARS = 2_000


def _too_busy(part: str, result: dict) -> bool:
    return len(result["action_items"]) + len(result["decisions"]) >= _FULL_LIST and len(part) >= 2 * _SMALLEST_PART_CHARS


def _extract_all(transcript: str, reference_date: date | None) -> dict:
    """Read a transcript in parts, and any part that was too busy for one list again in halves."""
    parts = split_into_parts(transcript, settings.extraction_part_chars)
    # The first part usually says when the meeting is; the others need that date.
    results: list[dict | None] = [_extract_part(parts[0], reference_date)] + [None] * (len(parts) - 1)
    said_date = results[0].get("meeting_date")
    if reference_date is None and said_date:
        try:
            reference_date = date.fromisoformat(said_date)
        except ValueError:
            pass

    def _read(i: int) -> dict:
        if i == 0:
            return _extract_part(parts[0], reference_date)
        before = parts[i - 1][-_CONTEXT_CHARS:].partition("\n")[2]
        return _extract_part(
            f"[Said just before, for context only. Extract nothing from these lines.]\n{before}\n"
            f"[The meeting continues. Extract from here on.]\n{parts[i]}", reference_date)

    with ThreadPoolExecutor(_CALLS_AT_ONCE) as pool:
        while True:
            waiting = [i for i, r in enumerate(results) if r is None]
            for i, result in zip(waiting, pool.map(_read, waiting)):
                results[i] = result
            if not any(_too_busy(p, r) for p, r in zip(parts, results)):
                break
            halved = []
            for part, result in zip(parts, results):
                if _too_busy(part, result):
                    halved += [(half, None) for half in split_into_parts(part, len(part) // 2 + 1)]
                else:
                    halved.append((part, result))
            parts, results = [p for p, _ in halved], [r for _, r in halved]

    said_date = said_date or next((r["meeting_date"] for r in results if r.get("meeting_date")), None)
    if len(results) == 1:
        return results[0]
    merged = {kind: [item for r in results for item in r[kind]] for kind in ("decisions", "action_items", "gaps")}
    return _drop_outdated({**merged, "meeting_date": said_date})


_PAIRS_SCHEMA = {
    "name": "pair_verdicts",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "verdicts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "pair": {"type": "integer"},
                        "verdict": {"type": "string", "enum": ["different", "repeated", "changed", "settled"]},
                    },
                    "required": ["pair", "verdict"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["verdicts"],
        "additionalProperties": False,
    },
}

_PAIRS_PROMPT = (
    "Notes were taken during one long meeting. Each pair below has two notes, A before B, that look alike. "
    "Give a verdict for every pair:\n"
    "- repeated: A and B are the same task, the same decision or the same risk, noted twice, perhaps in other "
    "words. Also when a task was noted a second time as a decision.\n"
    "- changed: B is a new version of A: the same task or decision with another date, amount, person or choice, so A "
    "no longer holds.\n"
    "- settled: A is a risk or open question, and B is the task or decision that deals with it.\n"
    "- different: anything else. Two steps of the same work are different ('write the report', 'follow up on the "
    "report'), and so is the same step for two different things ('call the Leeds shop', 'call the York shop'; 'nobody "
    "owns the budget', 'nobody owns the training'), or for two different people.\n"
    "When unsure, say different: noting something twice does less harm than losing it."
)

# Pairs less alike than this are never the same item.
_ALIKE = 0.55
_PAIRS_PER_ITEM = 4
_PAIRS_PER_CALL = 25


def _alike_pairs(items: list[tuple[str, dict]]) -> list[tuple[int, int]]:
    """Indexes of items similar enough to be worth asking about, most alike first."""
    # OpenAI embeddings have length 1, so the dot product is the cosine similarity.
    vectors = np.array(embed_texts([_item_text(item) for _, item in items]))
    alike = vectors @ vectors.T
    pairs = []
    for b in range(1, len(items)):
        for a in np.argsort(-alike[b, :b])[:_PAIRS_PER_ITEM]:
            if alike[b, a] >= _ALIKE:
                pairs.append((float(alike[b, a]), int(a), b))
    return [(a, b) for _, a, b in sorted(pairs, reverse=True)]


def _item_text(item: dict) -> str:
    return item.get("text") or item["description"]


def _judge_pairs(items: list[tuple[str, dict]], pairs: list[tuple[int, int]]) -> list[str]:
    names = {"gaps": "risk", "decisions": "decision", "action_items": "task"}

    def _describe(i: int) -> str:
        kind, item = items[i]
        details = [item.get("owner") or item.get("assignee"), item.get("due_phrase")]
        return f"({names[kind]}) " + " | ".join([_item_text(item), *filter(None, details)])

    def _call():
        response = client.chat.completions.create(
            model=settings.openai_extraction_model,
            messages=[
                {"role": "system", "content": _PAIRS_PROMPT},
                {"role": "user", "content": "\n\n".join(
                    f"Pair {n}\nA: {_describe(a)}\nB: {_describe(b)}" for n, (a, b) in enumerate(pairs, 1))},
            ],
            response_format={"type": "json_schema", "json_schema": _PAIRS_SCHEMA},
            timeout=60,
            **_sampling_kwargs(),
        )
        return {v["pair"]: v["verdict"] for v in json.loads(response.choices[0].message.content)["verdicts"]}

    verdicts = _call_with_retry(_call)
    return [verdicts.get(n, "different") for n in range(1, len(pairs) + 1)]


def _drop_outdated(merged: dict) -> dict:
    """
    Parts are read separately, so something said twice or changed later is in
    `merged` twice. Similar items are paired up here and the model says what
    each pair is. It can't reword or add anything, and if it fails, everything
    is kept: a repeated task is better than a lost one.
    """
    # Risks first, so that in a mixed pair the risk is always A. Within a kind, the order they were said in.
    items = [(kind, item) for kind in ("gaps", "decisions", "action_items") for item in merged[kind]]
    if len(items) < 2:
        return merged
    try:
        pairs = _alike_pairs(items)
        batches = [pairs[i:i + _PAIRS_PER_CALL] for i in range(0, len(pairs), _PAIRS_PER_CALL)]
        with ThreadPoolExecutor(_CALLS_AT_ONCE) as pool:
            verdicts = [v for found in pool.map(lambda batch: _judge_pairs(items, batch), batches) for v in found]
    except Exception as exc:
        logger.warning("Could not check a long meeting for repeated items, keeping all of them: %s", exc)
        return merged

    dropped: set[int] = set()
    for (a, b), verdict in zip(pairs, verdicts):
        if verdict == "different" or a in dropped or b in dropped:
            continue
        (kind_a, item_a), (kind_b, item_b) = items[a], items[b]
        # Across kinds: a risk can be settled, and a task also noted as a decision stays a task.
        if kind_a != kind_b and (verdict != "settled" if kind_a == "gaps" else verdict != "repeated"):
            continue
        if kind_a == kind_b and verdict == "settled":
            continue
        dropped.add(a)
        # The later one stays; it takes over what only the earlier one said. An old deadline is not taken over.
        if kind_a == kind_b:
            for field in ("owner", "assignee", "depends_on") + (("due_phrase", "due_date") if verdict == "repeated" else ()):
                if field in item_b and item_b[field] is None:
                    item_b[field] = item_a.get(field)
    kept: dict = {**merged, "decisions": [], "action_items": [], "gaps": []}
    for i, (kind, item) in enumerate(items):
        if i not in dropped:
            kept[kind].append(item)
    return kept


_RISKS_SCHEMA = {
    "name": "meeting_risks",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "dates": {"type": "array", "items": {"type": "string"}},
            "candidates": {
                "type": "array",
                "items": {
                    "type": "object",
                    # The order matters: the facts and the check are written before the verdict.
                    "properties": {
                        "facts": {"type": "string"},
                        "dealt_with_by": {"type": ["string", "null"]},
                        "still_open": {"type": "boolean"},
                        "description": {"type": "string"},
                        "risk_level": {"type": "string", "enum": ["low", "medium", "high"]},
                    },
                    "required": ["facts", "dealt_with_by", "still_open", "description", "risk_level"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["dates", "candidates"],
        "additionalProperties": False,
    },
}

_RISKS_PROMPT = (
    "You read a meeting transcript and find the problems the team walked past: things that will go wrong, or may, "
    "and that nobody in the meeting dealt with. They are often two facts said far apart that don't fit together.\n"
    "First fill in dates: every date or period in the transcript in order of time, each with what happens then. "
    "Include deadlines, events, when something expires or ends, when something is closed or unavailable, and when "
    "a person is away or leaves.\n"
    "Then fill in candidates, by checking each of these:\n"
    "1. Dates that clash: something expires, ends, closes or is unavailable before or while it is needed.\n"
    "2. People: someone is away or gone when their work or knowledge is needed, and nobody covers.\n"
    "3. Work that has to happen, or a question somebody asked, that nobody took on.\n"
    "4. A concern or disagreement that was raised and then dropped without an answer.\n"
    "5. A check or test that can't show what the team needs to know.\n"
    "For each candidate, facts quotes what was said; dealt_with_by quotes the later line where the meeting solved it, "
    "gave it to someone or decided it, or is null; still_open is false when such a line exists. A job that somebody "
    "took on is dealt with, even if it isn't finished yet, unless its date comes too late. description says in "
    "one or two plain sentences what will go wrong and why, with the names and dates. risk_level is high when it can "
    "stop the main goal or lose money or customers.\n"
    "Don't make up general worries, such as a tight schedule or a missing backup plan nobody needs. Return no "
    "candidates when there are none."
)


def _find_risks(transcript: str, reference_date: date | None) -> list[dict]:
    """
    Read the whole transcript once, only for risks. They are usually two facts from
    different places in the meeting, which reading in parts can't put together.
    """
    today = f"The meeting took place on {reference_date:%A, %Y-%m-%d}, unless it says otherwise.\n\n" if reference_date else ""

    def _call():
        response = client.chat.completions.create(
            model=settings.openai_risk_model,
            messages=[
                {"role": "system", "content": _RISKS_PROMPT},
                {"role": "user", "content": today + transcript},
            ],
            response_format={"type": "json_schema", "json_schema": _RISKS_SCHEMA},
            timeout=90,
            **_sampling_kwargs(),
        )
        return json.loads(response.choices[0].message.content)["candidates"]

    return [{"description": c["description"], "risk_level": c["risk_level"]}
            for c in _call_with_retry(_call) if c["still_open"]]


def extract_meeting_intelligence(transcript: str, reference_date: date | None = None) -> dict:
    with ThreadPoolExecutor(1) as pool:     # at the same time, so it adds little to the wait
        risks = pool.submit(_find_risks, transcript, reference_date)
        result = _extract_all(transcript, reference_date)
    try:
        result["gaps"] = risks.result()
    except Exception as exc:
        logger.warning("Could not read the meeting for risks, keeping those found along the way: %s", exc)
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
