import re
import unicodedata
from collections.abc import Iterator
from difflib import SequenceMatcher

from app.generation.schemas import DraftBase, McqDraft, McqStem

REFERS_TO_SOURCE = re.compile(
    r"\b(the|this|given|provided|above) (text|passage|context|excerpt|chapter|section|author|authors|book)\b"
    r"|\b(figure|table|section|chapter|sentence|sentences) \d",
    re.IGNORECASE,
)
ABOVE = re.compile(r"\b(all|none|both|neither) of the (above|options|others)\b", re.IGNORECASE)
# Words that let a student rule out an option without knowing the subject.
ABSOLUTE_WORDS = {
    "always", "never", "all", "any", "none", "every", "only", "completely", "entirely", "totally",
    "guarantee", "guarantees", "guaranteed", "eliminate", "eliminates", "eliminating", "impossible",
}
# Common words that give nothing away when the question and the correct option share them.
STOP_WORDS = {
    "about", "also", "best", "both", "does", "each", "from", "have", "into", "more", "most", "must", "should",
    "some", "such", "than", "that", "their", "them", "then", "there", "these", "they", "this", "those", "what",
    "when", "where", "which", "while", "will", "with", "would", "following", "describes", "system", "systems",
    "software",
}
# Words that name the kind of concept: "Which tactic ..." may share them with the answer.
CATEGORY_WORDS = {"tactic", "tactics", "pattern", "patterns", "style", "styles", "quality", "attribute", "attributes"}
MAX_ANSWER_WORDS = 6  # the professor shortened every long answer to its concept name
# Quality attribute names; a wrong option that names a different one is easy to rule out.
QUALITIES = {
    "availability", "deployability", "energy", "integrability", "modifiability", "performance", "safety",
    "security", "testability", "usability", "reliability", "scalability", "maintainability", "portability",
    "interoperability",
}


def split_sentences(value: str) -> list[str]:
    """Sentences, bullet items and blank-line blocks (slide lines and table titles have no full stop)."""
    parts = []
    for block in re.split(r"\n\s*\n", value):
        flat = " ".join(block.split())
        parts += re.split(r"(?<=[.!?])\s+(?=[A-Z“\"•])|\s+(?=•\s)", flat)
    return [part.strip() for part in parts if part.strip()]


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).lower()
    value = re.sub("[‘’]", "'", value)
    value = re.sub("[“”]", '"', value)
    value = re.sub("[–—]", "-", value)
    return re.sub(r"\s+", " ", value).strip(" .,;:\"'")


def clean_option(value: str) -> str:
    """Removes quote marks and punctuation that the model copies from the book around an option, and the word
    "tactic": every option is a tactic, so the word only marks one of them ("Masking tactic" -> "Masking")."""
    value = value.strip(" \t\"'“”‘’,.;:")
    return re.sub(r"\s+tactics?\b", "", value, flags=re.IGNORECASE).strip() or value


def source_case(option: str, context: str) -> str:
    """An option as the source writes it ("mvc" -> "MVC", "publish subscribe" -> "Publish-Subscribe");
    an all-lower-case option that the source does not contain gets a capital first letter."""
    words = re.findall(r"[A-Za-z0-9]+", option)
    if not words:
        return option
    found = re.search(r"\b" + r"[\s\-/]+".join(map(re.escape, words)) + r"\b", context, re.IGNORECASE)
    if found:  # the source's capitals, the option's own hyphens and spaces
        cased = iter(re.findall(r"[A-Za-z0-9]+", found.group()))
        option = re.sub(r"[A-Za-z0-9]+", lambda _: next(cased), option)
    else:  # word by word: an acronym the source writes in capitals ("Soa" -> "SOA")
        option = re.sub(r"[A-Za-z]{2,5}", lambda m: m.group().upper()
                        if re.search(rf"\b{m.group().upper()}\b", context) else m.group(), option)
    return option[0].upper() + option[1:] if option.islower() else option


def _words(value: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", normalize(value))


def _content_words(value: str) -> list[str]:
    return [word for word in _words(value) if len(word) >= 4 and word not in STOP_WORDS]


def _same_root(a: str, b: str) -> bool:
    # "likely" and "likelihood" share a root, and so do "mask" and "masking"
    return a[:5] == b[:5] if min(len(a), len(b)) >= 5 else a.startswith(b) or b.startswith(a)


def _is_quality(value: str) -> bool:
    # the answer itself is a quality attribute, such as "Availability" or "Energy efficiency"
    return len(_words(value)) <= 3 and bool(QUALITIES & set(_words(value)))


# "Which tactic ...", "Which availability tactic ...", "which pattern is suitable ..."
ASKS_FOR_DESIGN = re.compile(r"\bwhich\s+(?:[a-z-]+\s+){0,2}(?:tactics?|patterns?)\b", re.IGNORECASE)


def wrong_kind(question: str, answer: str) -> bool:
    """The question asks for a tactic or pattern, but the answer only names a quality attribute (#83: "Which
    tactic is used to manage how the system uses time and resources ...?" answered "Performance")."""
    words = set(_words(answer)) - {"efficiency"}
    return bool(ASKS_FOR_DESIGN.search(question)) and bool(words) and words <= QUALITIES


def answer_in_question(question: str, correct: str) -> bool:
    """True when every word of the answer already appears in the question, perhaps in another form."""
    words, asked = _content_words(correct), _content_words(question)
    return bool(words) and all(any(_same_root(word, other) for other in asked) for word in words)


def echo_words(question: str, correct: str, ignore: frozenset[str] = frozenset()) -> list[str]:
    """Key words of the correct answer that the question already uses, perhaps in another form
    ("retrying the operation" -> "Retry"). The professor rejected questions that give the answer away so.
    `ignore`: the topic's own words, such as "layer" in questions about the layers of the layered pattern."""
    asked = _content_words(question)
    return [word for word in _content_words(correct)
            if word not in CATEGORY_WORDS and not any(_same_root(word, other) for other in ignore)
            and any(_same_root(word, other) for other in asked)]


GENERIC_NAME_WORDS = {"pattern", "patterns", "architecture", "architectural", "style", "design", "the"}


def name_key(value: str) -> tuple[str, ...]:
    """A concept's name without generic words: "Pub/Sub Architectural" and "Pub-Sub" -> ("pub", "sub")."""
    return tuple(word for word in _words(value) if word not in GENERIC_NAME_WORDS)


def topic_words(topic: str) -> frozenset[str]:
    return frozenset(_content_words(topic))


SAME_OPTIONS = 4  # of five: Layered #94 and #96 shared four, and the reviewer noted that every Layered question
#                   had the same options (16 Dec); three shared options were common and drew no comment


def same_options(options: list[str], earlier: list[tuple[str, list[str]]]) -> str | None:
    """The first earlier question of the topic (its label) whose options are nearly the same as these."""
    mine = {normalize(option) for option in options}
    return next((label for label, others in earlier
                 if len(mine & {normalize(option) for option in others}) >= SAME_OPTIONS), None)


def _is_similar(first: str, second: str) -> bool:
    a, b = _words(first), _words(second)
    shared = sum(block.size for block in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())
    longer = max(len(a), len(b))
    # one word swapped, or the same sentence frame with a different ending
    return (longer >= 3 and longer - shared <= 1) or (shared >= 5 and 2 * shared >= longer)


def _repeats_question(option: str, question: str) -> bool:
    return bool(normalize(option)) and re.search(rf"\b{re.escape(normalize(option))}\b", normalize(question)) is not None


def wrong_option_problem(
    option: str, correct: str, question: str, others: list[str],
    context: str = "", example_options: frozenset[str] = frozenset(),
) -> str | None:
    """Checks one wrong option against the question, the correct answer and the options already chosen."""
    if not normalize(option):
        return "an option is empty"
    if normalize(option) in {normalize(other) for other in [correct, *others]}:
        return "two options are the same"
    if ABOVE.search(option):
        return 'never use "all of the above" or "none of the above"'
    similar = next((other for other in [correct, *others] if _is_similar(option, other)), None)
    if similar:
        return f'options "{similar}" and "{option}" are nearly the same sentence; word every option differently'
    if _repeats_question(option, question):
        return f'the option "{option}" only repeats words from the question'
    if normalize(option) in example_options and normalize(option) not in normalize(context):
        return f'the option "{option}" is copied from the style example; use concepts from the context'
    if not _is_quality(correct):
        other = sorted((QUALITIES & set(_words(option))) - set(_words(question)))
        if other:
            return f'the wrong option "{option}" names another quality ({other[0]}), so it is easy to rule out'
    if not ABSOLUTE_WORDS & set(_words(correct)):
        found = sorted(ABSOLUTE_WORDS & set(_words(option)))
        if found:
            return f'the wrong option "{option}" says "{found[0]}"; absolute words make an option easy to rule out'
    return None


def giveaway_word(question: str, correct: str, wrong: list[str]) -> str | None:
    """A word that the question and only the correct option share; students can match it without knowing the subject."""
    asked = _content_words(question)
    wrong_words = [word for option in wrong for word in _content_words(option)]
    return next((word for word in _content_words(correct)
                 if any(_same_root(word, other) for other in asked)
                 and not any(_same_root(word, other) for other in wrong_words)), None)


def option_problems(
    draft: McqDraft, context: str = "", example_options: frozenset[str] = frozenset(), strict: bool = True
) -> Iterator[str]:
    """Yields option flaws that let a student guess the answer without knowing the subject."""
    normalized = [normalize(option) for option in draft.options]
    if len(set(normalized)) != len(normalized):
        yield "two options are the same"
        return
    if normalize(draft.answer) not in normalized:
        yield "answer is not one of the options"
        return
    correct = draft.options[normalized.index(normalize(draft.answer))]
    wrong = [option for option in draft.options if option != correct]
    for index, option in enumerate(wrong):
        problem = wrong_option_problem(option, correct, draft.question, wrong[:index], context, example_options)
        if problem:
            yield problem
            break
    # checks that need the whole set
    if _repeats_question(correct, draft.question):
        yield f'the option "{correct}" only repeats words from the question'
    clue = giveaway_word(draft.question, correct, wrong) if strict else None  # not strict: a warning instead
    if clue:
        yield f'only the correct option repeats "{clue}" from the question'
    longest_wrong = max(len(_words(option)) for option in wrong)
    if len(_words(correct)) >= 1.5 * longest_wrong and len(_words(correct)) - longest_wrong >= 4:
        yield "the correct option is much longer than the others; make all options similar in length"
    elif strict and len(_words(correct)) >= longest_wrong + 2:  # not strict: a warning instead
        yield "the correct option is longer than every wrong option, which gives it away; make them similar in length"


def find_problem(
    draft: DraftBase, sentence_count: int, context: str = "", example_options: frozenset[str] = frozenset(),
    strict: bool = True, ignore: frozenset[str] = frozenset(),
) -> str | None:
    if any(not 1 <= number <= sentence_count for number in draft.evidence_sentences):
        return f"evidence_sentences must be between 1 and {sentence_count}"
    if not draft.question.strip() or not draft.answer.strip():
        return "question or answer is empty"
    options = draft.options if isinstance(draft, McqDraft) else []
    match = REFERS_TO_SOURCE.search("\n".join([draft.question, draft.answer, *options]))
    if match:
        return f'do not write "{match.group()}"; explain the subject itself instead'
    if isinstance(draft, McqStem) and len(_words(draft.answer)) > MAX_ANSWER_WORDS:
        return f"the answer must be only the concept's short name, at most {MAX_ANSWER_WORDS} words"
    if isinstance(draft, McqStem) and wrong_kind(draft.question, draft.answer):
        return ("the question asks for a tactic or pattern, but the answer is a quality attribute; the answer must "
                "be the kind of concept the question asks for")
    if isinstance(draft, McqStem) and not isinstance(draft, McqDraft) and strict:  # not strict: a warning instead
        echoed = echo_words(draft.question, draft.answer, ignore)
        if echoed:
            return (f"the question uses the answer's words ({', '.join(echoed)}), which gives it away; "
                    "describe the concept by what it does or when it is needed, in other words")
    if isinstance(draft, McqDraft):
        return next(option_problems(draft, context, example_options, strict), None)
    return None
