<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="site/landing/assets/logo-dark.svg">
    <img src="site/landing/assets/logo.svg" alt="notslowapi" width="360">
  </picture>
</p>

<p align="center"><strong>FastAPI, minus the slow.</strong></p>

<p align="center">A fork of FastAPI 0.166.0 that does less work per request: the same public API and test suite, with the plain JSON route down from 31.2 to 15.7 µs on uvicorn and 8.1 µs on granian.</p>

<p align="center">
  <a href="https://pypi.org/project/notslowapi"><img src="https://img.shields.io/pypi/v/notslowapi" alt="PyPI version"></a>
  <a href="https://pypi.org/project/notslowapi"><img src="https://img.shields.io/pypi/pyversions/notslowapi" alt="Python versions"></a>
  <a href="https://github.com/4thel00z/notslowapi/actions/workflows/ci.yml"><img src="https://github.com/4thel00z/notslowapi/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/4thel00z/notslowapi/actions/workflows/release.yml"><img src="https://github.com/4thel00z/notslowapi/actions/workflows/release.yml/badge.svg" alt="Release"></a>
  <a href="#license"><img src="https://img.shields.io/badge/license-MIT%20%2B%20BSD--3--Clause-blue" alt="License: MIT and BSD-3-Clause"></a>
</p>

## Install

```console
uv add notslowapi[granian]
```

```console
pip install "notslowapi[granian]"
```

Python 3.10 to 3.14 and `pydantic>=2.9.0`. Pydantic v1 is not supported. The base install brings no ASGI server; the `granian` extra adds `granian>=2.0`. The `standard` extra is FastAPI's minus `fastapi-cli`, which would pull the PyPI `fastapi` package back in; it adds httpx, jinja2, python-multipart, email-validator, `uvicorn[standard]`, pydantic-settings and pydantic-extra-types. Nothing is installed under the `fastapi` or `starlette` names.

## Switch

```python
from notslowapi import FastAPI
```

Replace the package name `fastapi` with `notslowapi` in every import.

## Run

```console
granian --interface asgi --workers 1 --loop uvloop myapp:app
```

`myapp:app` is the module path and attribute of your `FastAPI` instance. granian's I/O runs on Rust threads alongside the Python thread, so the framework's Python is the only thing left on the critical path. On the bare ASGI callable the server alone costs 7.9 µs per request under granian against 13.2 µs under uvicorn, and the notslowapi route adds 0.2 µs on top of that under granian against 2.5 µs under uvicorn.

If you stay on uvicorn, `uvicorn[standard]` gives you uvloop and httptools (15.7 µs on the plain route against 53.2 µs on asyncio and h11), and the three `--no-*` flags are worth about 5 percent unless you sit behind a proxy that sets `X-Forwarded-*` headers:

```console
uvicorn myapp:app --loop uvloop --http httptools --no-proxy-headers --no-server-header --no-date-header
```

## Numbers

One core (Apple M3 Pro, Python 3.13), 64 keep-alive connections, median of 3 x 5 s oha runs, one worker. The first column is upstream FastAPI 0.141.1 on uvicorn at the start of the work (`bench/baseline/results_ladder_v1.json`); the other two are the current master (all 43 changes) from `bench/baseline/results_ladder_v6.json`.

| route | day one, uvicorn (FastAPI 0.141.1) | notslowapi, uvicorn | notslowapi, granian |
|---|---|---|---|
| raw ASGI app, fixed bytes (server floor) | 13.7 µs, 73,040 req/s | 13.2 µs, 75,943 req/s | 7.9 µs, 126,946 req/s |
| plain JSON route | 31.2 µs, 32,033 req/s | 15.7 µs, 63,757 req/s | 8.1 µs, 123,416 req/s |
| int path + str query param | 57.0 µs, 17,531 req/s | 17.0 µs, 58,977 req/s | 8.8 µs, 113,996 req/s |
| pydantic body + response_model | 52.1 µs, 19,212 req/s | 18.0 µs, 55,692 req/s | 12.4 µs, 80,445 req/s |
| 50 routes via include_router | 92.2 µs, 10,842 req/s * | 15.2 µs, 65,887 req/s | 8.3 µs, 120,211 req/s |
| three dependencies (path, header, query via Depends) | not measured | 22.1 µs, 45,296 req/s | 11.1 µs, 90,259 req/s |

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="site/landing/assets/numbers-dark.svg">
    <img src="site/landing/assets/numbers.svg" alt="Microseconds per request by route: FastAPI 0.141.1 on uvicorn against notslowapi on uvicorn and on granian" width="760">
  </picture>
</p>

\* This rung did not exist in `results_ladder_v1.json`. The 92.2 µs is the before-run of the include_router change (`bench/baseline/results_fix11_before.json`), measured on a tree that already had the first ten changes, so it understates the day-one gap.


The before/after figures in the next section are same-window runs from the commit messages. They differ from the full-ladder figures above by a few percent, as [Benchmark method](https://notslowapi.com/docs/benchmarks-method/) explains.

## What changed

Each change is one commit under `vendor/` with a same-window before and after, in µs per request on uvicorn unless marked granian. The largest wins:

- Routing: an index per routes version maps each static path to the routes that can match it, included routes are matched once instead of twice, and exact static-path hits skip `matches()`. 50 routes via `include_router`: 92.2 → 31.7 (10.8k → 31.6k req/s); 50 plain routes: 36.3 → 25.2. Included static routes are then dispatched inline: 50 routes via `include_router`: 26.6 → 20.6 (granian 17.5 → 10.7).
- Parameter extraction: `ModelField` computes `is_sequence`, alias, `is_model` and location once instead of per request, and `QueryParams` parses in one loop. int path + str query: 50.7 → 35.3 (19.7k → 28.3k req/s), later 24.8 → 22.4.
- Dependency solver: no throwaway `Response`, and query string, headers and cookies are parsed only when the route needs them; endpoints with no dependencies or parameters skip the solver. Plain route: 31.0 → 26.3; pydantic body: 42.7 → 36.7; plain route on granian: 14.0 → 10.6.
- Request handler built once: included routes no longer rebuild their handler per request, routes without a body parameter or streaming get a specialized handler, and coroutine endpoints serialize synchronously through pydantic-core. Route via `include_router`: 33.4 → 29.2; pydantic body: 36.5 → 32.3.
- Exception handling and dispatch frames: without user middleware, `ServerErrorMiddleware`, `ExceptionMiddleware` and the router became one `ExceptionHandlingMiddleware`; `APIRoute.handle`, `FastAPI.__call__` and `request_response` each dropped a frame. Plain route: 24.6 → 23.8, then 18.9 → 18.2; Starlette route: 17.5 → 16.8 (granian 10.2 → 9.4).
- Exit stacks only where needed: routes decide at build time whether they need an `AsyncExitStack`, and `AsyncExitStackMiddleware` is no longer installed. Plain route: 26.3 → 25.4, then 23.8 → 22.7.
- JSON encoding: content-type headers come from a cache, `JSONResponse` reuses one encoder, and `jsonable_encoder` returns plain values unchanged when no include, exclude or custom encoder is set. Untyped dict return: 20.3 → 18.0 (49.2k → 55.4k req/s).

The full list with every measurement is at [What changed](https://notslowapi.com/docs/what-changed/).

## Compatibility

notslowapi has the public API of FastAPI 0.166.0: classes, functions, parameters and behaviors are upstream's, and the changes are internal. The CI command reports 6,589 passed, 5 skipped, 3 xfailed. fastapi-cli, the GraphQL tutorial, and the OpenTelemetry contrib, Logfire and Sentry cases are left out because they patch the PyPI `fastapi` and `starlette` modules. The modified Starlette 1.7.0 ships inside the package as `notslowapi.starlette` and nothing is installed under the `starlette` name, so code that imports `starlette.*` directly needs upstream Starlette installed and gets upstream behavior for those objects.

The three observable internal differences and the behaviors probed before and after each change are listed at [Compatibility](https://notslowapi.com/docs/compatibility/).

## Repository

- `vendor/fastapi`: the fork, Python package `notslowapi`, a git subtree of github.com/4thel00z/fastapi with upstream history intact. `vendor/fastapi/pyproject.toml` is what gets built and published.
- `vendor/fastapi/notslowapi/starlette`: the modified Starlette 1.7.0, shipped as `notslowapi.starlette`.
- `bench/`: the benchmark ladder (`bench/apps.py`, `bench/run.py`, `bench/compare.py`) and `bench/baseline/` with the JSON for every measurement.
- `site/`: notslowapi.com; `site/landing/` is the front page, `site/docs/` the docs, and `site/build.py` renders the benchmark tables from `bench/baseline/`.
- `.github/workflows/`: `ci.yml` runs ruff on both trees and the test suite; `release.yml` builds from `v*.*.*` tags and publishes to PyPI.

## Benchmarks and tests

The ladder needs `oha` on `PATH`; granian comes from the `bench` dependency group. Each rung is warmed for 2 s, then loaded three times for 5 s at 64 connections.

```console
uv run python -m bench.run
BENCH_ONLY=l2_fastapi_dict,l3_fastapi_params uv run python -m bench.run
uv run python bench/compare.py bench/baseline/results_fix1_before.json bench/baseline/results_fix1_after.json
```

`BENCH_REPEATS`, `BENCH_DURATION` and `BENCH_CONCURRENCY` override 3, 5s and 64. `BENCH_SAMPLE=1` and `BENCH_PYINSTRUMENT=1` write profiles to `bench/out/`.

The merged test suite:

```console
uv sync --group test
cd vendor/fastapi
uv run --project ../.. pytest tests --ignore=tests/benchmarks --ignore=tests/memory_benchmarks
```

CI adds `--ignore` flags for the benchmark and GraphQL tutorial directories; see `.github/workflows/ci.yml`.

## Links

- Site: [notslowapi.com](https://notslowapi.com)
- Docs: [notslowapi.com/docs/](https://notslowapi.com/docs/)
- Benchmark tables: [notslowapi.com/benchmarks/](https://notslowapi.com/benchmarks/)
- Issues: [github.com/4thel00z/notslowapi/issues](https://github.com/4thel00z/notslowapi/issues)

## License

The FastAPI code is MIT licensed, copyright 2018 Sebastián Ramírez ([vendor/fastapi/LICENSE](vendor/fastapi/LICENSE)). The vendored Starlette is BSD-3-Clause, copyright 2018 Encode OSS Ltd ([vendor/fastapi/notslowapi/starlette/LICENSE.md](vendor/fastapi/notslowapi/starlette/LICENSE.md)). Both files ship in the wheel; the package metadata declares `MIT`.
