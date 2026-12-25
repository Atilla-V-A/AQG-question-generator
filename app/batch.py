"""Long generation runs, saved as pending questions with a progress line per question.

    uv run python -m app.batch generate <plan.json>       # a list of jobs, see GENERATE_KEYS
    uv run python -m app.batch revise <plan.json>         # [{"id": 26}, {"id": 47, "style": "scenario"}]

A generate job: {"topic": "broker pattern", "label": "Applied Patterns: Broker", "count": 5,
"source": "slides", "style": "standard", "per_chunk": 3, "difficulty": "mix", "mention": "broker"};
only "topic" is required. "mention" is a pattern that a chunk must contain; "exclude" lists answers not allowed;
"focus" is an instruction on what to ask about;
"name" is the pattern's full name, which the option checks ignore in the question;
"choices" lists names the wrong options are chosen from (for "which pattern fits": the course's patterns);
"documents" lists the ids of the only documents to use (`python -m app.sources` shows them).
Redirect the output to reports/raw/ to keep it: it is the raw log of the run.
"""
import argparse
import json
import logging
import sys
import time
from pathlib import Path

from app.db import get_engine
from app.generation.generator import generate_questions, revise_question
from app.generation.repository import save_question
from app.generation.schemas import GeneratedQuestion

GENERATE_KEYS = {"topic", "label", "count", "source", "style", "per_chunk", "difficulty", "type", "mention", "exclude",
                 "focus", "name", "choices", "documents"}


class Progress(logging.Handler):
    """Prints the generator's rejections as they happen and counts them."""

    def __init__(self, started: float):
        super().__init__()
        self.started, self.rejected, self.warned = started, 0, 0

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if "kept with warnings" in message:
            self.warned += 1
        elif "rejected" in message:
            self.rejected += 1
        print(f"   {time.time() - self.started:5.0f}s {message}", flush=True)


def show(question: GeneratedQuestion, question_id: int, number: str, label: str, started: float, last: float) -> None:
    now = time.time()
    revision = f" · revises #{question.revision_of}" if question.revision_of else ""
    print(f"[{number}] {label} · {question.difficulty} · saved as #{question_id}{revision} · "
          f"{now - started:.0f}s total, {now - last:.0f}s for this one", flush=True)
    print(f"Q: {question.question}", flush=True)
    for letter, option in zip("ABCDE", question.options or []):
        print(f"   {letter}. {option}{'   <- correct' if option == question.answer else ''}", flush=True)
    if not question.options:
        print(f"   answer: {question.answer}", flush=True)
    print(f"   evidence: {question.evidence}", flush=True)
    print(f"   source: {question.section_path} p{question.page_start}-{question.page_end}", flush=True)
    print(f"   warnings: {question.check_notes or 'none'}", flush=True)


def run_generate(jobs: list[dict], progress: Progress) -> None:
    engine, started = get_engine(), progress.started
    wanted, produced, last = sum(job.get("count", 5) for job in jobs), 0, time.time()
    summary = []
    for job in jobs:
        unknown = set(job) - GENERATE_KEYS
        if unknown or "topic" not in job:
            print(f"SKIP job {job}: needs 'topic'; unknown keys {sorted(unknown)}", flush=True)
            continue
        label, count = job.get("label") or job["topic"], job.get("count", 5)
        where = f"documents {job['documents']}" if job.get("documents") else f"source {job.get('source') or 'all'}"
        print(f"=== {label} (search: {job['topic']}, {count} {job.get('style', 'standard')}, {where}) ===", flush=True)
        ids = []
        try:
            for question in generate_questions(
                    job["topic"], job.get("type", "mcq"), count, job.get("difficulty", "mix"), job.get("source"),
                    job.get("style", "standard"), job.get("per_chunk", 1), label, job.get("mention"),
                    job.get("exclude"), job.get("focus"), job.get("name"), job.get("choices"),
                    job.get("documents")):
                question_id = save_question(engine, question, "bank")
                produced += 1
                ids.append(question_id)
                show(question, question_id, f"{produced}/{wanted}", label, started, last)
                last = time.time()
        except Exception as error:  # report it and carry on with the next job
            print(f"ERROR in {label}: {error!r}", flush=True)
        summary.append(f"   {label}: {len(ids)} of {count} saved {ids}")
        print(f"--- {label}: {len(ids)} of {count} saved {ids}", flush=True)
    total = time.time() - started
    print(f"DONE saved {produced}/{wanted} in {total / 60:.0f} min, {total / max(produced, 1):.0f}s per question, "
          f"{progress.rejected} rejected tries, {progress.warned} kept with warnings", flush=True)
    print("\n".join(summary), flush=True)


def run_revise(items: list[dict], progress: Progress) -> None:
    engine, started, last = get_engine(), progress.started, time.time()
    saved = []
    for number, item in enumerate(items, start=1):
        print(f"=== revising #{item['id']} ({item.get('style', 'standard')}) ===", flush=True)
        try:
            question = revise_question(int(item["id"]), item.get("style", "standard"))
        except Exception as error:
            print(f"ERROR revising #{item['id']}: {error!r}", flush=True)
            continue
        if question is None:
            print(f"--- no revision of #{item['id']} passed the checks", flush=True)
            continue
        question_id = save_question(engine, question, "bank")
        saved.append((item["id"], question_id))
        show(question, question_id, f"{number}/{len(items)}", question.topic or "", started, last)
        last = time.time()
    total = time.time() - started
    print(f"DONE revised {len(saved)}/{len(items)} in {total / 60:.0f} min, {progress.rejected} rejected tries, "
          f"{progress.warned} kept with warnings", flush=True)
    print("   " + ", ".join(f"#{old} -> #{new}" for old, new in saved), flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.batch", description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["generate", "revise"])
    parser.add_argument("plan", type=Path, help="JSON plan file")
    args = parser.parse_args()
    if not args.plan.is_file():
        parser.error(f"file not found: {args.plan}")
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    progress = Progress(time.time())
    logger = logging.getLogger("app")
    logger.setLevel(logging.INFO)
    logger.addHandler(progress)
    (run_generate if args.command == "generate" else run_revise)(plan, progress)
    return 0


if __name__ == "__main__":
    sys.exit(main())
