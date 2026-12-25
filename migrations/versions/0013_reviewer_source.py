"""Source 'reviewer' for rejected questions saved as their reviewer corrected them

Revision ID: 0013
Revises: 0012
"""
from pathlib import Path

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0013_reviewer_source.sql"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    # fails while 'reviewer' rows exist: they must be deleted or relabelled first, on purpose
    connection = op.get_bind()
    connection.exec_driver_sql("ALTER TABLE dbo.Questions DROP CONSTRAINT CK_Questions_Source")
    connection.exec_driver_sql(
        "ALTER TABLE dbo.Questions ADD CONSTRAINT CK_Questions_Source CHECK (Source IN ('bank', 'on_demand'))")
