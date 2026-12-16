"""Five difficulty levels and five-option multiple choice

Revision ID: 0005
Revises: 0004
"""
from pathlib import Path

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0005_five_levels_and_five_options.sql"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    # very_easy becomes easy and very_hard becomes hard.
    # The delete fails if saved questions already use the new template.
    connection = op.get_bind()
    connection.exec_driver_sql(
        "UPDATE dbo.Questions SET Difficulty = CASE Difficulty WHEN 'very_easy' THEN 'easy' ELSE 'hard' END "
        "WHERE Difficulty IN ('very_easy', 'very_hard')"
    )
    connection.exec_driver_sql("ALTER TABLE dbo.Questions DROP CONSTRAINT CK_Questions_Difficulty")
    connection.exec_driver_sql(
        "ALTER TABLE dbo.Questions ADD CONSTRAINT CK_Questions_Difficulty "
        "CHECK (Difficulty IS NULL OR Difficulty IN ('easy', 'medium', 'hard'))"
    )
    connection.exec_driver_sql("DELETE FROM dbo.QuestionTemplates WHERE Name = 'placeholder_mcq_v3'")
    connection.exec_driver_sql("UPDATE dbo.QuestionTemplates SET IsActive = 1 WHERE Name = 'placeholder_mcq_v2'")
