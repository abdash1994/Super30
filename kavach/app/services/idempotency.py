"""Idempotency keys: the same POST sent twice does the work once.

Networks drop responses. A client that times out on POST /v1/reports does not
know whether the job was created, so it retries. Without a key, every retry
creates another job. With one, the client sends the same `Idempotency-Key`
header on every retry of the same request, and we hand back the first result.

Rules:
- Same key, same body: return the stored result (a replay). No new work.
- Same key, different body: a client bug. Refuse with a conflict rather than
  guess which request they meant.
- Keys expire after `ttl_seconds` (24 hours by default).

The lock is held while the first request's work runs, so two identical
requests arriving at the same moment still create exactly one job. That is
fine because the work here is only "put a job on the queue", which is fast.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Generic, TypeVar

T = TypeVar("T")

DEFAULT_TTL_SECONDS = 24 * 60 * 60


class IdempotencyConflict(Exception):
    """The key was already used with a different request body."""


@dataclass
class _Entry(Generic[T]):
    fingerprint: str
    value: T
    created_at: float


def fingerprint(body: dict[str, Any]) -> str:
    """Stable hash of a request body: key order and spacing do not matter."""
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


class IdempotencyStore:
    def __init__(
        self, ttl_seconds: float = DEFAULT_TTL_SECONDS, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._entries: dict[tuple[str, str], _Entry[Any]] = {}
        self._lock = threading.Lock()

    def run(self, *, scope: str, key: str, body: dict[str, Any], create: Callable[[], T]) -> tuple[T, bool]:
        """Return (value, replayed). Calls `create` only the first time.

        `scope` keeps keys for different endpoints apart, e.g. "POST /v1/reports".
        """
        fp = fingerprint(body)
        with self._lock:
            self._purge_expired()
            entry = self._entries.get((scope, key))
            if entry is not None:
                if entry.fingerprint != fp:
                    raise IdempotencyConflict(
                        "This Idempotency-Key was already used with a different request body"
                    )
                return entry.value, True
            value = create()
            self._entries[(scope, key)] = _Entry(fp, value, self._clock())
            return value, False

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def _purge_expired(self) -> None:
        cutoff = self._clock() - self.ttl_seconds
        for k in [k for k, e in self._entries.items() if e.created_at <= cutoff]:
            del self._entries[k]
