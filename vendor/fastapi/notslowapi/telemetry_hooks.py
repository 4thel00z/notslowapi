"""OpenTelemetry hooks called on the request path, inert until an application enables telemetry."""

from collections.abc import Callable, MutableMapping
from contextlib import AbstractContextManager, nullcontext
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from notslowapi.exceptions import (
        RequestValidationError,
        WebSocketRequestValidationError,
    )
    from notslowapi.telemetry._api import TelemetryData

enabled = False
NO_OPERATION: AbstractContextManager[None] = nullcontext()


def enable() -> None:
    global enabled
    enabled = True


def operation(
    name: str, function: Callable[..., Any] | None = None
) -> AbstractContextManager[None]:
    if not enabled:
        return NO_OPERATION
    from notslowapi.telemetry._api import _operation

    return _operation(name=name, function=function)


def telemetry_data() -> "TelemetryData | None":
    if not enabled:
        return None
    from notslowapi.telemetry._api import get_telemetry_data

    return get_telemetry_data()


def validation_failed(
    exc: "RequestValidationError | WebSocketRequestValidationError",
) -> None:
    if not enabled:
        return
    from notslowapi.telemetry._api import _validation_failed

    _validation_failed(exc)


def route_selected(
    scope: MutableMapping[str, Any], path: str | None, mount: bool = False
) -> None:
    if not enabled:
        return
    from notslowapi.telemetry._api import _route_selected

    _route_selected(scope=scope, path=path, mount=mount)


def run_sync_endpoint(function: Callable[..., Any], arguments: dict[str, Any]) -> Any:
    if not enabled:
        return function(**arguments)
    from notslowapi.telemetry._api import _run_sync_endpoint

    return _run_sync_endpoint(function=function, arguments=arguments)
