import logging
from collections.abc import Callable

from sqlalchemy import text

from app.config import get_settings
from app.db import get_engine
from app.embeddings import embed_passages, to_sql_vector

logger = logging.getLogger("app.embed")


def embed_pending_chunks(progress: Callable[[int, int], None] | None = None) -> int:
    """Embeds every chunk that has no embedding yet; `progress(done, total)` is called after each batch."""
    batch_size = get_settings().embedding_batch_size
    engine = get_engine()
    with engine.connect() as connection:
        pending = connection.execute(
            text("SELECT Id, SectionPath, Content FROM dbo.Chunks WHERE Embedding IS NULL ORDER BY Id")
        ).all()
    logger.info("%d chunks to embed", len(pending))
    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        vectors = embed_passages([f"{row.SectionPath or ''}\n\n{row.Content}".strip() for row in batch])
        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE dbo.Chunks SET Embedding = CAST(CAST(:vector AS NVARCHAR(MAX)) AS VECTOR(1024)) "
                    "WHERE Id = :id"
                ),
                [{"id": row.Id, "vector": to_sql_vector(vector)} for row, vector in zip(batch, vectors, strict=True)],
            )
        logger.info("%d/%d", start + len(batch), len(pending))
        if progress:
            progress(start + len(batch), len(pending))
    return len(pending)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    embed_pending_chunks()
