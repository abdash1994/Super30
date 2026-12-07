"""Version 1 of the public KAVACH API.

Everything a client depends on lives under /v1. Breaking changes go in a new
router (v2.py) mounted at /v2, so existing clients keep working.

Routes here stay thin: no business logic, just a call into app.services.
"""

from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Response

from app.schemas import (
    ExplainRequest,
    ExplanationResponse,
    JobResponse,
    ReportRequest,
    StatusResponse,
)
from app.schemas.requests import ID_PATTERN
from app.services import background
from app.services import decisions as decision_service
from app.services import explainer
from app.services import status as status_service
from app.services.idempotency import IdempotencyConflict

API_VERSION = "v1"

router = APIRouter(tags=["v1"])


@router.get("/status", response_model=StatusResponse)
def status() -> StatusResponse:
    """Tell a client which service and API version it is talking to."""
    return status_service.status(API_VERSION)


@router.post("/explain", response_model=ExplanationResponse)
def explain(request: ExplainRequest) -> ExplanationResponse:
    """Explain a past decision in plain English, with the evidence behind it."""
    decision = decision_service.store.get(request.transaction_id)
    if decision is None:
        raise HTTPException(
            status_code=404,
            detail=f"No decision found for transaction_id {request.transaction_id}",
        )
    return explainer.explain(decision, max_reasons=request.max_reasons)


IdempotencyKey = Annotated[
    str,
    Header(
        min_length=8,
        max_length=128,
        pattern=ID_PATTERN,
        description="Any unique string per logical request, e.g. a UUID. "
        "Send the same value when you retry, and the job is created only once.",
    ),
]


@router.post("/reports", status_code=202, response_model=JobResponse)
def create_report(request: ReportRequest, response: Response, idempotency_key: IdempotencyKey) -> JobResponse:
    """Start building an explanation report in the background. Answers at once
    with a job to poll. Retries with the same Idempotency-Key return the same job."""
    if decision_service.store.get(request.transaction_id) is None:
        raise HTTPException(
            status_code=404,
            detail=f"No decision found for transaction_id {request.transaction_id}",
        )
    try:
        job_id, replayed = background.idempotency.run(
            scope="POST /v1/reports",
            key=idempotency_key,
            body=request.model_dump(mode="json"),
            create=lambda: background.queue.enqueue(
                background.EXPLANATION_REPORT, request.model_dump(mode="json")
            ).id,
        )
    except IdempotencyConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    response.headers["Location"] = f"/v1/jobs/{job_id}"
    response.headers["Idempotent-Replayed"] = "true" if replayed else "false"
    return background.describe(background.queue.get(job_id))


@router.get("/jobs/dead-letter", response_model=list[JobResponse])
def dead_letter_jobs() -> list[JobResponse]:
    """Jobs that gave up, with the last error. Someone needs to look at these."""
    return [background.describe(job) for job in background.queue.dead_letters()]


@router.get("/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str) -> JobResponse:
    """How a background job is going: queued, running, succeeded or dead_letter."""
    job = background.queue.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"No job {job_id}")
    return background.describe(job)
