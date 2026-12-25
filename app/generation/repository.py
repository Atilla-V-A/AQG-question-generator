import json

from sqlalchemy import Engine, text

from app.generation.checks import normalize
from app.generation.schemas import GeneratedQuestion

# ReviewStatus is left out on purpose: SQL Server sets it to 'pending'.
INSERT_SQL = text("""
INSERT INTO dbo.Questions (ChunkId, TemplateId, QuestionType, QuestionText, Answer, Options, Explanation,
    Difficulty, BloomLevel, Source, GroundednessScore, ModelName, Evidence, CheckNotes, Topic, RevisionOf)
OUTPUT INSERTED.Id
VALUES (:chunk_id, :template_id, :question_type, :question, :answer, :options, :explanation,
    :difficulty, :bloom_level, :source, :groundedness, :model_name, :evidence, :check_notes, :topic, :revision_of)
""")

LIST_SQL = """
SELECT TOP (:limit) q.Id, q.QuestionType, q.QuestionText, q.Answer, q.Options, q.Difficulty, q.Evidence,
       q.ReviewStatus, q.RejectReason, q.ReviewComment, q.ReviewedAt, q.ReviewedBy, q.CheckNotes, q.Topic,
       q.RevisionOf, q.OriginalVersion, q.EditedAt, q.CreatedAt,
       c.SectionPath, c.PageStart, c.PageEnd
FROM dbo.Questions q JOIN dbo.Chunks c ON c.Id = q.ChunkId
WHERE q.ReviewStatus = :status {type_filter}
ORDER BY q.Id DESC
"""
REVIEW_SQL = text(
    "UPDATE dbo.Questions SET ReviewStatus = :status, Difficulty = COALESCE(:difficulty, Difficulty), "
    "RejectReason = :reason, ReviewComment = :comment, "
    # the checked English version stays only while the comment itself is unchanged
    "ReviewCommentEn = CASE WHEN ReviewComment = :comment THEN ReviewCommentEn END, "
    "ReviewedAt = CASE WHEN :status = 'pending' THEN NULL ELSE SYSUTCDATETIME() END, "
    "ReviewedBy = CASE WHEN :status = 'pending' THEN NULL ELSE :reviewer END "
    "OUTPUT INSERTED.Id WHERE Id = :id"
)


CURRENT_SQL = text("SELECT QuestionText, Options, Answer FROM dbo.Questions WHERE Id = :id")
# The first edit keeps the question as generated; later edits keep that first original.
EDIT_SQL = text(
    "UPDATE dbo.Questions SET OriginalVersion = COALESCE(OriginalVersion, :original), QuestionText = :question, "
    "Options = :options, Answer = :answer, EditedAt = SYSUTCDATETIME() OUTPUT INSERTED.Id WHERE Id = :id"
)


def current_version(engine: Engine, question_id: int) -> dict | None:
    """The question's text, options and answer as they are now."""
    with engine.connect() as connection:
        row = connection.execute(CURRENT_SQL, {"id": question_id}).one_or_none()
    if row is None:
        return None
    return {"question": row.QuestionText, "options": json.loads(row.Options) if row.Options else None,
            "answer": row.Answer}


# A rejected question as its reviewer corrected it becomes a new question to review, pointing to the rejected one.
# Source 'reviewer' marks text that no model wrote; OriginalVersion keeps the rejected text for comparison.
COPY_SQL = text("""
INSERT INTO dbo.Questions (ChunkId, TemplateId, QuestionType, QuestionText, Answer, Options, Explanation,
    Difficulty, BloomLevel, Source, GroundednessScore, ModelName, Evidence, Topic, RevisionOf, OriginalVersion, EditedAt)
OUTPUT INSERTED.Id
SELECT ChunkId, TemplateId, QuestionType, :question, :answer, :options, Explanation,
    Difficulty, BloomLevel, 'reviewer', GroundednessScore, ModelName, Evidence, Topic, Id, :original, SYSUTCDATETIME()
FROM dbo.Questions WHERE Id = :id
""")
LATER_VERSION_SQL = text(
    "SELECT TOP 1 Id FROM dbo.Questions WHERE RevisionOf = :id AND ReviewStatus IN ('pending', 'approved') ORDER BY Id")


def later_version(engine: Engine, question_id: int) -> int | None:
    """A pending or approved question that already replaces this one."""
    with engine.connect() as connection:
        return connection.execute(LATER_VERSION_SQL, {"id": question_id}).scalar()


def save_corrected_copy(engine: Engine, question_id: int, question: str, options: list[str] | None,
                        answer: str) -> int | None:
    """Saves the reviewer's correction of a rejected question as a new pending question; returns its id."""
    original = current_version(engine, question_id)
    if original is None:
        return None
    values = {"id": question_id, "original": json.dumps(original, ensure_ascii=False), "question": question,
              "options": json.dumps(options, ensure_ascii=False) if options else None, "answer": answer}
    with engine.begin() as connection:
        return connection.execute(COPY_SQL, values).scalar()


def set_english_comment(engine: Engine, question_id: int, english: str) -> bool:
    """Stores a checked English version of the reviewer's comment (reviewers may write in Turkish)."""
    with engine.begin() as connection:
        return connection.execute(
            text("UPDATE dbo.Questions SET ReviewCommentEn = :english OUTPUT INSERTED.Id WHERE Id = :id"),
            {"id": question_id, "english": english}).scalar() is not None


def edit_question(engine: Engine, question_id: int, question: str, options: list[str] | None, answer: str) -> bool:
    """Saves a reviewer's correction; the version before the first correction is kept in OriginalVersion."""
    original = current_version(engine, question_id)
    if original is None:
        return False
    values = {"id": question_id, "original": json.dumps(original, ensure_ascii=False), "question": question,
              "options": json.dumps(options, ensure_ascii=False) if options else None, "answer": answer}
    with engine.begin() as connection:
        return connection.execute(EDIT_SQL, values).scalar() is not None


REPEAT_SQL = text("SELECT Id, Answer, ReviewStatus FROM dbo.Questions WHERE QuestionType = :type")
REPEAT_ORDER = {"approved": 0, "pending": 1, "rejected": 2}  # an approved repeat matters most


def find_repeat(engine: Engine, question_type: str, answer: str, exclude: int | None = None) -> str | None:
    """A saved question of the same type with the same answer, as "#46 (approved)"; approved ones first.
    `exclude`: the rejected question that a revision replaces."""
    with engine.connect() as connection:
        rows = connection.execute(REPEAT_SQL, {"type": question_type}).all()
    same = sorted((row for row in rows if normalize(row.Answer) == normalize(answer) and row.Id != exclude),
                  key=lambda row: (REPEAT_ORDER.get(row.ReviewStatus, 3), row.Id))
    return f"#{same[0].Id} ({same[0].ReviewStatus})" if same else None


TOPIC_SQL = text("SELECT QuestionText, Answer FROM dbo.Questions "
                 "WHERE Topic = :topic AND ReviewStatus IN ('approved', 'pending') ORDER BY Id")


TOPIC_OPTIONS_SQL = text("SELECT Id, Options FROM dbo.Questions WHERE Topic = :topic AND Options IS NOT NULL "
                         "AND ReviewStatus IN ('approved', 'pending') ORDER BY Id")


def topic_option_sets(engine: Engine, topic: str) -> list[tuple[str, list[str]]]:
    """The options of the topic's approved and pending questions, as ("#96", options)."""
    with engine.connect() as connection:
        rows = connection.execute(TOPIC_OPTIONS_SQL, {"topic": topic}).all()
    return [(f"#{row.Id}", json.loads(row.Options)) for row in rows]


def topic_questions(engine: Engine, topic: str) -> list[tuple[str, str]]:
    """The approved and pending questions of a topic (question, answer), so a new one can avoid repeating them."""
    with engine.connect() as connection:
        rows = connection.execute(TOPIC_SQL, {"topic": topic}).all()
    return [(row.QuestionText, row.Answer) for row in rows]


def save_question(engine: Engine, question: GeneratedQuestion, source: str) -> int:
    values = question.model_dump(exclude={"section_path", "page_start", "page_end"})
    values["options"] = json.dumps(question.options, ensure_ascii=False) if question.options else None
    with engine.begin() as connection:
        return connection.execute(INSERT_SQL, {**values, "source": source}).scalar_one()


def list_questions(engine: Engine, status: str, question_type: str | None, limit: int) -> list[dict]:
    # Only fixed text is formatted in; user values stay parameters.
    type_filter = "AND q.QuestionType = :type" if question_type else ""
    values = {"status": status, "limit": limit} | ({"type": question_type} if question_type else {})
    with engine.connect() as connection:
        rows = connection.execute(text(LIST_SQL.format(type_filter=type_filter)), values).mappings().all()
    return [{**row, "Options": json.loads(row["Options"]) if row["Options"] else None} for row in rows]


def review_question(
    engine: Engine, question_id: int, status: str, difficulty: str | None, reason: str | None, comment: str | None,
    reviewer: str | None = None,
) -> bool:
    values = {"id": question_id, "status": status, "difficulty": difficulty, "reason": reason, "comment": comment,
              "reviewer": reviewer}
    with engine.begin() as connection:
        return connection.execute(REVIEW_SQL, values).scalar() is not None
