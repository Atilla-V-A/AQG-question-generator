import json
from dataclasses import dataclass

from sqlalchemy import text

from app.db import get_engine


@dataclass(frozen=True)
class Template:
    id: int
    question: str
    answer: str
    options: list[str] | None
    instructions: str | None
    style: str = "standard"


def load_templates(question_type: str, style: str = "standard") -> list[Template]:
    """Active templates of this type and style ("standard" asks directly, "scenario" describes a situation)."""
    with get_engine().connect() as connection:
        rows = connection.execute(
            text(
                "SELECT TOP 5 Id, ExampleQuestion, ExampleAnswer, ExampleOptions, Instructions "
                "FROM dbo.QuestionTemplates WHERE QuestionType = :type AND Style = :style AND IsActive = 1 ORDER BY Id"
            ),
            {"type": question_type, "style": style},
        ).all()
    return [
        Template(
            id=row.Id,
            question=row.ExampleQuestion,
            answer=row.ExampleAnswer,
            options=json.loads(row.ExampleOptions) if row.ExampleOptions else None,
            instructions=row.Instructions,
            style=style,
        )
        for row in rows
    ]
