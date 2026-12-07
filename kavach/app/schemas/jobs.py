"""Background job models: what a client sends to start slow work, and what
it gets back when it asks how that work is going.

POST /v1/reports answers 202 Accepted with a job, straight away. The client
then polls GET /v1/jobs/{job_id} until the status is `succeeded` or
`dead_letter`.
"""

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.requests import ID_PATTERN, StrictModel


class JobStatus(str, Enum):
    queued = "queued"  # waiting for the worker (first try, or a retry after backoff)
    running = "running"  # the worker has it right now
    succeeded = "succeeded"  # done; `result` holds the output
    dead_letter = "dead_letter"  # gave up; `last_error` says why. Needs a human.


class ReportRequest(StrictModel):
    """Body of POST /v1/reports: build an explanation report in the background."""

    transaction_id: str = Field(min_length=4, max_length=64, pattern=ID_PATTERN)
    max_reasons: int = Field(default=3, ge=1, le=5)


class JobResponse(BaseModel):
    job_id: str
    kind: str
    status: JobStatus
    attempts: int
    max_attempts: int
    result: dict[str, Any] | None = None
    last_error: str | None = None
