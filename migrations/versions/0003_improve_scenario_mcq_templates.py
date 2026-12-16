"""Improve the scenario and mcq placeholder templates

Revision ID: 0003
Revises: 0002
"""
from pathlib import Path

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0003_improve_scenario_mcq_templates.sql"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    # The delete fails if saved questions already use the new templates.
    connection = op.get_bind()
    connection.exec_driver_sql(
        "DELETE FROM dbo.QuestionTemplates WHERE Name IN ('placeholder_mcq_v2', 'placeholder_scenario_v2')"
    )
    connection.exec_driver_sql(
        "UPDATE dbo.QuestionTemplates SET IsActive = 1 WHERE Name IN ('placeholder_mcq', 'placeholder_scenario')"
    )
