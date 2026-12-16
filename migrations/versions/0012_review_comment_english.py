"""A checked English version of each reviewer comment

Revision ID: 0012
Revises: 0011
"""
from pathlib import Path

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0012_review_comment_english.sql"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("ALTER TABLE review.ReviewedQuestions DROP COLUMN ReviewCommentEn")
    connection.exec_driver_sql("ALTER TABLE dbo.Questions DROP COLUMN ReviewCommentEn")
