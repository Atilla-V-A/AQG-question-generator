"""Slides as a source kind, reviewer corrections, revisions of rejected questions, template styles

Revision ID: 0011
Revises: 0010
"""
from pathlib import Path

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0011_slides_corrections_revisions.sql"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    connection = op.get_bind()
    for statement in (
        "DELETE FROM dbo.QuestionTemplates WHERE Name IN ('mcq_v4', 'mcq_scenario_v1')",
        "UPDATE dbo.QuestionTemplates SET IsActive = 1 WHERE Name = 'placeholder_mcq_v3'",
        "ALTER TABLE dbo.QuestionTemplates DROP CONSTRAINT CK_QuestionTemplates_Style, DF_QuestionTemplates_Style",
        "ALTER TABLE dbo.QuestionTemplates DROP COLUMN Style",
        "ALTER TABLE dbo.Questions DROP CONSTRAINT FK_Questions_RevisionOf, CK_Questions_OriginalVersionJson",
        "ALTER TABLE dbo.Questions DROP COLUMN OriginalVersion, EditedAt, RevisionOf",
        "ALTER TABLE dbo.Documents DROP CONSTRAINT CK_Documents_Kind, DF_Documents_Kind",
        "ALTER TABLE dbo.Documents DROP COLUMN Kind",
    ):
        connection.exec_driver_sql(statement)
