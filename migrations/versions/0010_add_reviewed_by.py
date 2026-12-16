"""Record who reviewed each question

Revision ID: 0010
Revises: 0009
"""
from pathlib import Path

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0010_add_reviewed_by.sql"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("ALTER TABLE review.ReviewedQuestions DROP COLUMN ReviewedBy")
    connection.exec_driver_sql("ALTER TABLE dbo.Questions DROP COLUMN ReviewedBy")
