"""Add evidence and review status to questions

Revision ID: 0004
Revises: 0003
"""
from pathlib import Path

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0004_add_evidence_and_review_status.sql"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    # This deletes all saved evidence and review results.
    connection = op.get_bind()
    connection.exec_driver_sql(
        "ALTER TABLE dbo.Questions DROP CONSTRAINT "
        "CK_Questions_EvidenceNotEmpty, DF_Questions_ReviewStatus, CK_Questions_ReviewStatus"
    )
    connection.exec_driver_sql("ALTER TABLE dbo.Questions DROP COLUMN Evidence, ReviewStatus")
