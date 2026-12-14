import inspect
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache, partial
from typing import Any, Literal

from notslowapi._compat import ModelField
from notslowapi.concurrency import _DependencyConcurrency
from notslowapi.security.base import SecurityBase
from notslowapi.types import DependencyCacheKey

if sys.version_info >= (3, 13):  # pragma: no cover
    from inspect import iscoroutinefunction
else:  # pragma: no cover
    # Preserve legacy _is_coroutine marker detection on Python 3.11 and 3.12.
    # inspect.iscoroutinefunction does not recognize that marker, which affects
    # whether FastAPI awaits a dependency or runs it in a thread.
    from asyncio import iscoroutinefunction


def _unwrapped_call(call: Callable[..., Any] | None) -> Any:
    if call is None:
        return call  # pragma: no cover
    unwrapped = inspect.unwrap(_impartial(call))
    return unwrapped


def _impartial(func: Callable[..., Any]) -> Callable[..., Any]:
    while isinstance(func, partial):
        func = func.func
    return func


@dataclass(slots=True)
class Dependant:
    path_params: list[ModelField] = field(default_factory=list)
    query_params: list[ModelField] = field(default_factory=list)
    header_params: list[ModelField] = field(default_factory=list)
    cookie_params: list[ModelField] = field(default_factory=list)
    body_params: list[ModelField] = field(default_factory=list)
    dependencies: list["Dependant"] = field(default_factory=list)
    name: str | None = None
    call: Callable[..., Any] | None = None
    request_param_name: str | None = None
    websocket_param_name: str | None = None
    http_connection_param_name: str | None = None
    response_param_name: str | None = None
    background_tasks_param_name: str | None = None
    security_scopes_param_name: str | None = None
    own_oauth_scopes: list[str] | None = None
    parent_oauth_scopes: list[str] | None = None
    use_cache: bool = True
    path: str | None = None
    scope: Literal["function", "request", "lifespan"] | None = None
    concurrency: _DependencyConcurrency | None = None
    cache_key: DependencyCacheKey | None = field(
        default=None, init=False, repr=False, compare=False
    )
    call_kinds: tuple[bool, bool] | None = field(
        default=None, init=False, repr=False, compare=False
    )
    needs_response: bool | None = field(
        default=None, init=False, repr=False, compare=False
    )
    param_plan: Any = field(default=None, init=False, repr=False, compare=False)
    is_leaf: bool | None = field(default=None, init=False, repr=False, compare=False)
    is_simple: bool | None = field(default=None, init=False, repr=False, compare=False)
    plain_tree: bool | None = field(default=None, init=False, repr=False, compare=False)


_UsesScopesCache = dict[int, tuple[Dependant, bool]]
_CALLABLE_CLASSIFICATION_CACHE_SIZE = 4096


class _CallIdentity:
    __slots__ = ("call",)

    def __init__(self, call: Callable[..., Any]) -> None:
        self.call = call

    def __hash__(self) -> int:
        return id(self.call)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _CallIdentity) and self.call is other.call


def _get_oauth_scopes(*, dependant: Dependant) -> list[str]:
    scopes = (
        dependant.parent_oauth_scopes.copy() if dependant.parent_oauth_scopes else []
    )
    # This doesn't use a set to preserve order, just in case
    for scope in dependant.own_oauth_scopes or []:
        if scope not in scopes:
            scopes.append(scope)
    return scopes


def _get_cache_key(
    *,
    dependant: Dependant,
    uses_scopes_cache: _UsesScopesCache | None = None,
) -> DependencyCacheKey:
    scopes_for_cache = (
        tuple(sorted(set(_get_oauth_scopes(dependant=dependant))))
        if _uses_scopes(dependant=dependant, cache=uses_scopes_cache)
        else ()
    )
    return (
        dependant.call,
        scopes_for_cache,
        _get_computed_scope(dependant=dependant) or "",
    )


def _uses_scopes(
    *, dependant: Dependant, cache: _UsesScopesCache | None = None
) -> bool:
    if cache is None:
        cache = {}
    cache_key = id(dependant)
    cached = cache.get(cache_key)
    if cached is not None and cached[0] is dependant:
        return cached[1]
    if dependant.own_oauth_scopes:
        result = True
    elif dependant.security_scopes_param_name is not None:
        result = True
    elif _is_security_scheme(dependant=dependant):
        result = True
    else:
        result = any(
            _uses_scopes(dependant=sub_dep, cache=cache)
            for sub_dep in dependant.dependencies
        )
    cache[cache_key] = (dependant, result)
    return result


def _is_security_scheme(*, dependant: Dependant) -> bool:
    if dependant.call is None:
        return False  # pragma: no cover
    unwrapped = _unwrapped_call(dependant.call)
    return isinstance(unwrapped, SecurityBase)


def _get_security_scheme(*, dependant: Dependant) -> SecurityBase:
    # Mainly to get the type of SecurityBase, but it's the same dependant.call
    unwrapped = _unwrapped_call(dependant.call)
    assert isinstance(unwrapped, SecurityBase)
    return unwrapped


@lru_cache(maxsize=_CALLABLE_CLASSIFICATION_CACHE_SIZE)
def _is_gen_callable_cached(call_identity: _CallIdentity) -> bool:
    call = call_identity.call
    if inspect.isgeneratorfunction(_impartial(call)) or inspect.isgeneratorfunction(
        _unwrapped_call(call)
    ):
        return True
    if inspect.isclass(_unwrapped_call(call)):
        return False
    dunder_call = getattr(_impartial(call), "__call__", None)  # noqa: B004
    if dunder_call is None:
        return False  # pragma: no cover
    if inspect.isgeneratorfunction(
        _impartial(dunder_call)
    ) or inspect.isgeneratorfunction(_unwrapped_call(dunder_call)):
        return True
    dunder_unwrapped_call = getattr(_unwrapped_call(call), "__call__", None)  # noqa: B004
    if dunder_unwrapped_call is None:
        return False  # pragma: no cover
    return inspect.isgeneratorfunction(
        _impartial(dunder_unwrapped_call)
    ) or inspect.isgeneratorfunction(_unwrapped_call(dunder_unwrapped_call))


def _is_gen_callable(call: Callable[..., Any] | None) -> bool:
    if call is None:
        return False  # pragma: no cover
    return _is_gen_callable_cached(_CallIdentity(call))


@lru_cache(maxsize=_CALLABLE_CLASSIFICATION_CACHE_SIZE)
def _is_async_gen_callable_cached(call_identity: _CallIdentity) -> bool:
    call = call_identity.call
    if inspect.isasyncgenfunction(_impartial(call)) or inspect.isasyncgenfunction(
        _unwrapped_call(call)
    ):
        return True
    if inspect.isclass(_unwrapped_call(call)):
        return False
    dunder_call = getattr(_impartial(call), "__call__", None)  # noqa: B004
    if dunder_call is None:
        return False  # pragma: no cover
    if inspect.isasyncgenfunction(
        _impartial(dunder_call)
    ) or inspect.isasyncgenfunction(_unwrapped_call(dunder_call)):
        return True
    dunder_unwrapped_call = getattr(_unwrapped_call(call), "__call__", None)  # noqa: B004
    if dunder_unwrapped_call is None:
        return False  # pragma: no cover
    return inspect.isasyncgenfunction(
        _impartial(dunder_unwrapped_call)
    ) or inspect.isasyncgenfunction(_unwrapped_call(dunder_unwrapped_call))


def _is_async_gen_callable(call: Callable[..., Any] | None) -> bool:
    if call is None:
        return False  # pragma: no cover
    return _is_async_gen_callable_cached(_CallIdentity(call))


@lru_cache(maxsize=_CALLABLE_CLASSIFICATION_CACHE_SIZE)
def _is_coroutine_callable_cached(call_identity: _CallIdentity) -> bool:
    call = call_identity.call
    if (
        inspect.isroutine(_impartial(call)) and iscoroutinefunction(_impartial(call))  # ty: ignore[deprecated]
    ):
        return True
    if (
        inspect.isroutine(_unwrapped_call(call))
        and iscoroutinefunction(_unwrapped_call(call))  # ty: ignore[deprecated]
    ):
        return True
    if inspect.isclass(_unwrapped_call(call)):
        return False
    dunder_call = getattr(_impartial(call), "__call__", None)  # noqa: B004
    if dunder_call is None:
        return False  # pragma: no cover
    if (
        iscoroutinefunction(_impartial(dunder_call))  # ty: ignore[deprecated]
        or iscoroutinefunction(_unwrapped_call(dunder_call))  # ty: ignore[deprecated]
    ):
        return True
    dunder_unwrapped_call = getattr(_unwrapped_call(call), "__call__", None)  # noqa: B004
    if dunder_unwrapped_call is None:
        return False  # pragma: no cover
    return iscoroutinefunction(  # ty: ignore[deprecated]
        _impartial(dunder_unwrapped_call)
    ) or iscoroutinefunction(  # ty: ignore[deprecated]
        _unwrapped_call(dunder_unwrapped_call)
    )


def _is_coroutine_callable(call: Callable[..., Any] | None) -> bool:
    if call is None:
        return False  # pragma: no cover
    return _is_coroutine_callable_cached(_CallIdentity(call))


def _get_computed_scope(*, dependant: Dependant) -> str | None:
    if dependant.scope:
        return dependant.scope
    if _is_gen_callable(dependant.call) or _is_async_gen_callable(dependant.call):
        return "request"
    return None


def dependant_cache_key(dependant: Dependant) -> DependencyCacheKey:
    """_get_cache_key computed once per Dependant; it depends only on the dependant tree."""
    key = dependant.cache_key
    if key is None:
        key = dependant.cache_key = _get_cache_key(dependant=dependant)
    return key


def dependant_call_kinds(dependant: Dependant) -> tuple[bool, bool]:
    """(is_generator, is_coroutine) of the dependant's call, computed once per Dependant."""
    kinds = dependant.call_kinds
    if kinds is None:
        call = dependant.call
        kinds = dependant.call_kinds = (
            _is_gen_callable(call) or _is_async_gen_callable(call),
            _is_coroutine_callable(call),
        )
    return kinds


def dependant_is_leaf(dependant: Dependant) -> bool:
    """Whether solving the dependant needs only its own path, query, header and cookie params.

    A leaf has no sub-dependencies, no body params and none of the request, response,
    background-tasks or security-scopes parameters, so its parent can extract its params
    and call it without a recursive solve_dependencies.
    """
    leaf = dependant.is_leaf
    if leaf is None:
        leaf = dependant.is_leaf = not (
            dependant.dependencies
            or dependant.body_params
            or dependant.request_param_name
            or dependant.http_connection_param_name
            or dependant.websocket_param_name
            or dependant.response_param_name
            or dependant.background_tasks_param_name
            or dependant.security_scopes_param_name
        )
    return leaf


def dependant_is_simple(dependant: Dependant) -> bool:
    """Whether the dependant and its whole subtree need only path, query, header and cookie params.

    No body params, none of the request, response, background-tasks or security-scopes
    parameters, no lifespan scope and no concurrency limit anywhere below, so the subtree
    can be solved without the response, background and body bookkeeping of
    solve_dependencies.
    """
    simple = dependant.is_simple
    if simple is None:
        simple = dependant.is_simple = not (
            dependant.body_params
            or dependant.request_param_name
            or dependant.http_connection_param_name
            or dependant.websocket_param_name
            or dependant.response_param_name
            or dependant.background_tasks_param_name
            or dependant.security_scopes_param_name
            or dependant.scope == "lifespan"
            or dependant.concurrency is not None
        ) and all(dependant_is_simple(sub) for sub in dependant.dependencies)
    return simple


def dependant_needs_response(dependant: Dependant) -> bool:
    """Whether the dependant or any sub-dependant takes a Response parameter, computed once."""
    needs = dependant.needs_response
    if needs is None:
        needs = dependant.needs_response = (
            dependant.response_param_name is not None
            or any(dependant_needs_response(sub) for sub in dependant.dependencies)
        )
    return needs
