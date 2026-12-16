import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from langchain_core.document_loaders import BaseLoader
from langchain_core.documents import Document
from pypdf import PdfReader
from pypdf.generic import DecodedStreamObject, NameObject

# Glyph codes that a font's ToUnicode map wrongly sends to U+0000, per font family.
LIGATURES_BY_FONT_FAMILY = {
    "Bookerly": {0x0140: "ff", 0x0141: "fi", 0x0142: "fl", 0x0143: "ffi", 0x0144: "ffl"},
}


class PdfTextError(Exception):
    """The PDF's text cannot be extracted reliably."""


@dataclass(frozen=True)
class Bookmark:
    path: tuple[str, ...]
    page: int


class BookPdfLoader(BaseLoader):
    """Yields one Document per bookmarked section of a PDF page range."""

    def __init__(self, path: Path, first_page: int | None = None, last_page: int | None = None):
        self.path = path
        self.reader = PdfReader(path)
        self.page_count = len(self.reader.pages)
        self.first_page = first_page or 1
        self.last_page = last_page or self.page_count
        if not 1 <= self.first_page <= self.last_page <= self.page_count:
            raise ValueError(f"Page range must lie within 1-{self.page_count}.")
        self.title = str((self.reader.metadata or {}).get("/Title") or path.stem)

    def lazy_load(self) -> Iterator[Document]:
        self._repair_ligatures()
        text, page_starts = self._read_pages()
        boundaries = self._section_boundaries(text, page_starts)
        ends = [start for start, _ in boundaries[1:]] + [len(text)]
        for (start, path), end in zip(boundaries, ends):
            if not text[start:end].strip():
                continue
            yield Document(
                page_content=text[start:end],
                metadata={
                    "source": self.path.name,
                    "section_path": " > ".join(path) or None,
                    "page_starts": [(offset - start, page) for offset, page in page_starts if offset < end],
                },
            )

    def _repair_ligatures(self) -> None:
        for page in self.reader.pages[self.first_page - 1 : self.last_page]:
            fonts = (page.get("/Resources") or {}).get("/Font") or {}
            for font in (reference.get_object() for reference in fonts.values()):
                family = str(font.get("/BaseFont", "")).lstrip("/").split("+")[-1].split("-")[0]
                ligatures = LIGATURES_BY_FONT_FAMILY.get(family)
                if not ligatures or "/ToUnicode" not in font:
                    continue

                def restore(match: re.Match[str]) -> str:
                    letters = ligatures.get(int(match.group(1), 16))
                    if letters is None:
                        return match.group(0)
                    return f"<{match.group(1)}> <{letters.encode('utf-16-be').hex()}>"

                cmap = font["/ToUnicode"].get_object().get_data().decode("latin-1")
                stream = DecodedStreamObject()
                stream.set_data(re.sub(r"<([0-9A-Fa-f]{4})>\s*<0000>", restore, cmap).encode("latin-1"))
                font[NameObject("/ToUnicode")] = stream

    def _read_pages(self) -> tuple[str, list[tuple[int, int]]]:
        parts: list[str] = []
        page_starts: list[tuple[int, int]] = []
        length = 0
        for number in range(self.first_page, self.last_page + 1):
            content = self.reader.pages[number - 1].extract_text().strip()
            if re.search("[\x00�￾￿]", content):
                raise PdfTextError(
                    f"Page {number} has characters its font does not map to text. "
                    "Add the font's glyph codes to LIGATURES_BY_FONT_FAMILY."
                )
            page_starts.append((length, number))
            parts.append(content + "\n")
            length += len(content) + 1
        text = "".join(parts)
        if not text.strip():
            raise PdfTextError("No text found in the page range; the PDF is probably scanned and needs OCR.")
        return text, page_starts

    def _section_boundaries(self, text: str, page_starts: list[tuple[int, int]]) -> list[tuple[int, tuple[str, ...]]]:
        offset_of_page = {page: offset for offset, page in page_starts}
        boundaries: list[tuple[int, tuple[str, ...]]] = [(0, ())]
        for bookmark in self._bookmarks():
            if bookmark.page > self.last_page:
                continue
            if bookmark.page < self.first_page:
                boundaries = [(0, bookmark.path)]
                continue
            page_start = offset_of_page[bookmark.page]
            page_end = offset_of_page.get(bookmark.page + 1, len(text))
            heading = r"\s+".join(re.escape(word) for word in bookmark.path[-1].split())
            match = re.compile(rf"^\s*{heading}", re.MULTILINE | re.IGNORECASE).search(text, page_start, page_end)
            start = max(match.start() if match else page_start, boundaries[-1][0])
            boundaries.append((start, bookmark.path))
        return boundaries

    def _bookmarks(self) -> list[Bookmark]:
        bookmarks: list[Bookmark] = []

        def walk(items: list, parents: tuple[str, ...]) -> None:
            path = parents
            for item in items:
                if isinstance(item, list):
                    walk(item, path)
                    continue
                path = (*parents, " ".join(item.title.split()))
                page = self.reader.get_destination_page_number(item)
                if page is not None and page >= 0:
                    bookmarks.append(Bookmark(path, page + 1))

        walk(self.reader.outline, ())
        # The PDF lists front matter out of page order; sorting is stable, so nesting order is kept.
        return sorted(bookmarks, key=lambda bookmark: bookmark.page)
