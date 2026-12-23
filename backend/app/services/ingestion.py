"""Split extracted document text into overlapping chunks for embedding."""

import re

# Tried in order: paragraph breaks, line breaks, sentence ends, then words.
_SEPARATORS = [r"\n\s*\n", r"\n", r"(?<=[.!?])\s+", r"\s+"]


def _split(text: str, size: int, level: int = 0) -> list[str]:
    """Break text into pieces no longer than `size`, at the coarsest boundary possible."""
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []

    if level >= len(_SEPARATORS):
        # No boundary left (e.g. one very long token): hard cut.
        return [text[i:i + size] for i in range(0, len(text), size)]

    pieces: list[str] = []
    for part in re.split(_SEPARATORS[level], text):
        pieces.extend(_split(part, size, level + 1))
    return pieces


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 150) -> list[str]:
    """Return chunks of at most `chunk_size` characters.

    Consecutive chunks share roughly `overlap` characters so that a sentence
    cut at a chunk border is still retrievable in full from one of them.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if not 0 <= overlap < chunk_size - 1:
        raise ValueError("overlap must be >= 0 and smaller than chunk_size")

    # -1 leaves room for the space that joins the overlap to the next piece.
    pieces = _split(text, chunk_size - overlap - 1)

    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + 1 + len(piece) > chunk_size:
            chunks.append(current)
            tail = current[-overlap:] if overlap else ""
            # Start the overlap on a word boundary.
            if tail and " " in tail:
                tail = tail.split(" ", 1)[1]
            current = f"{tail} {piece}".strip() if tail else piece
        else:
            current = f"{current} {piece}".strip() if current else piece
    if current:
        chunks.append(current)
    return chunks
