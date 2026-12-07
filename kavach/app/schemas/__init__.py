"""Schemas: the shapes of data coming in and going out of the API.

Import from here (`from app.schemas import ScoreRequest`), not from the
submodules, so files can move inside this package without breaking callers.
"""

from app.schemas.decisions import (
    Decision,
    Evidence,
    ExplanationResponse,
    Outcome,
    Reason,
    Signal,
    SignalCode,
)
from app.schemas.jobs import JobResponse, JobStatus, ReportRequest
from app.schemas.requests import (
    ExplainRequest,
    Location,
    MerchantCategory,
    PaymentChannel,
    ScoreRequest,
    StrictModel,
)
from app.schemas.responses import HealthResponse, StatusResponse

__all__ = [
    "Decision",
    "Evidence",
    "ExplanationResponse",
    "Outcome",
    "Reason",
    "Signal",
    "SignalCode",
    "ExplainRequest",
    "HealthResponse",
    "JobResponse",
    "JobStatus",
    "Location",
    "MerchantCategory",
    "PaymentChannel",
    "ReportRequest",
    "ScoreRequest",
    "StatusResponse",
    "StrictModel",
]
