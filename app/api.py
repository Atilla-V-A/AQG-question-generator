import logging
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

from app.db import get_engine
from app.generation.jobs import GenerateRequest, Job, get_job, start_job
from app.generation.repository import list_questions, review_question
from app.generation.schemas import Difficulty, QuestionType
from app.review_export import write_review_file
from app.review_store import store_review
from app.sources import list_sources, unknown_documents

logger = logging.getLogger("app.api")
router = APIRouter()
ReviewStatus = Literal["pending", "approved", "rejected"]
RejectReason = Literal["weak_options", "similar_options", "two_correct", "not_proven", "unclear",
                       "wrong_topic", "wrong_level", "duplicate", "trivial", "other"]


class Review(BaseModel):
    status: ReviewStatus
    difficulty: Difficulty | None = None  # empty keeps the current level
    reason: RejectReason | None = None  # required when rejecting
    comment: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def reason_fits_status(self) -> "Review":
        self.comment = (self.comment or "").strip() or None
        if self.status == "rejected" and self.reason is None:
            raise ValueError("a rejection needs a reason")
        if self.status != "rejected" and self.reason is not None:
            raise ValueError("only a rejection has a reason")
        if self.reason == "other" and self.comment is None:
            raise ValueError("the reason 'other' needs a comment")
        return self


@router.get("/sources")
def sources() -> list[dict]:
    """The documents questions can be written from; their ids go in `documents` when generating."""
    return list_sources(get_engine())


@router.post("/questions/generate", status_code=202)
def generate(request: GenerateRequest) -> Job:
    missing = unknown_documents(get_engine(), request.documents or [])
    if missing:  # checked here too, so a wrong id is a 422 and not a failed job
        raise HTTPException(422, f"No document with id {', '.join(map(str, missing))}.")
    return start_job(request)


@router.get("/jobs/{job_id}")
def job_status(job_id: str) -> Job:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(404, "No such job.")
    return job


@router.get("/questions")
def questions(
    status: ReviewStatus = "approved", type: QuestionType | None = None, limit: int = Query(50, ge=1, le=200)
) -> list[dict]:
    return list_questions(get_engine(), status, type, limit)


@router.patch("/questions/{question_id}")
def review(question_id: int, body: Review) -> dict[str, str]:
    if not review_question(get_engine(), question_id, body.status, body.difficulty, body.reason, body.comment):
        raise HTTPException(404, "No such question.")
    try:
        store_review(get_engine(), question_id)  # the separate review store follows every decision
    except Exception:  # e.g. Ollama not running for the embedding; the review itself is saved
        logger.exception("could not update the review store for question %s", question_id)
    try:
        write_review_file(get_engine())  # the reviewed file always matches the database
    except OSError:
        logger.exception("could not write the reviewed file")  # the review itself is saved
    return {"status": body.status}
