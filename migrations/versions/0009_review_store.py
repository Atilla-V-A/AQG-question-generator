"""Separate store for reviewed questions (review schema)

Revision ID: 0009
Revises: 0008
"""
from pathlib import Path

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0009_review_store.sql"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    # This deletes the review store; the decisions themselves stay in dbo.Questions.
    connection = op.get_bind()
    connection.exec_driver_sql("DROP TABLE review.ReviewedQuestions")
    connection.exec_driver_sql("DROP SCHEMA review")
