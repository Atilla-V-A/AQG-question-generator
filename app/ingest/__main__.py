import argparse
import hashlib
import logging
import sys
from pathlib import Path

from pypdf import PdfReader
from tokenizers import Tokenizer

from app.config import get_settings
from app.db import get_engine
from app.ingest.chunker import SectionChunker
from app.ingest.pdf_loader import BookPdfLoader, PdfTextError
from app.ingest.repository import DuplicateDocumentError, save_document
from app.ingest.slides_loader import chunk_slides, deck_name, read_slides

logger = logging.getLogger("app.ingest")


def page_range(value: str) -> tuple[int, int]:
    first, separator, last = value.partition("-")
    try:
        return int(first), int(last if separator else first)
    except ValueError:
        raise argparse.ArgumentTypeError("use FIRST-LAST, for example 16-478") from None


def expand(paths: list[Path]) -> list[Path]:
    """Expands wildcards such as slides\\*.pdf, which Windows shells pass on as they are (macOS and Linux shells
    expand them before Python sees them). A pattern that matches nothing stays, so it is reported as not found."""
    expanded = []
    for path in paths:
        matches = sorted(path.parent.glob(path.name)) if any(c in path.name for c in "*?[") else []
        expanded.extend(matches or [path])
    return expanded


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.ingest", description="Load a PDF book or lecture slides into the database.")
    parser.add_argument("pdf", type=Path, nargs="+", help="one book, or several slide decks with --slides")
    parser.add_argument("--slides", action="store_true", help="the PDFs are lecture slides")
    parser.add_argument("--pages", type=page_range, default=(None, None), help="PDF page range, e.g. 16-478")
    parser.add_argument("--title", help="defaults to the PDF's own title")
    parser.add_argument("--dry-run", action="store_true", help="chunk the book without saving it")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    args.pdf = expand(args.pdf)
    missing = [str(pdf) for pdf in args.pdf if not pdf.is_file()]
    if missing:
        parser.error(f"file not found: {', '.join(missing)}")
    if args.slides:
        return load_slides(args.pdf, args.dry_run)
    if len(args.pdf) > 1:
        parser.error("give one book at a time (several PDFs only with --slides)")
    args.pdf = args.pdf[0]

    settings = get_settings()
    try:
        loader = BookPdfLoader(args.pdf, *args.pages)
        sections = loader.load()
        chunker = SectionChunker(
            Tokenizer.from_pretrained(settings.tokenizer_name),
            settings.chunk_max_tokens,
            settings.chunk_overlap_tokens,
        )
        chunks = chunker.split(sections)
        logger.info("%d sections, %d chunks, %d tokens", len(sections), len(chunks), sum(c.token_count for c in chunks))
        if args.dry_run:
            return 0
        document_id = save_document(
            get_engine(),
            title=args.title or loader.title,
            file_name=args.pdf.name,
            file_hash=hashlib.sha256(args.pdf.read_bytes()).hexdigest(),
            page_count=loader.page_count,
            chunks=chunks,
        )
    except (PdfTextError, DuplicateDocumentError, ValueError) as error:
        logger.error("%s", error)
        return 1
    logger.info("Saved document %d with %d chunks", document_id, len(chunks))
    return 0


def load_slides(paths: list[Path], dry_run: bool) -> int:
    """Each deck becomes one document of kind 'slides'; a deck already stored is skipped."""
    tokenizer = Tokenizer.from_pretrained(get_settings().tokenizer_name)
    failed = 0
    for path in paths:
        deck = deck_name(path)
        slides = read_slides(path)
        chunks = chunk_slides(slides, deck, tokenizer)
        logger.info("%s: %d slides with text, %d chunks, %d tokens", deck, len(slides), len(chunks),
                    sum(c.token_count for c in chunks))
        if dry_run:
            for chunk in chunks:
                logger.info("  slides %d-%d  %d tokens  %s", chunk.page_start, chunk.page_end, chunk.token_count,
                            chunk.section_path)
            continue
        try:
            document_id = save_document(
                get_engine(), title=f"Lecture slides: {deck}", file_name=path.name,
                file_hash=hashlib.sha256(path.read_bytes()).hexdigest(), page_count=len(PdfReader(path).pages),
                chunks=chunks, kind="slides")
        except DuplicateDocumentError as error:
            logger.warning("%s: %s", deck, error)
            failed += 1
            continue
        logger.info("Saved %s as document %d", deck, document_id)
    return 1 if failed == len(paths) and not dry_run else 0


if __name__ == "__main__":
    sys.exit(main())
