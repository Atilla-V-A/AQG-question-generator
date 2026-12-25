"""Applies reviewers' corrections to saved questions; the question as generated is kept for comparison.

    uv run python -m app.question_edit <corrections.json> --dry-run
    uv run python -m app.question_edit <corrections.json>

The file is a list of corrections such as {"id": 33, "old": "text now", "new": "corrected text"}.
By default "old" is a whole option, and the answer changes too when it is that option;
with "field": "question" it is words in the question text.
"as_new": true on any correction of a question (meant for rejected ones) saves its corrected version as a new
question to review, pointing to the old one, which stays as it was.
An entry {"id": 26, "comment_en": "..."} stores a checked English version of the reviewer's comment.
"""
import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import Engine

from app.db import get_engine
from app.generation.checks import normalize
from app.generation.repository import (
    current_version, edit_question, later_version, save_corrected_copy, set_english_comment,
)
from app.review_export import write_review_file
from app.review_store import store_review


def corrected(version: dict, field: str, old: str, new: str) -> tuple[dict | None, str | None]:
    """The question after one correction, or a problem that stops it."""
    version = {**version, "options": list(version["options"] or [])}
    if field == "question":
        if version["question"].count(old) != 1:
            return None, f'"{old}" is not exactly once in the question'
        version["question"] = version["question"].replace(old, new)
        return version, None
    if field != "options":
        return None, f"unknown field {field!r}"
    if old not in version["options"]:
        return None, f'"{old}" is not one of the options'
    if normalize(new) in {normalize(option) for option in version["options"] if option != old}:
        return None, f'"{new}" is already another option'
    version["options"] = [new if option == old else option for option in version["options"]]
    if version["answer"] == old:
        version["answer"] = new
    return version, None


def apply_corrections(engine: Engine, corrections: list[dict], dry_run: bool) -> None:
    # several corrections to one question are applied one after the other, then saved once
    edited: dict[int, dict] = {}
    translated: dict[int, str] = {}
    as_new = {int(item["id"]) for item in corrections if item.get("as_new")}
    # running the file twice must not make a second copy
    blocked = {question_id: newer for question_id in as_new if (newer := later_version(engine, question_id))}
    for question_id, newer in blocked.items():
        print(f"  problem: #{question_id}: #{newer} already replaces it; its corrections are skipped")
    for item in corrections:
        question_id, field = int(item["id"]), item.get("field", "options")
        if "comment_en" in item:
            translated[question_id] = item["comment_en"]
            print(f'{"would set" if dry_run else "set"} #{question_id} English comment: {item["comment_en"][:70]}')
            continue
        if question_id in blocked:
            continue
        version = edited.get(question_id) or current_version(engine, question_id)
        if version is None:
            print(f"  problem: #{question_id}: no such question")
            continue
        new_version, problem = corrected(version, field, item["old"], item["new"])
        if problem:
            print(f"  problem: #{question_id}: {problem}")
            continue
        edited[question_id] = new_version
        role = "answer" if field == "options" and version["answer"] == item["old"] else field.rstrip("s")
        print(f'{"would change" if dry_run else "changed"} #{question_id} {role}: "{item["old"]}" -> "{item["new"]}"')
    copies = {question_id: version for question_id, version in edited.items() if question_id in as_new}
    for question_id in copies:
        print(f'{"would save" if dry_run else "saving"} #{question_id} as corrected: a new question to review')
    if dry_run:
        return
    for question_id, version in edited.items():
        if question_id in copies:
            new_id = save_corrected_copy(engine, question_id, version["question"], version["options"] or None,
                                         version["answer"])
            print(f"  #{question_id} corrected -> new #{new_id} (pending)")
        else:
            edit_question(engine, question_id, version["question"], version["options"] or None, version["answer"])
    for question_id, english in translated.items():
        set_english_comment(engine, question_id, english)
    for question_id in {*(set(edited) - set(copies)), *translated}:
        store_review(engine, question_id)  # the review store keeps the corrected question
    write_review_file(engine)
    print(f"{len(edited) - len(copies)} questions corrected, {len(copies)} saved as new questions to review, "
          f"{len(translated)} English comments stored")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.question_edit", description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="show the changes without saving them")
    args = parser.parse_args()
    if not args.path.is_file():
        parser.error(f"file not found: {args.path}")
    apply_corrections(get_engine(), json.loads(args.path.read_text(encoding="utf-8")), args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
