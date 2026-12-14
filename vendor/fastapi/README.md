<p align="center">
  <a href="https://notslowapi.com"><img src="https://raw.githubusercontent.com/4thel00z/notslowapi/master/site/landing/assets/logo.svg" alt="notslowapi" width="360"></a>
</p>

<p align="center"><strong>FastAPI, minus the slow.</strong></p>

<p align="center">A fork of FastAPI 0.166.0 that does less work per request: the same public API and test suite, with the plain JSON route down from 31.2 to 15.7 µs on uvicorn and 8.1 µs on granian.</p>

<p align="center">
  <a href="https://pypi.org/project/notslowapi"><img src="https://img.shields.io/pypi/v/notslowapi" alt="PyPI version"></a>
  <a href="https://pypi.org/project/notslowapi"><img src="https://img.shields.io/pypi/pyversions/notslowapi" alt="Python versions"></a>
  <a href="https://github.com/4thel00z/notslowapi/actions/workflows/ci.yml"><img src="https://github.com/4thel00z/notslowapi/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
</p>

**Site**: [https://notslowapi.com](https://notslowapi.com)

**Docs**: [https://notslowapi.com/docs/](https://notslowapi.com/docs/)

**Source**: [https://github.com/4thel00z/notslowapi](https://github.com/4thel00z/notslowapi)

## Install

```console
uv add notslowapi[granian]
```

```console
pip install "notslowapi[granian]"
```

Python 3.10 to 3.14 and `pydantic>=2.9.0`. Pydantic v1 is not supported. The base install brings no ASGI server; the `granian` extra adds `granian>=2.0`. The `standard` extra is FastAPI's and pulls the same set upstream does. Nothing is installed under the `fastapi` or `starlette` names, and existing installs of those packages are left alone.

## Switch

```python
from notslowapi import FastAPI
```

Replace the package name `fastapi` with `notslowapi` in every import.

## Run

```console
granian --interface asgi --workers 1 --loop uvloop myapp:app
```

`myapp:app` is the module path and attribute of your `FastAPI` instance. granian's I/O runs on Rust threads alongside the Python thread, so the framework's Python is the only thing left on the critical path. On a bare ASGI callable the server alone costs 7.9 µs per request under granian against 13.2 µs under uvicorn, and the notslowapi route adds 0.2 µs on top of that under granian against 2.5 µs under uvicorn.

On uvicorn, install `uvicorn[standard]` for uvloop and httptools (15.7 µs on the plain route against 53.2 µs on asyncio and h11) and run:

```console
uvicorn myapp:app --loop uvloop --http httptools --no-proxy-headers --no-server-header --no-date-header
```

Leave `--proxy-headers` on if a proxy in front of you sets `X-Forwarded-*` headers and your app reads them.

## Numbers

One core (Apple M3 Pro, Python 3.13), 64 keep-alive connections, median of 3 x 5 s oha runs, one worker. The first column is upstream FastAPI 0.141.1 on uvicorn at the start of the work; the other two are the current master (all 43 changes). Raw files: `bench/baseline/results_ladder_v1.json` and `results_ladder_v6.json` in the repository.

| route | day one, uvicorn (FastAPI 0.141.1) | notslowapi, uvicorn | notslowapi, granian |
|---|---|---|---|
| raw ASGI app, fixed bytes (server floor) | 13.7 µs, 73,040 req/s | 13.2 µs, 75,943 req/s | 7.9 µs, 126,946 req/s |
| plain JSON route | 31.2 µs, 32,033 req/s | 15.7 µs, 63,757 req/s | 8.1 µs, 123,416 req/s |
| int path + str query param | 57.0 µs, 17,531 req/s | 17.0 µs, 58,977 req/s | 8.8 µs, 113,996 req/s |
| pydantic body + response_model | 52.1 µs, 19,212 req/s | 18.0 µs, 55,692 req/s | 12.4 µs, 80,445 req/s |
| 50 routes via include_router | 92.2 µs, 10,842 req/s * | 15.2 µs, 65,887 req/s | 8.3 µs, 120,211 req/s |
| three dependencies (path, header, query via Depends) | not measured | 22.1 µs, 45,296 req/s | 11.1 µs, 90,259 req/s |

\* This rung did not exist in `results_ladder_v1.json`. The 92.2 µs is the before-run of the include_router change (`bench/baseline/results_fix11_before.json`), measured on a tree that already had the first ten changes, so it understates the day-one gap.



The changes are inside the framework: parameter extraction, the dependency solver, routing, exception handling and response encoding. Each is one commit with a before and after measurement, listed at [What changed](https://notslowapi.com/docs/what-changed/). The method, the tools and the raw files are at [Benchmark method](https://notslowapi.com/docs/benchmarks-method/); the full tables are at [notslowapi.com/benchmarks/](https://notslowapi.com/benchmarks/).

## Compatibility

notslowapi has the public API of FastAPI 0.166.0: classes, functions, parameters and behaviors are upstream's, and the changes are internal. The CI command reports 6,589 passed, 5 skipped, 3 xfailed. fastapi-cli, the GraphQL tutorial, and the OpenTelemetry contrib, Logfire and Sentry cases are left out because they patch the PyPI `fastapi` and `starlette` modules. The modified Starlette 1.7.0 ships inside the package as `notslowapi.starlette` and nothing is installed under the `starlette` name, so code that imports `starlette.*` directly needs upstream Starlette installed and gets upstream behavior for those objects.

```python
from notslowapi.starlette.middleware.base import BaseHTTPMiddleware
from notslowapi.starlette.responses import Response
```

Two observable differences: `AsyncExitStackMiddleware` is importable but no longer installed, so the scope no longer carries `fastapi_middleware_astack`, and `solve_dependencies` raises `RuntimeError` instead of failing an `assert` when a `yield` dependency runs without an exit stack. Details at [Compatibility](https://notslowapi.com/docs/compatibility/).

## Reporting a regression

Open an issue at [github.com/4thel00z/notslowapi/issues](https://github.com/4thel00z/notslowapi/issues) with the notslowapi version, a minimal app, and what FastAPI 0.166.0 does with the same code. For a performance regression, name the machine, Python version and server, and attach `bench/out/results.json` from a before and an after run of the ladder.

## Credits

notslowapi is built from [FastAPI](https://fastapi.tiangolo.com) by Sebastián Ramírez and [Starlette](https://starlette.dev) by Encode. The code is theirs; this fork changes how much of it runs per request. FastAPI's documentation applies to notslowapi with the package name swapped.

## License

The FastAPI code is MIT licensed, copyright 2018 Sebastián Ramírez (`LICENSE`). The vendored Starlette is BSD-3-Clause, copyright 2018 Encode OSS Ltd (`notslowapi/starlette/LICENSE.md`). Both files ship in the wheel; the package metadata declares `MIT`.
