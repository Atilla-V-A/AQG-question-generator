"""The review website (review_site/, hosted on Vercel) for reviewers outside this computer.

    uv run python -m app.review_site build            # writes the pending and the approved questions into the site
    uv run python -m app.review_site pull --dry-run   # shows the decisions made on the site
    uv run python -m app.review_site pull             # saves them like the review form does
"""
import argparse
import json
import sys

import httpx
from sqlalchemy import Engine

from app.config import PROJECT_ROOT, get_settings
from app.db import get_engine
from app.generation.repository import list_questions
from app.review_export import REASONS, TYPES
from app.review_form import FormReview, apply_reviews

DATA_FILE = PROJECT_ROOT / "review_site" / "lib" / "questions.js"
BANK_FILE = PROJECT_ROOT / "review_site" / "lib" / "bank.js"  # the "saved questions" page
# every decision ever made on the site, for the research log; it quotes reviewers, so it stays out of git
HISTORY_FILE = PROJECT_ROOT / "reports" / "raw" / "review_site_history.json"
LEVELS = {"very_easy", "easy", "medium", "hard", "very_hard"}
SITE_REVIEWER = "review website"  # ReviewedBy for every decision made on the site


def _utc(value) -> str | None:
    """The database keeps UTC times without a zone; the "Z" lets each browser show its own local time."""
    return f"{value.isoformat()}Z" if value else None


def _item(q: dict) -> dict:
    unit = "slides" if (q["SectionPath"] or "").startswith("Lecture slides") else "pages"
    return {"id": q["Id"], "topic": q["Topic"] or "No topic", "type": TYPES.get(q["QuestionType"], q["QuestionType"]),
            "difficulty": q["Difficulty"], "question": q["QuestionText"], "options": q["Options"],
            "answer": q["Answer"], "evidence": q["Evidence"],
            "source": f"{q['SectionPath'] or 'No section'} · {unit} {q['PageStart']}-{q['PageEnd']}",
            "notes": q["CheckNotes"], "created": _utc(q["CreatedAt"])}


def _write(path, data: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("// Written by `python -m app.review_site build`. It quotes the book: keep it out of git.\n"
                    f"export default {json.dumps(data, ensure_ascii=False, indent=1)};\n", encoding="utf-8")


def build(engine: Engine, status: str) -> tuple[int, int]:
    """Writes the questions to review (with the rejected question each revision replaces) and the approved
    ones (with their version before the reviewer's corrections); returns both counts."""
    order = lambda q: (q["Topic"] or "", q["Id"])  # noqa: E731
    rejected = {q["Id"]: q for q in list_questions(engine, "rejected", None, 10000)}
    to_review = []
    for q in sorted(list_questions(engine, status, None, 1000), key=order):
        item, old = _item(q), rejected.get(q["RevisionOf"])
        if old:
            item["revision"] = {"id": old["Id"], "question": old["QuestionText"], "options": old["Options"],
                                "answer": old["Answer"], "reason": REASONS.get(old["RejectReason"]),
                                "comment": old["ReviewComment"]}
        to_review.append(item)
    bank = []
    for q in sorted(list_questions(engine, "approved", None, 10000), key=order):
        item = {**_item(q), "comment": q["ReviewComment"], "approved": _utc(q["ReviewedAt"]),
                "edited": _utc(q["EditedAt"])}
        if q["OriginalVersion"]:
            item["original"] = json.loads(q["OriginalVersion"])
        bank.append(item)
    _write(DATA_FILE, to_review)
    _write(BANK_FILE, bank)
    return len(to_review), len(bank)


def fetch_site(url: str) -> dict:
    response = httpx.get(f"{url.rstrip('/')}/api/questions", params={"history": "1"}, timeout=30)
    response.raise_for_status()
    return response.json()


def _problem(status: str | None, reason: str | None, comment: str | None, difficulty: str | None) -> str | None:
    """The app's review rules (see the Review model in app/api.py)."""
    if status not in ("approved", "rejected"):
        return f"unknown decision {status!r}"
    if status == "rejected" and reason not in REASONS:
        return f"unknown reason {reason!r}"
    if status == "rejected" and reason == "other" and not comment:
        return "reason 'other' needs a comment"
    if difficulty and difficulty not in LEVELS:
        return f"unknown difficulty {difficulty!r}"
    if comment and len(comment) > 1000:
        return "comment longer than 1000 characters"
    return None


def site_reviews(decisions: dict[str, dict], current: dict[int, dict]) -> tuple[list[FormReview], list[str], int]:
    """The site's decisions that the database does not have yet, the problems found, and how many it already has."""
    reviews, problems, unchanged = [], [], 0
    for key, d in sorted(decisions.items(), key=lambda item: int(item[0])):
        question_id = int(key)
        status, difficulty = d.get("status"), d.get("difficulty") or None
        comment = (d.get("comment") or "").strip() or None
        reason = d.get("reason") if status == "rejected" else None
        reviewer = SITE_REVIEWER  # the site asks for no names
        q = current.get(question_id)
        problem = "no such question" if q is None else _problem(status, reason, comment, difficulty)
        if problem:
            problems.append(f"#{question_id}: {problem}")
            continue
        if (q["ReviewStatus"], q["RejectReason"], q["ReviewComment"], q["ReviewedBy"]) == (status, reason, comment, reviewer) \
                and difficulty in (None, q["Difficulty"]):
            unchanged += 1
            continue
        reviews.append(FormReview(question_id, status, reason, difficulty, comment, reviewer))
    return reviews, problems, unchanged


def pull(engine: Engine, url: str, dry_run: bool) -> None:
    site = fetch_site(url)
    current = {q["Id"]: q for status in ("pending", "approved", "rejected")
               for q in list_questions(engine, status, None, 10000)}
    reviews, problems, unchanged = site_reviews(site["reviews"], current)
    print(f"site: {len(site['questions'])} questions, {len(site['reviews'])} decided, "
          f"{unchanged} already in the database")
    apply_reviews(engine, reviews, problems, dry_run)
    if not dry_run:
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        HISTORY_FILE.write_text(json.dumps(site.get("history", []), ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(site.get('history', []))} decisions in the site history, saved to {HISTORY_FILE}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.review_site", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    build_ = commands.add_parser("build", help="write questions into review_site/lib/questions.js")
    build_.add_argument("--status", default="pending", choices=["pending", "approved", "rejected"])
    pull_ = commands.add_parser("pull", help="save the decisions made on the site")
    pull_.add_argument("--url", help="the site's address (default: REVIEW_SITE_URL in .env)")
    pull_.add_argument("--dry-run", action="store_true", help="show what would change without saving")
    args = parser.parse_args()
    if args.command == "build":
        to_review, approved = build(get_engine(), args.status)
        print(f"{to_review} questions to review and {approved} approved written to {DATA_FILE.parent}; "
              "deploy the site to publish them")
        return 0
    url = args.url or get_settings().review_site_url
    if not url:
        parser.error("set REVIEW_SITE_URL in .env or pass --url")
    pull(get_engine(), url, args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
