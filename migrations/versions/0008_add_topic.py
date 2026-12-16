"""Topic or LMS heading on questions

Revision ID: 0008
Revises: 0007
"""
from pathlib import Path

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0008_add_topic.sql"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    # This deletes all saved topics.
    op.get_bind().exec_driver_sql("ALTER TABLE dbo.Questions DROP COLUMN Topic")
