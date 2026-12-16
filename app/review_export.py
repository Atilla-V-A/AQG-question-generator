"""The reviewed-questions file: rewritten from the database after every review decision."""
import threading
from datetime import datetime

from sqlalchemy import Engine

from app.config import get_settings
from app.generation.repository import list_questions

REASONS = {
    "weak_options": "Wrong options easy to rule out", "similar_options": "Options nearly the same",
    "two_correct": "More than one correct answer", "not_proven": "Answer wrong or not proven by the evidence",
    "unclear": "Question unclear or misleading", "wrong_topic": "Wrong topic or chapter",
    "wrong_level": "Wrong difficulty", "duplicate": "Repeats another question",
    "trivial": "Trivial or unimportant fact", "other": "Other",
}
TYPES = {"mcq": "Multiple choice", "true_false": "True / false", "open_ended": "Open-ended", "scenario": "Scenario"}
_lock = threading.Lock()  # two quick reviews must not write the file at the same time


def _question_block(q: dict) -> list[str]:
    reviewed = f" {q['ReviewedAt']:%d %b %Y %H:%M} UTC" if q["ReviewedAt"] else ""
    reviewed += f" by {q['ReviewedBy']}" if q.get("ReviewedBy") else ""
    level = (q["Difficulty"] or "no level").replace("_", " ")
    lines = [f"#{q['Id']} · {TYPES.get(q['QuestionType'], q['QuestionType'])} · {level} · "
             f"{q['ReviewStatus'].upper()}{reviewed}",
             f"Question: {q['QuestionText']}"]
    if q["Options"]:
        lines += [f"  {letter}. {option}{'   (correct)' if option == q['Answer'] else ''}"
                  for letter, option in zip("ABCDE", q["Options"])]
    else:
        lines.append(f"Answer: {q['Answer']}")
    lines.append(f'Evidence: "{q["Evidence"]}"')
    lines.append(f"Source: {q['SectionPath'] or 'no section'} · pages {q['PageStart']}-{q['PageEnd']}")
    if q["CheckNotes"]:
        lines.append(f"Warnings: {q['CheckNotes']}")
    if q["RejectReason"]:
        lines.append(f"Reject reason: {REASONS.get(q['RejectReason'], q['RejectReason'])}")
    if q["ReviewComment"]:
        lines.append(f"Reviewer comment: {q['ReviewComment']}")
    return lines


def review_file(questions: list[dict], written_at: datetime) -> str:
    """Approved, then rejected questions, grouped by topic, with evidence, review decision and comments."""
    approved = [q for q in questions if q["ReviewStatus"] == "approved"]
    rejected = [q for q in questions if q["ReviewStatus"] == "rejected"]
    lines = [
        "AQG - REVIEWED QUESTIONS",
        f"Updated: {written_at:%d %b %Y %H:%M} · approved {len(approved)} · rejected {len(rejected)}",
        "Questions are generated from Software Architecture in Practice (4th ed.); evidence is quoted from the book.",
        "",
    ]
    for title, group in (("APPROVED", approved), ("REJECTED", rejected)):
        lines += ["=" * 78, f"{title} ({len(group)})", "=" * 78]
        for topic in sorted({q["Topic"] or "No topic" for q in group}):
            in_topic = sorted((q for q in group if (q["Topic"] or "No topic") == topic), key=lambda q: q["Id"])
            lines += ["", f"--- {topic} ({len(in_topic)}) ---"]
            for q in in_topic:
                lines += ["", *_question_block(q)]
        lines.append("")
    return "\n".join(lines) + "\n"


def write_review_file(engine: Engine) -> None:
    """Rewrites the reviewed file from the database; called after every review decision."""
    questions = list_questions(engine, "approved", None, 1000) + list_questions(engine, "rejected", None, 1000)
    path = get_settings().review_file
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        temp = path.with_suffix(".tmp")
        temp.write_text(review_file(questions, datetime.now()), encoding="utf-8")
        temp.replace(path)  # a reader never sees a half-written file
