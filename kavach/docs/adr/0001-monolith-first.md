# ADR 0001: Monolith first

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decider:** Aditya
- **Guarded by:** `kavach/tests/test_architecture.py`

## Context

KAVACH is a fraud-decision API. Today it has three endpoints (`/health`, `/v1/status`, `/v1/explain`), one in-memory decision store, and one developer. The next planned pieces are scoring (`/v1/score`), a background worker for slow jobs, and a cache on a hot endpoint.

It is tempting to start with microservices: a scoring service, an explainer service, a decision store service, each deployed on its own. That is how large fraud platforms look. But those platforms split because they had many teams, very different load per component, and years of traffic data telling them where the seams are. KAVACH has none of that yet.

What a split would cost us right now:

- **Network calls where function calls work.** `/v1/explain` reads a decision and explains it. In one process that is two function calls. Across services it is an HTTP hop with timeouts, retries, auth between services and a partial-failure path to test.
- **Wrong seams are expensive.** If we guess the boundaries wrong, moving a function between services means changing two deployables and a contract between them. Inside one codebase it is a refactor that the tests cover.
- **Operations for one person.** Each service needs its own CI job, deploy, logs, health check and version. That time comes straight out of building features a client can see.

## Decision

KAVACH ships as **one deployable service**: one FastAPI app, one process, one `requirements.txt`, one release number.

Inside it, we keep the boundaries that would make a later split cheap (the "modular monolith"):

1. Routers only parse HTTP and call a service (`app/routers/`).
2. Business logic lives in `app/services/` and never imports FastAPI.
3. Modules talk to each other through plain Python function calls, never HTTP to ourselves.
4. Data shapes live in `app/schemas/` and never import services or routers.

## How this is enforced

Decisions that live only in a document drift. These rules are checked on every pull request:

| Rule | Test |
| --- | --- |
| Exactly one FastAPI app is created in `app/` | `test_only_one_fastapi_app_is_created` |
| No module in `app/` imports an HTTP client (`httpx`, `requests`, `aiohttp`, `urllib.request`) | `test_app_never_calls_itself_over_http` |
| One `requirements.txt` for the service, at `kavach/` | `test_one_dependency_list_for_the_service` |
| Services do not import FastAPI; schemas do not import services or routers | `tests/test_layout.py` (Day 14) |
| This ADR keeps its Status, Context, Decision, Consequences and Revisit sections | `test_adr_has_required_sections` |

If one of these needs to change, change this ADR in the same pull request, so the reason is recorded next to the code.

## Consequences

**Good**

- One thing to run, test and deploy. `pytest -q` and `uvicorn app.main:app` cover the whole product.
- A request never fails because another of our own services was down or slow.
- Refactors across modules are safe because the whole system is under one test suite.

**Bad, and accepted**

- Everything scales together. If scoring needs 10x the CPU of explaining, we scale both.
- One bad deploy takes down every endpoint, not just one.
- A future team split will need real work: the module boundaries above make it cheaper, not free.

## Revisit when

We split a module out only when one of these is true and measured, not guessed:

1. **Load:** one module needs very different scaling (for example scoring CPU is 5x the rest at peak), and caching or a background worker did not fix it.
2. **Release pace:** two teams are blocking each other's releases every week because they share one deploy.
3. **Isolation:** a client contract or regulation requires one part (for example card data) to run in its own network boundary.
4. **Reliability:** a failure in one module keeps taking down unrelated endpoints, and timeouts or a queue inside the monolith did not contain it.

The first candidate to split would be a scoring model server, because model serving has different hardware and release needs from the API.

## Alternatives considered

- **Microservices from day one.** Rejected for the costs above. Right for many teams and proven load, wrong for one developer and three endpoints.
- **Serverless functions per endpoint.** Rejected for now: cold starts on a fraud check in the payment path, and the same "many deployables" cost.
