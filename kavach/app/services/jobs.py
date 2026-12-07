"""A small in-process job queue with retries, backoff and a dead-letter list.

Slow work (building a report, calling a slow partner API) should not hold an
HTTP request open. A route puts a job on the queue and answers at once; a
worker thread picks it up.

Failure rules:
- A handler that raises `PermanentJobError` goes straight to dead-letter:
  retrying a job for a transaction that does not exist will never help.
- Any other exception is treated as temporary (a timeout, a busy database).
  The job is retried after a backoff that doubles each time (1s, 2s, 4s...)
  until `max_attempts` is used up, then it goes to dead-letter.
- Dead-letter jobs are kept, not dropped, so someone can see what failed.

Jobs live in memory, so a restart loses queued work. That is the trade-off
for having no extra infrastructure yet (see docs/background-jobs.md).
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field, replace
from typing import Any, Callable

from app.schemas.jobs import JobStatus

Handler = Callable[[dict[str, Any]], dict[str, Any]]
Clock = Callable[[], float]


class PermanentJobError(Exception):
    """Raise from a handler when retrying cannot succeed."""


@dataclass
class Job:
    id: str
    kind: str
    payload: dict[str, Any]
    max_attempts: int
    available_at: float  # the worker will not pick it up before this time
    status: JobStatus = JobStatus.queued
    attempts: int = 0
    result: dict[str, Any] | None = None
    last_error: str | None = None
    errors: list[str] = field(default_factory=list)


class JobQueue:
    def __init__(
        self,
        handlers: dict[str, Handler],
        *,
        max_attempts: int = 3,
        base_backoff_seconds: float = 1.0,
        clock: Clock = time.monotonic,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self._handlers = dict(handlers)
        self.max_attempts = max_attempts
        self.base_backoff_seconds = base_backoff_seconds
        self._clock = clock
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def enqueue(self, kind: str, payload: dict[str, Any]) -> Job:
        if kind not in self._handlers:
            raise ValueError(f"no handler for job kind {kind!r}")
        job = Job(
            id=f"job_{uuid.uuid4().hex}",
            kind=kind,
            payload=dict(payload),
            max_attempts=self.max_attempts,
            available_at=self._clock(),
        )
        with self._lock:
            self._jobs[job.id] = job
            return self._snapshot(job)

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return self._snapshot(job) if job else None

    def dead_letters(self) -> list[Job]:
        with self._lock:
            return [self._snapshot(j) for j in self._jobs.values() if j.status is JobStatus.dead_letter]

    def backoff_seconds(self, attempt: int) -> float:
        """Wait before retry number `attempt` (1-based): 1x, 2x, 4x the base."""
        return self.base_backoff_seconds * (2 ** (attempt - 1))

    def run_due(self) -> int:
        """Run every job that is due now, once each. Returns how many ran."""
        ran = 0
        while (job := self._claim_next()) is not None:
            self._execute(job)
            ran += 1
        return ran

    def _claim_next(self) -> Job | None:
        now = self._clock()
        with self._lock:
            due = [
                j for j in self._jobs.values()
                if j.status is JobStatus.queued and j.available_at <= now
            ]
            if not due:
                return None
            job = min(due, key=lambda j: j.available_at)
            job.status = JobStatus.running
            job.attempts += 1
            return job

    def _execute(self, job: Job) -> None:
        handler = self._handlers[job.kind]
        try:
            result = handler(dict(job.payload))
        except PermanentJobError as exc:
            self._fail(job, f"permanent: {exc}", retry=False)
        except Exception as exc:  # anything else is assumed temporary
            self._fail(job, f"{type(exc).__name__}: {exc}", retry=True)
        else:
            with self._lock:
                job.status = JobStatus.succeeded
                job.result = result
                job.last_error = None

    def _fail(self, job: Job, message: str, *, retry: bool) -> None:
        with self._lock:
            job.errors.append(message)
            job.last_error = message
            if retry and job.attempts < job.max_attempts:
                job.status = JobStatus.queued
                job.available_at = self._clock() + self.backoff_seconds(job.attempts)
            else:
                job.status = JobStatus.dead_letter

    @staticmethod
    def _snapshot(job: Job) -> Job:
        # Callers get a copy, so they never see a job change under them.
        return replace(job, payload=dict(job.payload), errors=list(job.errors))


class Worker:
    """Runs `queue.run_due()` on a background thread until stopped."""

    def __init__(self, queue: JobQueue, poll_interval_seconds: float = 0.2) -> None:
        self.queue = queue
        self.poll_interval_seconds = poll_interval_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="kavach-worker", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout)

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def _loop(self) -> None:
        while not self._stop.is_set():
            self.queue.run_due()
            self._stop.wait(self.poll_interval_seconds)
