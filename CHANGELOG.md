# Changelog

One release every Sunday. Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.5.0] - 2026-12-06

Weeks 4 and 5 (Days 21 to 34). There was no v0.4.0: the Day 27 release was skipped, so this release covers both weeks.

### Added

- KAVACH architecture decision record 0001, "Monolith first": one deployable service with module boundaries, the costs accepted, and four measured triggers for splitting a module out. Guarded by `kavach/tests/test_architecture.py` (one FastAPI app, no HTTP between our own modules, one dependency list).
- KAVACH `POST /v1/explain`: a past fraud decision in plain English, biggest reasons first, every number traced to the decision's evidence (#44).
- KAVACH Pydantic request models with Field constraints and a rejection test for every rule (#14).
- Lab 15: agent with an allowlisted file tool and a confirmation step; 6/6 harmful requests stopped, 0 files deleted (#36).
- Lab 19: ticket-triage automation that logs cost per run; 20 tickets cost $0.0368, and a $0.25 budget stops a 200-ticket run after 135 tickets (#40).
- Lab 20: PDF cleaning plus query rewriting; right paragraph found 2/10 on raw text, 5/10 after cleaning, 10/10 with rewriting (#42).

### Changed

- KAVACH build number is now 0.5.0 (it had stayed at 0.1.0 since the scaffold). A test now fails if `/v1/status` reports a build that is not the latest release in this changelog.

### Pending

- Not built yet, carried over: Lab 06 (Day 9), Labs 17 and 18 (Days 21 and 22), the KAVACH README rewrite (Day 23), Lab 21 (Day 27), the KAVACH LLM-mock tests and error JSON (Day 28), Labs 22 to 25 (Days 29, 30, 32, 33) and the KAVACH hot-endpoint cache (Day 31).

## [0.3.0] - 2026-11-22

Week 3 (Days 14 to 20).

### Added

- Lab 11: rolling z-score anomaly detector with a chart; 3/3 incidents caught, 0 false alarms in 90 days (#28).
- Lab 12: query plan before and after an index on 50,000 seeded orders, about 2,500x less work, plus a reader for Postgres `EXPLAIN ANALYZE` output (#30).
- Lab 13: prompt v1 vs v2 on the same 20 tickets (8/20 to 17/20), with an item-by-item diff (#32).
- Lab 14: plain English to SQL with a read-only user and query validation; 5/5 dangerous queries stopped (#34).
- Lab 16: cache-aside with a hit-ratio counter; 81.2% hit ratio on a skewed workload, and a test proving delete-on-write prevents stale prices.

### Changed

- KAVACH split into routers, services and schemas, with tests unchanged and green (#26).

### Pending

- Lab 15 (file agent with an allowlisted tool and a confirmation step, Day 19) is open for review in #36.
- KAVACH Pydantic request models (Day 7) are still open for review in #14.
- Lab 06 (WebSocket vs SSE, Day 9) is still not built; carried over.

## [0.2.0] - 2026-11-15

Week 2 (Days 7 to 13).

### Added

- KAVACH agent tool: calls the KAVACH API with timeouts, retries and a structured error returned to the agent (#16).
- Lab 07: transcript to action items via JSON-schema output, "unassigned" allowed, scored on 10 labelled samples (#18).
- Lab 08: three HTTP calls, one after another vs `asyncio.gather`, timed; one failing call does not sink the others (#20).
- Lab 09: cosine similarity on embeddings, the silent failure when two models are mixed, and a model-name guard (#22).
- Lab 10: ticket triage scored on 50 labelled tickets (keyword baseline 70%, 65% floor enforced in CI), and an agent loop with a max-iterations cap that escalates instead of looping.

### Pending

- KAVACH FastAPI scaffold (Day 3) is still open for review in #6.
- KAVACH Pydantic request models (Day 7) are still open for review in #14.
- Lab 06 (WebSocket vs SSE, Day 9) was not built this week; carried over.

## [0.1.0] - 2026-11-08

Week 1 (Days 1 to 6).

### Added

- Lab 01: full vs multi-stage slim Docker image, sizes measured in CI.
- Lab 02: anonymous-access checker for public API keys, exits 1 if any table leaks.
- Lab 03: AI cost calculator CLI (tokens x price x volume, models side by side).
- Lab 04: status-code demo API with one test per code and a live curl script.
- Lab 05: dev/test/prod settings from environment variables, unsafe prod config refused, fake data only in test.
- Repo setup: CI for every lab, PR and issue templates, secret scanning pre-commit hook, 60-day plan.

### Pending

- KAVACH FastAPI scaffold (Day 3) is still open for review in #6.
