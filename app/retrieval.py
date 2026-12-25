import argparse

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from sqlalchemy import text

from app.db import get_engine
from app.embeddings import embed_query, to_sql_vector

# Reading lists, checklists and the book's own exercises are poor sources for new questions.
SEARCH_SQL = text("""
WITH Scored AS (
    SELECT c.Id, c.DocumentId, c.SectionPath, c.PageStart, c.PageEnd, c.Content, d.Kind,
           VECTOR_DISTANCE('cosine', c.Embedding, CAST(CAST(:vector AS NVARCHAR(MAX)) AS VECTOR(1024))) AS Distance
    FROM dbo.Chunks c JOIN dbo.Documents d ON d.Id = c.DocumentId
    WHERE c.Embedding IS NOT NULL
      AND (:kind IS NULL OR d.Kind = :kind)  -- 'book' or 'slides'; NULL searches both
      AND (:documents IS NULL OR c.DocumentId IN (SELECT CAST(value AS INT) FROM STRING_SPLIT(:documents, ',')))
      AND (SectionPath IS NULL
           OR (SectionPath NOT LIKE '%For Further Reading' AND SectionPath NOT LIKE '%Discussion Questions'
               AND SectionPath NOT LIKE '%Questionnaire%'))
)
SELECT TOP (:k) * FROM Scored ORDER BY Distance
""")


class ChunkRetriever(BaseRetriever):
    k: int = 5
    kind: str | None = None  # only the book or only the slides; None searches both
    documents: list[int] | None = None  # only these documents (ids from `python -m app.sources`); None: all

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        documents = ",".join(str(int(document)) for document in self.documents) if self.documents else None
        with get_engine().connect() as connection:
            rows = connection.execute(SEARCH_SQL, {"vector": to_sql_vector(embed_query(query)), "k": self.k,
                                                   "kind": self.kind, "documents": documents}).all()
        return [
            Document(
                page_content=row.Content,
                metadata={
                    "chunk_id": row.Id,
                    "document_id": row.DocumentId,
                    "kind": row.Kind,
                    "section_path": row.SectionPath,
                    "page_start": row.PageStart,
                    "page_end": row.PageEnd,
                    "similarity": 1 - row.Distance,
                },
            )
            for row in rows
        ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m app.retrieval", description="Search the book and slides by meaning.")
    parser.add_argument("query")
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument("--source", choices=["book", "slides"], help="search only one kind of document")
    parser.add_argument("--documents", type=int, nargs="+", metavar="ID", help="search only these documents")
    args = parser.parse_args()
    for document in ChunkRetriever(k=args.k, kind=args.source, documents=args.documents).invoke(args.query):
        meta = document.metadata
        print(f"{meta['similarity']:.3f}  p{meta['page_start']}-{meta['page_end']}  {meta['section_path']}")
