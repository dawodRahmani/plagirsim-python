"""Split a document into ~N-sentence chunks, keeping char offsets into the original text.

The offsets let NestJS highlight a matched passage without re-deriving anything.

NOTE: this is a naive splitter (sentence enders + newlines). Good enough to wire the
service; replace with a Persian/Dari-aware splitter before real use. See PROGRESS.md.
"""

import re
from dataclasses import dataclass

# A "sentence" = run of non-terminator chars up to an optional terminator.
# Terminators: Latin . ! ?, Arabic question mark ؟, and newlines.
_SENTENCE_RE = re.compile(r"[^.!?؟\n]+[.!?؟\n]?", re.UNICODE)


@dataclass
class Chunk:
    text: str
    char_start: int
    char_end: int


def chunk_text(text: str, sentences_per_chunk: int = 3) -> list[Chunk]:
    if not text or not text.strip():
        return []

    sentences: list[tuple[int, int]] = []  # (start, end) offsets of non-empty sentences
    for m in _SENTENCE_RE.finditer(text):
        if m.group().strip():
            sentences.append((m.start(), m.end()))

    chunks: list[Chunk] = []
    step = max(1, sentences_per_chunk)
    for i in range(0, len(sentences), step):
        group = sentences[i : i + step]
        start = group[0][0]
        end = group[-1][1]
        chunk_str = text[start:end].strip()
        if chunk_str:
            chunks.append(Chunk(text=chunk_str, char_start=start, char_end=end))
    return chunks
