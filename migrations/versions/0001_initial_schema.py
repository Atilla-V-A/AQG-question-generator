"""Initial schema: Documents, Chunks, QuestionTemplates, Questions

Revision ID: 0001
Revises:
"""
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0001_initial_schema.sql"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    for table in ("Questions", "QuestionTemplates", "Chunks", "Documents"):
        op.get_bind().exec_driver_sql(f"DROP TABLE dbo.{table}")
