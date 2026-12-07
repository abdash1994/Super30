"""Idempotency store: same key and body do the work once."""

import threading

import pytest

from app.services.idempotency import IdempotencyConflict, IdempotencyStore, fingerprint

SCOPE = "POST /v1/reports"


class Counter:
    def __init__(self) -> None:
        self.n = 0
        self.lock = threading.Lock()

    def __call__(self) -> str:
        with self.lock:
            self.n += 1
            return f"job_{self.n}"


def test_first_call_creates_and_replay_returns_same_value():
    store, create = IdempotencyStore(), Counter()
    first = store.run(scope=SCOPE, key="key-0001", body={"a": 1}, create=create)
    again = store.run(scope=SCOPE, key="key-0001", body={"a": 1}, create=create)
    assert first == ("job_1", False)
    assert again == ("job_1", True)
    assert create.n == 1


def test_key_order_in_body_does_not_matter():
    assert fingerprint({"a": 1, "b": 2}) == fingerprint({"b": 2, "a": 1})


def test_same_key_with_different_body_is_a_conflict():
    store, create = IdempotencyStore(), Counter()
    store.run(scope=SCOPE, key="key-0001", body={"a": 1}, create=create)
    with pytest.raises(IdempotencyConflict):
        store.run(scope=SCOPE, key="key-0001", body={"a": 2}, create=create)
    assert create.n == 1


def test_different_keys_create_separately():
    store, create = IdempotencyStore(), Counter()
    store.run(scope=SCOPE, key="key-0001", body={"a": 1}, create=create)
    store.run(scope=SCOPE, key="key-0002", body={"a": 1}, create=create)
    assert create.n == 2


def test_same_key_on_another_endpoint_does_not_collide():
    store, create = IdempotencyStore(), Counter()
    store.run(scope=SCOPE, key="key-0001", body={"a": 1}, create=create)
    value, replayed = store.run(scope="POST /v1/other", key="key-0001", body={"b": 1}, create=create)
    assert (value, replayed) == ("job_2", False)


def test_keys_expire_after_ttl():
    now = [0.0]
    store, create = IdempotencyStore(ttl_seconds=60, clock=lambda: now[0]), Counter()
    store.run(scope=SCOPE, key="key-0001", body={"a": 1}, create=create)
    now[0] = 59
    assert store.run(scope=SCOPE, key="key-0001", body={"a": 1}, create=create) == ("job_1", True)
    now[0] = 61
    assert store.run(scope=SCOPE, key="key-0001", body={"a": 1}, create=create) == ("job_2", False)
    assert len(store) == 1


def test_simultaneous_identical_requests_create_one_job():
    store, create = IdempotencyStore(), Counter()
    results = []
    start = threading.Barrier(20)

    def call():
        start.wait()
        results.append(store.run(scope=SCOPE, key="key-race", body={"a": 1}, create=create))

    threads = [threading.Thread(target=call) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert create.n == 1
    assert {value for value, _ in results} == {"job_1"}
    assert sum(1 for _, replayed in results if not replayed) == 1
