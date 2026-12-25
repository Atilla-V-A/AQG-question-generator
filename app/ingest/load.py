"""Reading one PDF into chunks and saving it as a document. Used by `python -m app.ingest` and by the upload on the
review page (POST /sources)."""
import hashlib
from functools import lru_cache
from pathlib import Path

from pypdf import PdfReader
from sqlalchemy import text
from tokenizers import Tokenizer

from app.config import get_settings
from app.db import get_engine
from app.ingest.chunker import Chunk, SectionChunker
from app.ingest.pdf_loader import BookPdfLoader, PdfTextError
from app.ingest.repository import save_document
from app.ingest.slides_loader import Slide, chunk_slides, deck_name, read_slides


@lru_cache
def tokenizer() -> Tokenizer:
    """Downloaded from Hugging Face on first use, then cached."""
    return Tokenizer.from_pretrained(get_settings().tokenizer_name)


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stored_as(digest: str) -> int | None:
    """The id of the document that already holds this file, if any."""
    with get_engine().connect() as connection:
        return connection.execute(text("SELECT Id FROM dbo.Documents WHERE FileHash = :hash"), {"hash": digest}).scalar()


def book_chunks(path: Path, first_page: int | None = None, last_page: int | None = None,
                ) -> tuple[BookPdfLoader, int, list[Chunk]]:
    """The book's loader, its number of sections and its chunks."""
    settings = get_settings()
    loader = BookPdfLoader(path, first_page, last_page)
    sections = loader.load()
    chunks = SectionChunker(tokenizer(), settings.chunk_max_tokens, settings.chunk_overlap_tokens).split(sections)
    return loader, len(sections), chunks


def save_book(path: Path, first_page: int | None = None, last_page: int | None = None,
              title: str | None = None) -> tuple[int, int]:
    """Saves a book; returns its document id and number of chunks."""
    loader, _, chunks = book_chunks(path, first_page, last_page)
    document_id = save_document(get_engine(), title=title or loader.title, file_name=path.name,
                                file_hash=file_hash(path), page_count=loader.page_count, chunks=chunks)
    return document_id, len(chunks)


def deck_chunks(path: Path) -> tuple[str, list[Slide], list[Chunk]]:
    """The deck's name ("10_1 Applied Patterns"), its slides with text and its chunks."""
    deck = deck_name(path)
    slides = read_slides(path)
    return deck, slides, chunk_slides(slides, deck, tokenizer())


def save_deck(path: Path) -> tuple[int, int]:
    """Saves one slide deck; returns its document id and number of chunks."""
    deck, _, chunks = deck_chunks(path)
    if not chunks:
        raise PdfTextError("No slide with enough text; the PDF is probably scanned and needs OCR.")
    document_id = save_document(get_engine(), title=f"Lecture slides: {deck}", file_name=path.name,
                                file_hash=file_hash(path), page_count=len(PdfReader(path).pages), chunks=chunks,
                                kind="slides")
    return document_id, len(chunks)
