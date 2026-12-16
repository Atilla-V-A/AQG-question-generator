"""A review form for reviewers outside the app: export questions to a text file, import the filled-in file.

    uv run python -m app.review_form export reports/reviewed/review_form.txt
    uv run python -m app.review_form import <filled-in file> --dry-run
    uv run python -m app.review_form import <filled-in file>
"""
import argparse
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine

from app.db import get_engine
from app.generation.repository import list_questions, review_question
from app.review_export import REASONS, TYPES, write_review_file
from app.review_store import store_review

MARK = ">>>"
REASON_CODES = list(REASONS)  # numbered 1-10 in the form
LEVELS = {"very easy": "very_easy", "easy": "easy", "medium": "medium", "hard": "hard", "very hard": "very_hard"}
SEPARATOR = re.compile(r"^[=#]{10,}\s*$")
QUESTION_LINE = re.compile(r"^QUESTION #(\d+)\b")
FIELD_LINE = re.compile(rf"^{MARK}\s*(DECISION|REASON|DIFFICULTY|COMMENT)\b[^:]*:(.*)$")


def export_form(engine: Engine, path: Path, status: str = "pending") -> int:
    """Writes every question with this review status to a plain-text form; returns how many."""
    questions = sorted(list_questions(engine, status, None, 1000), key=lambda q: (q["Topic"] or "", q["Id"]))
    topics = list(dict.fromkeys(q["Topic"] or "No topic" for q in questions))
    lines = [
        "AQG - QUESTIONS FOR REVIEW",
        f"Created {datetime.now():%d %b %Y %H:%M} · {len(questions)} questions · {len(topics)} topics",
        "Generated from Software Architecture in Practice (4th ed.); the evidence is quoted from the book.",
        "",
        "HOW TO REVIEW",
        f'Under each question, write after the colon on the lines that start with "{MARK}".',
        "Leave a question empty to skip it. Please keep the lines that start with",
        f'"QUESTION #" and "{MARK}" as they are, so the answers can be read back in.',
        "  DECISION    approve or reject",
        "  REASON      if rejected: one number from the list below",
        "  DIFFICULTY  only if the level is wrong: very easy, easy, medium, hard or very hard",
        "  COMMENT     optional (required for reason 10); several lines are fine",
        "",
        "REJECT REASONS",
        *[f"  {number:2d}  {REASONS[code]}" for number, code in enumerate(REASON_CODES, start=1)],
    ]
    for topic in topics:
        lines += ["", "#" * 78, f"TOPIC: {topic}", "#" * 78]
        for q in (q for q in questions if (q["Topic"] or "No topic") == topic):
            level = (q["Difficulty"] or "no level").replace("_", " ")
            lines += ["", "=" * 78, f"QUESTION #{q['Id']}   [{TYPES.get(q['QuestionType'], q['QuestionType'])} · {level}]",
                      "=" * 78, q["QuestionText"]]
            if q["Options"]:
                lines += [f"  {letter}. {option}{'   <- correct' if option == q['Answer'] else ''}"
                          for letter, option in zip("ABCDE", q["Options"])]
            else:
                lines.append(f"Answer: {q['Answer']}")
            lines += [f'Evidence: "{q["Evidence"]}"',
                      f"Source: {q['SectionPath'] or 'no section'} · pages {q['PageStart']}-{q['PageEnd']}"]
            if q["CheckNotes"]:
                lines.append(f"Note from the automatic checks: {q['CheckNotes']}")
            lines += ["",
                      f"{MARK} DECISION (approve or reject): ",
                      f"{MARK} REASON (if rejected, a number 1-10): ",
                      f"{MARK} DIFFICULTY (only if wrong): ",
                      f"{MARK} COMMENT: "]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(questions)


@dataclass
class FormReview:
    question_id: int
    status: str
    reason: str | None
    difficulty: str | None
    comment: str | None
    reviewer: str | None = None


def _decision(value: str) -> str | None:
    word = value.strip().lower()
    if word.startswith(("approve", "accept", "ok", "yes")):
        return "approved"
    if word.startswith(("reject", "no")):
        return "rejected"
    return None


def _reason(value: str) -> str | None:
    value = value.strip().lower()
    if value.isdigit() and 1 <= int(value) <= len(REASON_CODES):
        return REASON_CODES[int(value) - 1]
    # a reviewer may also write the reason itself instead of its number
    return next((code for code, label in REASONS.items() if value and (value == code or label.lower().startswith(value))),
                None)


def parse_form(text: str) -> tuple[list[FormReview], list[str]]:
    """Reads a filled-in form; returns the reviews and a list of problems (questions with problems are left out)."""
    blocks: list[tuple[int, dict[str, list[str]]]] = []
    field = None
    for line in text.splitlines():
        if match := QUESTION_LINE.match(line):
            blocks.append((int(match.group(1)), {}))
            field = None
        elif blocks and (match := FIELD_LINE.match(line)):
            field = match.group(1)
            blocks[-1][1][field] = [match.group(2).strip()]
        elif SEPARATOR.match(line):
            field = None
        elif blocks and field == "COMMENT":  # comments may run over several lines
            blocks[-1][1]["COMMENT"].append(line.rstrip())
    reviews, problems = [], []
    for question_id, fields in blocks:
        decision_text = " ".join(fields.get("DECISION", [])).strip()
        reason_text = " ".join(fields.get("REASON", [])).strip()
        level_text = " ".join(fields.get("DIFFICULTY", [])).strip().lower().replace("_", " ")
        comment = "\n".join(fields.get("COMMENT", [])).strip() or None
        if not decision_text:
            continue  # not reviewed
        status = _decision(decision_text)
        if status is None:
            problems.append(f"#{question_id}: unclear decision {decision_text!r}")
            continue
        reason = _reason(reason_text) if reason_text else None
        if reason_text and reason is None:
            problems.append(f"#{question_id}: unknown reason {reason_text!r}")
            continue
        if status == "rejected" and reason is None:
            if comment is None:
                problems.append(f"#{question_id}: rejected without a reason or comment")
                continue
            reason = "other"  # a rejection with only a comment counts as "other"
        if status == "approved":
            reason = None
        if reason == "other" and comment is None:
            problems.append(f"#{question_id}: reason 10 (other) needs a comment")
            continue
        difficulty = LEVELS.get(level_text) if level_text else None
        if level_text and difficulty is None:
            problems.append(f"#{question_id}: unknown difficulty {level_text!r}")
            continue
        if comment and len(comment) > 1000:
            problems.append(f"#{question_id}: comment longer than 1000 characters, shortened")
            comment = comment[:1000]
        reviews.append(FormReview(question_id, status, reason, difficulty, comment))
    return reviews, problems


def import_form(engine: Engine, path: Path, dry_run: bool) -> None:
    reviews, problems = parse_form(path.read_text(encoding="utf-8"))
    apply_reviews(engine, reviews, problems, dry_run)


def apply_reviews(engine: Engine, reviews: list[FormReview], problems: list[str], dry_run: bool) -> None:
    """Saves each review like the app does (database, review store, reviewed file) and prints a summary."""
    applied = 0
    for review in reviews:
        label = f"#{review.question_id} {review.status}" + (f" ({REASONS[review.reason]})" if review.reason else "")
        if dry_run:
            print(f"would apply {label}" + (f" by {review.reviewer}" if review.reviewer else "")
                  + (f", difficulty {review.difficulty}" if review.difficulty else "")
                  + (", with comment" if review.comment else ""))
            continue
        if review_question(engine, review.question_id, review.status, review.difficulty, review.reason, review.comment,
                           review.reviewer):
            store_review(engine, review.question_id)
            applied += 1
        else:
            problems.append(f"#{review.question_id}: no such question")
    if not dry_run:
        write_review_file(engine)
    approved = sum(review.status == "approved" for review in reviews)
    print(f"{'dry run: ' if dry_run else ''}{len(reviews)} reviews read ({approved} approved, "
          f"{len(reviews) - approved} rejected){'' if dry_run else f', {applied} applied'}")
    for problem in problems:
        print(f"  problem: {problem}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.review_form", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="write pending questions to a review form")
    export.add_argument("path", type=Path)
    export.add_argument("--status", default="pending", choices=["pending", "approved", "rejected"])
    import_ = commands.add_parser("import", help="read a filled-in review form back in")
    import_.add_argument("path", type=Path)
    import_.add_argument("--dry-run", action="store_true", help="show what would change without saving")
    args = parser.parse_args()
    if args.command == "export":
        print(f"{export_form(get_engine(), args.path, args.status)} questions written to {args.path}")
    else:
        if not args.path.is_file():
            parser.error(f"file not found: {args.path}")
        import_form(get_engine(), args.path, args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
