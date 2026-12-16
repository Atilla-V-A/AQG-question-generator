from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from tokenizers import Tokenizer

# Ends of sentence-final lines, ends of sentences, lines, words, characters.
SEPARATORS = [r"(?<=[.!?:])\s*\n", r"(?<=[.!?])\s+", r"\n", r"\s+", ""]


@dataclass(frozen=True)
class Chunk:
    index: int
    section_path: str | None
    page_start: int
    page_end: int
    content: str
    token_count: int


class SectionChunker:
    def __init__(self, tokenizer: Tokenizer, max_tokens: int, overlap_tokens: int):
        self.tokenizer = tokenizer
        self.splitter = RecursiveCharacterTextSplitter(
            separators=SEPARATORS,
            is_separator_regex=True,
            keep_separator="end",
            chunk_size=max_tokens,
            chunk_overlap=overlap_tokens,
            length_function=self.count_tokens,
        )

    def count_tokens(self, text: str) -> int:
        return len(self.tokenizer.encode(text, add_special_tokens=False).ids)

    def split(self, sections: Iterable[Document]) -> list[Chunk]:
        chunks: list[Chunk] = []
        for section in sections:
            page_starts = section.metadata["page_starts"]
            offsets = [offset for offset, _ in page_starts]

            def page_at(position: int) -> int:
                return page_starts[bisect_right(offsets, position) - 1][1]

            # add_start_index miscounts when lengths are in tokens, so positions are located here.
            search_from = 0
            for content in self.splitter.split_text(section.page_content):
                start = section.page_content.index(content, search_from)
                search_from = start + 1
                chunks.append(
                    Chunk(
                        index=len(chunks),
                        section_path=section.metadata["section_path"],
                        page_start=page_at(start),
                        page_end=page_at(start + len(content) - 1),
                        content=content,
                        token_count=self.count_tokens(content),
                    )
                )
        return chunks
