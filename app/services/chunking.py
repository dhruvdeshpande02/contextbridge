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
