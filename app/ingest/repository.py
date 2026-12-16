from dataclasses import asdict

from sqlalchemy import Engine, text

from app.ingest.chunker import Chunk


class DuplicateDocumentError(Exception):
    """This file is already in the database."""


def save_document(
    engine: Engine, *, title: str, file_name: str, file_hash: str, page_count: int, chunks: list[Chunk],
    kind: str = "book",
) -> int:
    with engine.begin() as connection:
        existing = connection.execute(
            text("SELECT Id FROM dbo.Documents WHERE FileHash = :hash"), {"hash": file_hash}
        ).scalar()
        if existing is not None:
            raise DuplicateDocumentError(f"This file is already stored as document {existing}.")
        document_id = connection.execute(
            text(
                "INSERT INTO dbo.Documents (Title, FileName, FileHash, PageCount, Kind) "
                "OUTPUT INSERTED.Id VALUES (:title, :file_name, :file_hash, :page_count, :kind)"
            ),
            {"title": title, "file_name": file_name, "file_hash": file_hash, "page_count": page_count, "kind": kind},
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO dbo.Chunks "
                "(DocumentId, ChunkIndex, SectionPath, PageStart, PageEnd, Content, TokenCount) "
                "VALUES (:document_id, :index, :section_path, :page_start, :page_end, :content, :token_count)"
            ),
            [{"document_id": document_id, **asdict(chunk)} for chunk in chunks],
        )
    return document_id
