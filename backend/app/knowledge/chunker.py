"""Split parsed document text into overlapping chunks."""
from __future__ import annotations

import re

MAX_CHARS = 1400
OVERLAP = 180
MIN_CHUNK = 40


def chunk_text(text: str, section: str | None = None) -> list[dict]:
    if not text or not text.strip():
        return []
    parts = re.split(r"\n\s*\n", text)
    chunks: list[str] = []
    buf = ""

    def flush(current: str) -> None:
        stripped = current.strip()
        if len(stripped) >= MIN_CHUNK:
            chunks.append(stripped)

    for part in parts:
        part = part.strip()
        if not part:
            continue
        if len(part) > MAX_CHARS:
            # Very long paragraph: split on sentence boundaries.
            piece = ""
            for sentence in re.split(r"(?<=[.!?;])\s+", part):
                if len(piece) + len(sentence) + 1 > MAX_CHARS and piece:
                    flush(piece)
                    piece = sentence
                else:
                    piece = f"{piece} {sentence}".strip()
            part = piece or part[:MAX_CHARS]
        if len(buf) + len(part) + 2 > MAX_CHARS and buf:
            flush(buf)
            buf = buf[-OVERLAP:] + "\n\n" + part
        else:
            buf = f"{buf}\n\n{part}".strip()
    flush(buf)
    return [{"section": section, "text": c} for c in chunks]
