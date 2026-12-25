from typing import Literal

from pydantic import BaseModel, Field

QuestionType = Literal["open_ended", "mcq", "true_false", "scenario"]
Difficulty = Literal["very_easy", "easy", "medium", "hard", "very_hard"]
DifficultyChoice = Literal["very_easy", "easy", "medium", "hard", "very_hard", "mix"]  # what a person can request
BloomLevel = Literal["remember", "understand", "apply", "analyze", "evaluate", "create"]


class DraftBase(BaseModel):
    evidence_sentences: list[int] = Field(
        min_length=1, max_length=3, description="Numbers of the one to three context sentences that prove the answer."
    )
    question: str
    bloom_level: BloomLevel


class WrittenDraft(DraftBase):
    answer: str


class McqDraft(DraftBase):
    options: list[str] = Field(min_length=5, max_length=5, description="Five different options without letters.")
    answer: str = Field(description="The correct option, identical to one entry in options.")


class McqStem(DraftBase):
    answer: str = Field(description="The correct answer: only the concept's short name (usually 1-4 words, at most 6), as the context names it.")


class WrongOption(BaseModel):
    option: str
    why_tempting: str  # makes the model think about the student
    why_wrong: str  # must follow from the context


class WrongOptions(BaseModel):
    wrong_options: list[WrongOption] = Field(min_length=6, max_length=8)  # 8 asked, 6 accepted


class RankedChoices(BaseModel):
    """Wrong options chosen from a given list, most tempting first."""
    wrong_options: list[WrongOption] = Field(min_length=4)


class TrueFalseDraft(DraftBase):
    question: str = Field(description="A statement, not a question.")
    answer: Literal["True", "False"]


DRAFT_SCHEMAS: dict[str, type[DraftBase]] = {
    "open_ended": WrittenDraft,
    "scenario": WrittenDraft,
    "mcq": McqStem,  # was McqDraft: the options now come from a second call
    "true_false": TrueFalseDraft,
}


class CorrectOptions(BaseModel):
    correct_options: list[str]


class TrueFalseAnswer(BaseModel):
    answer: Literal["True", "False"]


class Claim(BaseModel):
    claim: str
    closest_evidence: str  # makes the judge look before deciding
    verdict: Literal["supported", "contradicted", "not_stated"]


class ClaimList(BaseModel):
    claims: list[Claim]


class GeneratedQuestion(BaseModel):
    chunk_id: int
    template_id: int
    section_path: str | None
    page_start: int
    page_end: int
    question_type: QuestionType
    question: str
    answer: str
    options: list[str] | None
    explanation: str | None = None  # not generated for now; the evidence is the proof
    check_notes: str | None = None  # soft-rule warnings for the reviewer
    topic: str | None = None  # the topic or LMS heading the question was generated for
    revision_of: int | None = None  # the rejected question this one rewrites
    evidence: str
    difficulty: Difficulty
    bloom_level: BloomLevel
    groundedness: float
    model_name: str
