import logging
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from app.db import get_engine
from app.embed import embed_pending_chunks
from app.ingest.load import save_book, save_deck
from app.ingest.pdf_loader import PdfTextError
from app.ingest.repository import DuplicateDocumentError
from app.generation.generator import OffTopicError, generate_questions
from app.generation.repository import save_question
from app.generation.schemas import DifficultyChoice, QuestionType

logger = logging.getLogger("app.jobs")


class GenerateRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=200)
    type: QuestionType
    difficulty: DifficultyChoice = "mix"
    count: int = Field(default=1, ge=1, le=10)
    source: Literal["book", "slides"] | None = None  # None: both
    documents: list[int] | None = Field(default=None, max_length=50)  # only these documents (GET /sources)


class Job(BaseModel):
    """A generation run (questions requested and saved) or an added PDF (the document it became)."""
    id: str
    status: Literal["queued", "running", "done", "failed"] = "queued"
    requested: int = 0
    question_ids: list[int] = []
    document_id: int | None = None
    message: str | None = None


# Job status lives in memory only; saved questions are in SQL Server.
_jobs: dict[str, Job] = {}
_worker = ThreadPoolExecutor(max_workers=1)  # one model, so one job at a time


def start_job(request: GenerateRequest) -> Job:
    job = Job(id=uuid4().hex, requested=request.count)
    _jobs[job.id] = job
    _worker.submit(_run, job, request)
    return job


def get_job(job_id: str) -> Job | None:
    return _jobs.get(job_id)


def start_source_job(path: Path, kind: str, pages: tuple[int | None, int | None] = (None, None),
                     title: str | None = None) -> Job:
    """Reads, saves and embeds an uploaded PDF in the same queue as generation (one model job at a time).
    `path` is in a temporary folder of its own, which is deleted afterwards. `pages` and `title`: a book only."""
    job = Job(id=uuid4().hex, message=f"Waiting to read {path.name}")
    _jobs[job.id] = job
    _worker.submit(_load_source, job, path, kind, pages, title)
    return job


def _load_source(job: Job, path: Path, kind: str, pages: tuple[int | None, int | None], title: str | None) -> None:
    job.status, job.message = "running", f"Reading {path.name}"
    try:
        try:
            job.document_id, chunks = save_book(path, *pages, title) if kind == "book" else save_deck(path)
        except (PdfTextError, DuplicateDocumentError, ValueError) as error:
            job.status, job.message = "failed", str(error)
            return
        except Exception:
            logger.exception("could not read %s", path.name)
            job.status, job.message = "failed", "could not read the PDF, see the server log"
            return
        job.message = f"Saved as document {job.document_id}; embedding {chunks} parts"
        try:
            embed_pending_chunks(lambda done, total: setattr(job, "message", f"Embedding: {done} of {total} parts"))
        except Exception:  # the document is saved; `python -m app.embed` finishes the work later
            logger.exception("could not embed document %s", job.document_id)
            job.status = "failed"
            job.message = (f"Saved as document {job.document_id}, but not embedded (is Ollama running?). "
                           "Run `python -m app.embed`.")
            return
        job.status, job.message = "done", f"Added as document {job.document_id} with {chunks} parts"
    finally:
        shutil.rmtree(path.parent, ignore_errors=True)


def _run(job: Job, request: GenerateRequest) -> None:
    job.status = "running"
    try:
        for item in generate_questions(request.topic, request.type, request.count, request.difficulty,
                                       request.source, documents=request.documents):
            job.question_ids.append(save_question(get_engine(), item, "on_demand"))
    except (OffTopicError, ValueError) as error:
        job.status, job.message = "failed", str(error)
    except Exception:
        logger.exception("job %s failed", job.id)
        job.status, job.message = "failed", "internal error, see the server log"
    else:
        if len(job.question_ids) < request.count:
            job.message = f"Only {len(job.question_ids)} of {request.count} questions passed the checks."
        job.status = "done"
