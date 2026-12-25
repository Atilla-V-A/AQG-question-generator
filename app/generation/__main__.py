import argparse
import logging
import sys
from typing import get_args

from app.db import get_engine
from app.generation.generator import OffTopicError, generate_questions
from app.generation.repository import save_question
from app.generation.schemas import DifficultyChoice, QuestionType


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.generation", description="Generate questions on a topic.")
    parser.add_argument("topic")
    parser.add_argument("--type", choices=get_args(QuestionType), default="mcq")
    parser.add_argument("--difficulty", choices=get_args(DifficultyChoice), default="mix")
    parser.add_argument("-n", type=int, default=1, help="number of questions")
    parser.add_argument("--source", choices=["book", "slides"], help="only the book or only the slides (default: both)")
    parser.add_argument("--documents", type=int, nargs="+", metavar="ID",
                        help="only these documents; `python -m app.sources` lists their ids")
    parser.add_argument("--save", action="store_true", help="save to the database as pending")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("app").setLevel(logging.INFO)

    produced = 0
    try:
        for item in generate_questions(args.topic, args.type, args.n, args.difficulty, args.source,
                                       documents=args.documents):
            produced += 1
            print(f"\n[{produced}] {item.question}")
            for letter, option in zip("ABCDE", item.options or []):
                print(f"    {letter}) {option}")
            print(f"  Answer: {item.answer}")
            if item.explanation:
                print(f"  Why: {item.explanation}")
            print(f'  Evidence: "{item.evidence}"')
            print(f"  Source: p{item.page_start}-{item.page_end}  {item.section_path}")
            print(f"  {item.difficulty} | {item.bloom_level} | groundedness {item.groundedness:.3f}")
            if args.save:
                print(f"  Saved as question {save_question(get_engine(), item, 'on_demand')} (pending)")
    except (OffTopicError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    if produced < args.n:
        print(f"Only {produced} of {args.n} questions passed the checks.", file=sys.stderr)
    return 0 if produced else 1


if __name__ == "__main__":
    sys.exit(main())
