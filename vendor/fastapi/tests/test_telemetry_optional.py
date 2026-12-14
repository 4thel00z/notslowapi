import builtins
from typing import Any

import pytest
from notslowapi import FastAPI


def test_app_without_telemetry_tolerates_a_missing_extra(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(builtins, "__import__", block_telemetry_import(builtins.__import__))
    FastAPI()


def test_explicit_telemetry_requires_the_extra(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(builtins, "__import__", block_telemetry_import(builtins.__import__))
    with pytest.raises(ImportError, match=r"notslowapi\[opentelemetry\]"):
        FastAPI(telemetry={})


def test_auto_configure_requires_the_extra(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    monkeypatch.setattr(builtins, "__import__", block_telemetry_import(builtins.__import__))
    with pytest.raises(ImportError, match=r"notslowapi\[opentelemetry\]"):
        FastAPI()


def block_telemetry_import(real: Any) -> Any:
    def blocked(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "notslowapi.telemetry._asgi":
            raise ImportError(name)
        return real(name, *args, **kwargs)

    return blocked
