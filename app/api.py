import logging
import shutil
import tempfile
from pathlib import Path, PureWindowsPath
from typing import Annotated, Literal

from fastapi import APIRouter, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, model_validator

from app.db import get_engine
from app.generation.jobs import GenerateRequest, Job, get_job, start_job, start_source_job
from app.ingest.load import file_hash, stored_as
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


MAX_UPLOAD_MB = 200


@router.post("/sources", status_code=202)
def add_source(
    file: UploadFile,
    kind: Annotated[Literal["book", "slides"], Form()] = "slides",
    pages: Annotated[str | None, Form(max_length=20)] = None,
    title: Annotated[str | None, Form(max_length=400)] = None,
) -> Job:
    """Adds a PDF. It is read, saved and embedded in the background; GET /jobs/{id} shows the progress.
    For a book, `pages` ("16-478") limits it to those PDF pages and `title` replaces the PDF's own title."""
    name = PureWindowsPath(file.filename or "").name  # the file name only, whichever separator the browser used
    if not name.lower().endswith(".pdf"):
        raise HTTPException(422, "Only PDF files can be added.")
    first_last: tuple[int | None, int | None] = (None, None)
    if pages and pages.strip():
        if kind != "book":
            raise HTTPException(422, "A page range is only for a book.")
        first, _, last = pages.strip().partition("-")
        try:
            first_last = (int(first), int(last or first))
        except ValueError:
            raise HTTPException(422, "Pages: use FIRST-LAST, for example 16-478.") from None
    folder = Path(tempfile.mkdtemp(prefix="aqg-upload-"))  # deleted by the job, or below on a refusal
    path = folder / name
    try:
        size = 0
        with path.open("wb") as copy:
            while block := file.file.read(1 << 20):
                size += len(block)
                if size > MAX_UPLOAD_MB << 20:
                    raise HTTPException(413, f"The file is larger than {MAX_UPLOAD_MB} MB.")
                copy.write(block)
        with path.open("rb") as pdf:
            if pdf.read(5) != b"%PDF-":
                raise HTTPException(422, f"{name} is not a PDF.")
        existing = stored_as(file_hash(path))
        if existing is not None:
            raise HTTPException(409, f"{name} is already loaded, as document {existing}.")
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    book_title = ((title or "").strip() or None) if kind == "book" else None
    return start_source_job(path, kind, first_last, book_title)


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
