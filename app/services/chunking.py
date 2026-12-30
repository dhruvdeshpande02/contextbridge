import math

import tiktoken

from app.core.config import settings

ENCODING = tiktoken.get_encoding("cl100k_base")


def chunk_text(text: str, chunk_tokens: int | None = None, overlap_tokens: int | None = None) -> list[str]:
    """Split text into token windows of `chunk_tokens`, each overlapping the
    previous one by `overlap_tokens`. Defaults come from settings."""
    size = chunk_tokens if chunk_tokens is not None else settings.chunk_tokens
    overlap = overlap_tokens if overlap_tokens is not None else settings.chunk_overlap_tokens
    if size <= 0 or not 0 <= overlap < size:
        raise ValueError(f"Invalid chunking params: chunk_tokens={size}, overlap_tokens={overlap}")

    tokens = ENCODING.encode(text)
    if not tokens:
        return []
    chunks = []
    start = 0
    while start < len(tokens):
        chunks.append(ENCODING.decode(tokens[start:start + size]))
        start += size - overlap
    return chunks


def split_into_parts(text: str, max_chars: int) -> list[str]:
    """Split a transcript between lines into parts of similar size, each at most
    about `max_chars`. Text that fits comes back whole. Nothing overlaps or is lost."""
    if len(text) <= max_chars:
        return [text]
    target = math.ceil(len(text) / math.ceil(len(text) / max_chars))
    pieces = []
    for line in text.splitlines(keepends=True):
        while len(line) > target:           # a pasted wall of text: break it between words
            cut = line.rfind(" ", 1, target) + 1 or target
            pieces.append(line[:cut])
            line = line[cut:]
        pieces.append(line)
    parts, current, done = [], "", 0
    for piece in pieces:
        # Close a part at the line end nearest to where it should end. Counting from the
        # start of the text keeps rounding from piling up into a tiny last part.
        if current and done + len(piece) / 2 > target * (len(parts) + 1):
            parts.append(current)
            current = ""
        current += piece
        done += len(piece)
    return parts + [current]
