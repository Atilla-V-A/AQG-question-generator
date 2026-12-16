"""Reject reason, reviewer comment and review time on questions

Revision ID: 0006
Revises: 0005
"""
from pathlib import Path

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0006_reject_reason_and_comment.sql"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    # This deletes all saved reject reasons, comments and review times.
    connection = op.get_bind()
    connection.exec_driver_sql(
        "ALTER TABLE dbo.Questions DROP CONSTRAINT CK_Questions_ReasonOnlyWhenRejected, CK_Questions_RejectReason"
    )
    connection.exec_driver_sql("ALTER TABLE dbo.Questions DROP COLUMN RejectReason, ReviewComment, ReviewedAt")
