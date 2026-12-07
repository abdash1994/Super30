"""The job queue: retries with backoff, dead-letter, and the worker thread.

A fake clock drives time, so no test sleeps waiting for a backoff.
"""

import time

import pytest

from app.schemas import JobStatus
from app.services.jobs import JobQueue, PermanentJobError, Worker


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def flaky(failures: int):
    """A handler that raises TimeoutError `failures` times, then succeeds."""
    calls = {"n": 0}

    def handler(payload):
        calls["n"] += 1
        if calls["n"] <= failures:
            raise TimeoutError("partner API timed out")
        return {"ok": True, "echo": payload["x"]}

    handler.calls = calls
    return handler


def make_queue(handler, clock, max_attempts=3):
    return JobQueue({"work": handler}, max_attempts=max_attempts, base_backoff_seconds=1.0, clock=clock)


def test_successful_job_runs_once_and_stores_result():
    clock = FakeClock()
    queue = make_queue(flaky(0), clock)
    job = queue.enqueue("work", {"x": 7})
    assert job.status is JobStatus.queued

    assert queue.run_due() == 1
    done = queue.get(job.id)
    assert done.status is JobStatus.succeeded
    assert done.attempts == 1
    assert done.result == {"ok": True, "echo": 7}
    assert queue.run_due() == 0  # nothing left to do


def test_temporary_failure_is_retried_after_backoff():
    clock = FakeClock()
    handler = flaky(1)
    queue = make_queue(handler, clock)
    job = queue.enqueue("work", {"x": 1})

    queue.run_due()
    after_first = queue.get(job.id)
    assert after_first.status is JobStatus.queued
    assert after_first.attempts == 1
    assert "TimeoutError" in after_first.last_error

    # Not due yet: backoff after attempt 1 is 1 second.
    clock.advance(0.5)
    assert queue.run_due() == 0
    clock.advance(0.5)
    assert queue.run_due() == 1

    final = queue.get(job.id)
    assert final.status is JobStatus.succeeded
    assert final.attempts == 2
    assert final.last_error is None
    assert handler.calls["n"] == 2


def test_backoff_doubles_each_attempt():
    queue = make_queue(flaky(0), FakeClock())
    assert [queue.backoff_seconds(a) for a in (1, 2, 3, 4)] == [1, 2, 4, 8]


def test_job_goes_to_dead_letter_after_max_attempts():
    clock = FakeClock()
    handler = flaky(99)
    queue = make_queue(handler, clock, max_attempts=3)
    job = queue.enqueue("work", {"x": 1})

    for _ in range(10):  # plenty of time for every retry
        queue.run_due()
        clock.advance(60)

    dead = queue.get(job.id)
    assert dead.status is JobStatus.dead_letter
    assert dead.attempts == 3
    assert handler.calls["n"] == 3  # never more than max_attempts
    assert len(dead.errors) == 3
    assert [j.id for j in queue.dead_letters()] == [job.id]


def test_permanent_error_skips_retries():
    def handler(payload):
        raise PermanentJobError("no such transaction")

    queue = make_queue(handler, FakeClock())
    job = queue.enqueue("work", {})
    queue.run_due()

    dead = queue.get(job.id)
    assert dead.status is JobStatus.dead_letter
    assert dead.attempts == 1
    assert dead.last_error == "permanent: no such transaction"


def test_unknown_job_kind_is_rejected_at_enqueue():
    queue = make_queue(flaky(0), FakeClock())
    with pytest.raises(ValueError):
        queue.enqueue("does_not_exist", {})


def test_get_returns_a_copy_callers_cannot_change():
    queue = make_queue(flaky(0), FakeClock())
    job = queue.enqueue("work", {"x": 1})
    job.payload["x"] = 999
    job.status = JobStatus.succeeded
    stored = queue.get(job.id)
    assert stored.payload == {"x": 1}
    assert stored.status is JobStatus.queued


def test_unknown_job_id_returns_none():
    assert make_queue(flaky(0), FakeClock()).get("job_missing") is None


def test_max_attempts_must_be_positive():
    with pytest.raises(ValueError):
        JobQueue({"work": flaky(0)}, max_attempts=0)


def test_worker_thread_processes_jobs_and_stops():
    queue = JobQueue({"work": flaky(0)})
    worker = Worker(queue, poll_interval_seconds=0.01)
    worker.start()
    try:
        job = queue.enqueue("work", {"x": 3})
        deadline = time.monotonic() + 5
        while queue.get(job.id).status is not JobStatus.succeeded and time.monotonic() < deadline:
            time.sleep(0.01)
        assert queue.get(job.id).status is JobStatus.succeeded
    finally:
        worker.stop()
    assert not worker.running
