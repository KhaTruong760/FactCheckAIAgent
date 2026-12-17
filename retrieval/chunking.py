"""Split page text into overlapping, sentence-aligned chunks.

A chunk is a character span (start, end) into the page text, so chunk.text is
always an exact substring of Evidence.text. That matters downstream: the critic
quotes from what it's shown and ground_check fuzzy-matches the quote against the
full page, so a chunk that normalized or rewrapped text could fail a true quote.
"""
import re

CHUNK_CHARS = 600     # target size; a few sentences, small enough for a precise hit
OVERLAP_SENTENCES = 1  # repeat the last sentence so a fact split across a boundary is still whole somewhere

# a sentence ends at . ! ? followed by space and something that can start a sentence,
# or at a blank line (paragraph break)
_SENTENCE_END = re.compile(r"([.!?][\"')\]]?)\s+(?=[A-Z0-9\"'(\[])|\n\s*\n")
# a full stop that ends one of these is not a sentence end: initialisms (U.S., e.g.),
# name initials (John F. Kennedy), titles (Dr. Smith) and names (Marbury v. Madison, Warner Bros.)
_ABBREVIATION = re.compile(r"(?:\b(?:[A-Za-z]\.){2,}|\b[A-Z]\.|\b(?:Mr|Mrs|Ms|Dr|Prof|St|Jr|Sr|vs|v|Bros)\.)$")


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """(start, end) of each sentence, whitespace trimmed."""
    spans, start = [], 0
    for m in _SENTENCE_END.finditer(text):
        if m.group(1) == "." and _ABBREVIATION.search(text, start, m.end(1)):
            continue
        end = m.end(1) if m.group(1) else m.start()  # keep the full stop (and closing quote) in the sentence
        spans.append((start, end))
        start = m.end()
    spans.append((start, len(text)))
    return [_trim(text, s, e) for s, e in spans if text[s:e].strip()]


def chunk_spans(text: str, size: int = CHUNK_CHARS, overlap: int = OVERLAP_SENTENCES) -> list[tuple[int, int]]:
    """Greedily pack sentences into spans of about `size` chars; each span starts
    `overlap` sentences before the previous one ended."""
    sentences = [piece for s, e in sentence_spans(text) for piece in _split_long(text, s, e, size)]
    spans, i = [], 0
    while i < len(sentences):
        j = i + 1  # always take at least one sentence
        while j < len(sentences) and sentences[j][1] - sentences[i][0] <= size:
            j += 1
        spans.append((sentences[i][0], sentences[j - 1][1]))
        if j == len(sentences):
            break
        i = max(j - overlap, i + 1)  # move forward even when one sentence filled the chunk
    return spans


def _split_long(text: str, start: int, end: int, size: int) -> list[tuple[int, int]]:
    """Cut a sentence longer than `size` at whitespace (tables and lists often have no full stops)."""
    pieces = []
    while end - start > size:
        cut = text.rfind(" ", start, start + size)
        if cut <= start:
            cut = start + size
        pieces.append(_trim(text, start, cut))
        start = cut
    pieces.append(_trim(text, start, end))
    return [p for p in pieces if p[1] > p[0]]


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end
