"""POST /v1/reports, GET /v1/jobs/{id} and GET /v1/jobs/dead-letter.

Each test gets a fresh queue and idempotency store, and runs the worker step
by hand with `queue.run_due()`, so results do not depend on thread timing.
"""

import time

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import background
from app.services import decisions as decision_service
from app.services.idempotency import IdempotencyStore
from app.services.jobs import JobQueue, Worker

DEMO = decision_service.DEMO_TRANSACTION_ID
client = TestClient(app)  # no `with`: the worker thread is not started here


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    queue = JobQueue(background.HANDLERS, max_attempts=3, base_backoff_seconds=0)
    monkeypatch.setattr(background, "queue", queue)
    monkeypatch.setattr(background, "worker", Worker(queue, poll_interval_seconds=0.01))
    monkeypatch.setattr(background, "idempotency", IdempotencyStore())
    return queue


def post_report(key="report-key-0001", body=None):
    return client.post(
        "/v1/reports",
        json=body if body is not None else {"transaction_id": DEMO},
        headers={"Idempotency-Key": key},
    )


def test_post_answers_202_with_a_queued_job():
    response = post_report()
    assert response.status_code == 202
    job = response.json()
    assert job["status"] == "queued"
    assert job["kind"] == "explanation_report"
    assert job["attempts"] == 0
    assert job["result"] is None
    assert response.headers["Location"] == f"/v1/jobs/{job['job_id']}"
    assert response.headers["Idempotent-Replayed"] == "false"


def test_job_result_matches_the_explain_endpoint(fresh_state):
    job_id = post_report(body={"transaction_id": DEMO, "max_reasons": 2}).json()["job_id"]
    fresh_state.run_due()

    job = client.get(f"/v1/jobs/{job_id}").json()
    assert job["status"] == "succeeded"
    assert job["attempts"] == 1
    direct = client.post("/v1/explain", json={"transaction_id": DEMO, "max_reasons": 2}).json()
    assert job["result"] == direct


def test_retry_with_same_key_returns_the_same_job(fresh_state):
    first = post_report()
    second = post_report()
    assert second.status_code == 202
    assert second.json()["job_id"] == first.json()["job_id"]
    assert second.headers["Idempotent-Replayed"] == "true"
    assert fresh_state.run_due() == 1  # only one job was ever created


def test_replay_after_completion_shows_the_finished_job(fresh_state):
    post_report()
    fresh_state.run_due()
    replay = post_report().json()
    assert replay["status"] == "succeeded"


def test_new_key_creates_a_new_job():
    a = post_report(key="report-key-aaaa").json()["job_id"]
    b = post_report(key="report-key-bbbb").json()["job_id"]
    assert a != b


def test_same_key_different_body_is_409():
    post_report(body={"transaction_id": DEMO, "max_reasons": 1})
    response = post_report(body={"transaction_id": DEMO, "max_reasons": 2})
    assert response.status_code == 409
    assert "different request body" in response.json()["detail"]


def test_missing_idempotency_key_is_422():
    response = client.post("/v1/reports", json={"transaction_id": DEMO})
    assert response.status_code == 422


@pytest.mark.parametrize("bad_key", ["short", "has spaces in it", "x" * 129, "semi;colon-key"])
def test_malformed_idempotency_key_is_422(bad_key):
    assert post_report(key=bad_key).status_code == 422


def test_unknown_transaction_is_404_and_creates_no_job(fresh_state):
    response = post_report(body={"transaction_id": "txn_nope_404"})
    assert response.status_code == 404
    assert fresh_state.run_due() == 0


def test_unknown_job_is_404():
    assert client.get("/v1/jobs/job_does_not_exist").status_code == 404


def test_failing_job_ends_up_in_dead_letter(monkeypatch, fresh_state):
    def always_times_out(payload):
        raise TimeoutError("report renderer timed out")

    queue = JobQueue({background.EXPLANATION_REPORT: always_times_out}, max_attempts=3, base_backoff_seconds=0)
    monkeypatch.setattr(background, "queue", queue)

    job_id = post_report().json()["job_id"]
    for _ in range(5):
        queue.run_due()

    job = client.get(f"/v1/jobs/{job_id}").json()
    assert job["status"] == "dead_letter"
    assert job["attempts"] == 3
    assert "TimeoutError" in job["last_error"]

    dead = client.get("/v1/jobs/dead-letter").json()
    assert [j["job_id"] for j in dead] == [job_id]


def test_dead_letter_is_empty_when_all_is_well():
    assert client.get("/v1/jobs/dead-letter").json() == []


def test_routes_are_versioned_and_documented():
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/v1/reports", "/v1/jobs/{job_id}", "/v1/jobs/dead-letter"} <= set(paths)
    assert client.post("/reports", json={}).status_code == 404


def test_worker_starts_with_the_server_and_finishes_the_job():
    # `with TestClient` runs the app's startup and shutdown, like uvicorn does.
    with TestClient(app) as live:
        assert background.worker.running
        job_id = live.post(
            "/v1/reports",
            json={"transaction_id": DEMO},
            headers={"Idempotency-Key": "live-worker-0001"},
        ).json()["job_id"]
        deadline = time.monotonic() + 5
        status = None
        while time.monotonic() < deadline:
            status = live.get(f"/v1/jobs/{job_id}").json()["status"]
            if status == "succeeded":
                break
            time.sleep(0.05)
        assert status == "succeeded"
    assert not background.worker.running
