import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from app.db import get_engine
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
    id: str
    status: Literal["queued", "running", "done", "failed"] = "queued"
    requested: int
    question_ids: list[int] = []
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
