"""The separate store of reviewed questions (review.ReviewedQuestions), kept in step with every decision."""
from collections.abc import Callable

from sqlalchemy import Engine, text

from app.embeddings import embed_passages, embed_query, to_sql_vector
from app.review_export import REASONS

QUESTION_SQL = text("""
SELECT Id, Topic, QuestionType, QuestionText, Options, Answer, Evidence, ReviewStatus, RejectReason,
       ReviewComment, ReviewCommentEn, CheckNotes, ReviewedAt, ReviewedBy
FROM dbo.Questions WHERE Id = :id
""")
DELETE_SQL = text("DELETE FROM review.ReviewedQuestions WHERE QuestionId = :id")
INSERT_SQL = text("""
INSERT INTO review.ReviewedQuestions (QuestionId, Topic, QuestionType, QuestionText, Options, Answer, Evidence,
    Decision, RejectReason, ReviewComment, ReviewCommentEn, CheckNotes, ReviewedAt, ReviewedBy, Embedding)
VALUES (:id, :topic, :type, :question, :options, :answer, :evidence, :decision, :reason, :comment, :comment_en, :notes,
    :reviewed_at, :reviewed_by, CAST(CAST(:vector AS NVARCHAR(MAX)) AS VECTOR(1024)))
""")


REJECTED_SQL = text("""
SELECT TOP (:k) QuestionText, RejectReason, ReviewComment, ReviewCommentEn,
       VECTOR_DISTANCE('cosine', Embedding, CAST(CAST(:vector AS NVARCHAR(MAX)) AS VECTOR(1024))) AS Distance
FROM review.ReviewedQuestions
WHERE Decision = 'rejected' AND Embedding IS NOT NULL
ORDER BY Distance
""")


def rejected_examples(engine: Engine, topic: str, k: int = 3, max_distance: float = 0.6,
                      translate: Callable[[str], str] = lambda comment: comment) -> list[str]:
    """Rejected questions similar to the topic, with the reviewer's reason, for the generator to avoid.
    `translate` turns a reviewer's comment into English (reviewers may write in Turkish)."""
    with engine.connect() as connection:
        rows = connection.execute(REJECTED_SQL, {"k": k, "vector": to_sql_vector(embed_query(topic))}).all()
    return [f'"{row.QuestionText}" was rejected: {REASONS.get(row.RejectReason, row.RejectReason)}'
            + (f" (reviewer: {row.ReviewCommentEn or translate(row.ReviewComment)})" if row.ReviewComment else "")
            for row in rows if row.Distance <= max_distance]


def store_review(engine: Engine, question_id: int) -> None:
    """Copies the question's latest decision into the review store, or removes it when it is pending again."""
    with engine.connect() as connection:
        q = connection.execute(QUESTION_SQL, {"id": question_id}).one_or_none()
    values = None
    if q is not None and q.ReviewStatus in ("approved", "rejected"):
        # the embedding lets the generator find similar reviewed questions later
        [vector] = embed_passages([f"{q.QuestionText}\n{q.Answer}"])
        values = {"id": q.Id, "topic": q.Topic, "type": q.QuestionType, "question": q.QuestionText,
                  "options": q.Options, "answer": q.Answer, "evidence": q.Evidence, "decision": q.ReviewStatus,
                  "reason": q.RejectReason, "comment": q.ReviewComment, "comment_en": q.ReviewCommentEn, "notes": q.CheckNotes,
                  "reviewed_at": q.ReviewedAt, "reviewed_by": q.ReviewedBy, "vector": to_sql_vector(vector)}
    with engine.begin() as connection:  # replace the old copy in one transaction
        connection.execute(DELETE_SQL, {"id": question_id})
        if values:
            connection.execute(INSERT_SQL, values)
