# Background jobs and idempotency keys

## The problem

Some work is too slow to do while a client waits on an HTTP request: building
a report, calling a partner bank's API, re-scoring a batch. If the request
stays open, the client times out, retries, and the work runs twice.

Two pieces fix that:

1. **A background worker.** The route puts a job on a queue and answers
   `202 Accepted` straight away. A worker thread does the work. The client
   polls `GET /v1/jobs/{job_id}`.
2. **An idempotency key.** The client sends an `Idempotency-Key` header on
   `POST /v1/reports`. If the response is lost and it retries with the same
   key, it gets the same job back instead of a second one.

## Try it

```bash
uvicorn app.main:app --reload
# start a report (run this twice: same job_id, second time Idempotent-Replayed: true)
curl -i -X POST http://127.0.0.1:8000/v1/reports \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-key-0001' \
  -d '{"transaction_id": "txn_demo_0001"}'
# then poll the job (use the job_id from the response)
curl http://127.0.0.1:8000/v1/jobs/<job_id>
```

## Job life cycle

```
queued --worker picks it up--> running --ok--> succeeded
   ^                              |
   |  temporary error and         |  PermanentJobError, or the
   |  tries left: wait 1s, 2s...  |  last try failed
   +------------------------------+-------------------> dead_letter
```

| Rule | Value | Why |
| --- | --- | --- |
| Tries per job | 3 | Enough to ride out a blip; few enough that a broken partner is noticed quickly |
| Backoff | 1s, then 2s (doubles) | Gives a struggling dependency room to recover instead of hammering it |
| Permanent errors | Straight to dead-letter | Retrying a report for a transaction that does not exist can never work |
| Dead-letter jobs | Kept, listed at `GET /v1/jobs/dead-letter` | A failure someone can see beats one that silently vanishes |

## Idempotency rules

| Situation | Answer |
| --- | --- |
| New key | 202, new job, `Idempotent-Replayed: false` |
| Same key, same body | 202, the same job (whatever state it is in now), `Idempotent-Replayed: true` |
| Same key, different body | 409 Conflict: a client bug, so we refuse rather than guess |
| No key, or a malformed one | 422: the header is required on this endpoint |
| Key older than 24 hours | Treated as new |

The body is compared by a SHA-256 hash of its JSON with sorted keys, so field
order and spacing do not matter.

## Why it matters to a business

A payment-risk client retries on every timeout. Without idempotency, a flaky
mobile network turns one report request into five jobs, five times the cost,
and five rows in an audit log that someone has to reconcile. With it, a retry
is free and safe, so the client can retry aggressively and the experience
stays fast. The dead-letter list turns "it sometimes doesn't work" into a
named job with an error message that support can act on.

## Trade-offs I accepted

- **Jobs and keys live in memory.** A restart loses queued jobs and forgets
  keys. That is acceptable while KAVACH runs as one process with demo data
  (ADR 0001, monolith first). The queue and store each sit behind one small
  class, so moving them to Postgres or Redis changes two files, not the
  routes. Revisit when we run more than one instance or a lost job costs money.
- **The worker is a thread in the API process**, not a separate service such as
  Celery. No broker to run, deploy or monitor; the cost is that a very
  CPU-heavy job would slow the API down. Today's jobs are light.
- **Keys are scoped per endpoint, not per client.** There is no
  authentication yet, so two clients choosing the same key would collide. Once
  API keys exist, the scope becomes "client + endpoint".
- **The key lock is held while the job is enqueued.** That guarantees two
  identical requests arriving together make exactly one job, and is cheap
  because enqueueing takes microseconds. It would not be acceptable if the
  guarded work were slow.
