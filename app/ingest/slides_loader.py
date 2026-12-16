"""Lecture slides: each slide's text is cleaned and whole slides are grouped into chunks.

Slides differ from the book: no bookmarks, bullet lists instead of sentences, a footer on every
slide, and lines that wrap mid-sentence. A chunk never splits a slide, so its page range is the
exact slides it came from.
"""
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from tokenizers import Tokenizer

from app.ingest.chunker import Chunk

# Bullet glyphs that PowerPoint exports as private-use or symbol characters.
BULLETS = re.compile(r"^(?:[•▪◦‣●○■□➢➤►▶✓✔\-–—*]|[]|o(?=\s))\s*")
FOOTER = re.compile(r"©|creative commons|distributed under", re.IGNORECASE)
MIN_WORDS = 5  # title-only and picture-only slides carry nothing to ask about


@dataclass(frozen=True)
class Slide:
    number: int
    title: str | None
    text: str


def deck_name(path: Path) -> str:
    """'05_1_QualityAttributes_Availability.pdf' -> '05_1 QualityAttributes Availability'."""
    stem = re.sub(r"\s*\(\d+\)$", "", path.stem)  # a browser's " (1)" download suffix
    number = re.match(r"^(\d+(?:_\d+)?)_?(.*)$", stem)
    return f"{number[1]} {number[2].replace('_', ' ')}".strip() if number else stem.replace("_", " ")


def _items(raw: str) -> list[str]:
    """The slide's lines as items: bullets start a new item, wrapped lines are joined back."""
    items: list[str] = []
    for line in (line.strip() for line in raw.splitlines()):
        if not line or FOOTER.search(line) or line.isdigit():
            continue
        bullet = BULLETS.match(line)
        text = line[bullet.end():].strip() if bullet else line
        if not text:
            continue
        # a wrapped line, or the rest of a "Label:" line, starts in lower case or follows a dangling word
        continues = (items and not bullet
                     and (text[0].islower() or items[-1].endswith((",", "-", "(", " and", " or", " of", " the"))))
        if continues:
            items[-1] = f"{items[-1]} {text}"
        else:
            items.append(f"• {text}" if bullet else text)
    return items


def read_slides(path: Path) -> list[Slide]:
    slides, title = [], None
    for number, page in enumerate(PdfReader(path).pages, start=1):
        items = _items(page.extract_text() or "")
        if sum(len(item.split()) for item in items) < MIN_WORDS:
            continue
        # a short first line that is not a bullet is the slide's title; untitled slides continue the last one
        if items and not items[0].startswith("•") and len(items[0].split()) <= 10:
            if items[0].rstrip(":") == title and len(items) > 1:
                items = items[1:]  # the same title as the slide before adds nothing
            else:
                title = items[0].rstrip(":")
        # one item per block: the evidence splitter then treats each slide line as a sentence
        slides.append(Slide(number, title, "\n\n".join(items)))
    return slides


def chunk_slides(slides: list[Slide], deck: str, tokenizer: Tokenizer, max_tokens: int = 350,
                 overlap_tokens: int = 120) -> list[Chunk]:
    """Groups consecutive whole slides into chunks of at most max_tokens (a longer slide stays alone).
    The last slide of a chunk starts the next one too when it is short, so a topic is not cut in half."""
    def count(group: list[Slide]) -> int:
        return len(tokenizer.encode("\n\n".join(s.text for s in group), add_special_tokens=False).ids)

    groups: list[list[Slide]] = []
    current: list[Slide] = []
    for slide in slides:
        if current and count([*current, slide]) > max_tokens:
            groups.append(current)
            carry = current[-1] if len(current) > 1 and count([current[-1]]) <= overlap_tokens else None
            current = [carry] if carry and count([carry, slide]) <= max_tokens else []
        current.append(slide)
    if current:
        groups.append(current)
    chunks = []
    for group in groups:
        content = "\n\n".join(slide.text for slide in group)
        title = group[0].title
        chunks.append(Chunk(index=len(chunks),
                            section_path=" > ".join(part for part in ("Lecture slides", deck, title) if part),
                            page_start=group[0].number, page_end=group[-1].number,
                            content=content, token_count=count(group)))
    return chunks
