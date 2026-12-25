"""The documents that questions can be written from, with the ids that choose them.

    uv run python -m app.sources

Generation takes either a kind ("book" or "slides") or a list of these ids; with neither it uses every document.
"""
import sys

from sqlalchemy import Engine, text

from app.db import get_engine

SOURCES_SQL = text("""
SELECT d.Id, d.Kind, d.Title, COUNT(c.Id) AS Chunks,
       SUM(CASE WHEN c.Embedding IS NULL THEN 0 ELSE 1 END) AS Embedded
FROM dbo.Documents d LEFT JOIN dbo.Chunks c ON c.DocumentId = d.Id
GROUP BY d.Id, d.Kind, d.Title
ORDER BY d.Kind, d.Title, d.Id  -- decks by their lecture number ("Lecture slides: 02 ...", "Lecture slides: 03_1 ...")
""")


def list_sources(engine: Engine) -> list[dict]:
    """Every document: id, kind, title, its chunks and how many of them are embedded (only those are searched)."""
    with engine.connect() as connection:
        rows = connection.execute(SOURCES_SQL).all()
    return [{"id": row.Id, "kind": row.Kind, "title": row.Title, "chunks": row.Chunks, "embedded": row.Embedded or 0}
            for row in rows]


def unknown_documents(engine: Engine, ids: list[int]) -> list[int]:
    """The ids that are not documents in the database."""
    known = {source["id"] for source in list_sources(engine)}
    return sorted(set(ids) - known)


def main() -> int:
    sources = list_sources(get_engine())
    if not sources:
        print("No documents yet. Load them with `python -m app.ingest`.", file=sys.stderr)
        return 1
    print(f"{'id':>3}  {'kind':<6}  {'chunks':>6}  title")
    for source in sources:
        waiting = source["chunks"] - source["embedded"]
        note = f"   ({waiting} not embedded yet: run `python -m app.embed`)" if waiting else ""
        print(f"{source['id']:>3}  {source['kind']:<6}  {source['chunks']:>6}  {source['title']}{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
