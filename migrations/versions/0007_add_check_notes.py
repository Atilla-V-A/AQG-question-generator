"""Warnings from soft rules on questions

Revision ID: 0007
Revises: 0006
"""
from pathlib import Path

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0007_add_check_notes.sql"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    # This deletes all saved warnings.
    op.get_bind().exec_driver_sql("ALTER TABLE dbo.Questions DROP COLUMN CheckNotes")
