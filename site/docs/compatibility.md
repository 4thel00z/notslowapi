# Compatibility

notslowapi 0.2.0 has the same public API as FastAPI 0.166.0. Classes, functions, parameters and behaviors are upstream's; the changes are internal. The check is the upstream test suite with its imports rewritten.

## Imports

Replace the `fastapi` package name with `notslowapi`:

```python
from notslowapi import FastAPI, APIRouter, Depends, Query, Path, Body, HTTPException
from notslowapi.responses import JSONResponse, StreamingResponse
from notslowapi.requests import Request
from notslowapi.middleware.cors import CORSMiddleware
from notslowapi.testclient import TestClient
```

## Starlette

The modified Starlette 1.7.0 ships inside the package:

```python
from notslowapi.starlette.middleware.base import BaseHTTPMiddleware
from notslowapi.starlette.responses import Response
```

Nothing is installed under the `starlette` name. Code that imports `starlette.*` directly needs upstream Starlette installed and gets upstream behavior for those objects. ASGI scope keys keep their upstream strings (`starlette.exception_handlers` and the rest), so ASGI middleware that reads the scope sees the same keys.

## Behaviors kept

- `include_router`: direct, nested and late-added included routes, param-before-static and static-before-param ordering, partial matches with 405 `Allow`, and the OpenAPI path list were probed before and after each routing change and are identical. `APIRouter.matches` remains an override point for subclasses.
- Dependencies with `yield`: request- and function-scoped, `HTTPException` raised through them, SSE, and `dependency_overrides` swapping in a `yield` dependency behave as before. Overrides force the exit-stack path at request time.
- Middleware: `add_middleware` works as before. Apps with user middleware keep upstream's three-layer exception stack (`ServerErrorMiddleware`, `ExceptionMiddleware`, router); the single combined layer is installed only when there is no user middleware.
- Exception handlers, `debug` tracebacks, custom 500 handlers, handled and unhandled errors before and after the response started: a 112-line probe is identical across 8 configurations.
- Forms and uploads: uploaded files are closed after the response is sent, as before.

## Observable differences

- `notslowapi.middleware.asyncexitstack.AsyncExitStackMiddleware` is still importable but is no longer installed, so the scope no longer carries `fastapi_middleware_astack`.
- OpenTelemetry is optional (`notslowapi[opentelemetry]`). `FastAPI()` imports without it. `FastAPI(telemetry=...)`, or `FASTAPI_OTEL_AUTO_CONFIGURE=true`, raises `ImportError` when the extra is missing. Tracer, meter and logger names are `notslowapi`, and the scope key is `notslowapi.telemetry`.
- `solve_dependencies` raises `RuntimeError` instead of failing an `assert` when a `yield` dependency runs without an exit stack.
- A route whose only parameter is one JSON body validates the raw bytes with pydantic-core's JSON validator instead of `json.loads` followed by `validate_python`. Results and errors are identical for ordinary models: anything the JSON validator rejects, and a JSON `null`, is re-run through the upstream path. The one difference is strict models (`ConfigDict(strict=True)` or `Strict[...]`): pydantic's strict JSON mode accepts ISO strings for `datetime`, `date`, `time` and `UUID` fields and integers for `float` fields, where upstream's strict Python mode rejected them with 422, so those requests now succeed.

## The test suite

The merged suite is FastAPI's tests plus Starlette's under `tests/starlette`. The CI command reports 6,589 passed, 5 skipped, 3 xfailed. fastapi-cli, the GraphQL tutorial, and the OpenTelemetry contrib, Logfire and Sentry cases are left out: those tests patch the PyPI `fastapi` and `starlette` modules, which this repo does not install. CI runs ruff on both trees and then the suite from `vendor/fastapi`, where the tests expect to find their fixture files:

```console
uv sync --group test
cd vendor/fastapi
uv run --project ../.. pytest tests --ignore=tests/benchmarks --ignore=tests/memory_benchmarks
```

CI adds `--ignore` flags for the benchmark and GraphQL tutorial directories.
