"""The job handlers KAVACH knows about, and the shared queue, worker and
idempotency store the API uses.

Handlers are plain functions: payload in, JSON-ready dict out. They raise
`PermanentJobError` when retrying cannot help.
"""

from typing import Any

from app.schemas.jobs import JobResponse
from app.services import decisions as decision_service
from app.services import explainer
from app.services.idempotency import IdempotencyStore
from app.services.jobs import Job, JobQueue, PermanentJobError, Worker

EXPLANATION_REPORT = "explanation_report"


def build_explanation_report(payload: dict[str, Any]) -> dict[str, Any]:
    """Stand-in for slow work (a PDF, a partner call): explain one decision."""
    decision = decision_service.store.get(payload["transaction_id"])
    if decision is None:
        raise PermanentJobError(f"no decision for transaction_id {payload['transaction_id']}")
    explanation = explainer.explain(decision, max_reasons=payload.get("max_reasons", 3))
    return explanation.model_dump(mode="json")


HANDLERS = {EXPLANATION_REPORT: build_explanation_report}

queue = JobQueue(HANDLERS, max_attempts=3, base_backoff_seconds=1.0)
worker = Worker(queue)
idempotency = IdempotencyStore()


def describe(job: Job) -> JobResponse:
    return JobResponse(
        job_id=job.id,
        kind=job.kind,
        status=job.status,
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        result=job.result,
        last_error=job.last_error,
    )
