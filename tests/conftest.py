"""Test helpers: a client whose requests go to an httpx.MockTransport (no network)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import parse_qsl

import httpx
import pytest

from oximailing import OxiMailingClient, OxiMailingError


class MockApi:
    """Queue of answers and history of the requests of a test client."""

    def __init__(self) -> None:
        self.responses: list[httpx.Response | Exception] = []
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        request.read()
        self.requests.append(request)
        assert self.responses, f"Unexpected request: {request.method} {request.url}"
        answer = self.responses.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def client(self, **options: Any) -> OxiMailingClient:
        options.setdefault("max_retries", 0)
        return OxiMailingClient("login", "password", transport=httpx.MockTransport(self.handler), **options)

    # -- answers -----------------------------------------------------------------------------

    def json(self, data: Any, status: int = 200, headers: dict[str, str] | None = None) -> None:
        self.responses.append(
            httpx.Response(
                status,
                content=json.dumps(data).encode(),
                headers={"Content-Type": "application/json", **(headers or {})},
            )
        )

    def raw(self, body: bytes | str, status: int = 200, headers: dict[str, str] | None = None) -> None:
        content = body.encode() if isinstance(body, str) else body
        self.responses.append(httpx.Response(status, content=content, headers=headers or {}))

    def ok(self) -> None:
        """The usual {"Code": 200, "Message": "OK"} answer."""
        self.json({"Code": 200, "Message": "OK"})

    def no_content(self) -> None:
        self.responses.append(httpx.Response(204))

    def error(self, exception: Exception) -> None:
        self.responses.append(exception)

    # -- requests ----------------------------------------------------------------------------

    @property
    def last(self) -> httpx.Request:
        assert self.requests, "No request was sent."
        return self.requests[-1]


def query(request: httpx.Request) -> dict[str, str]:
    """Query parameters of a request."""
    return dict(request.url.params.multi_items())


def form(request: httpx.Request) -> dict[str, str]:
    """Form body (application/x-www-form-urlencoded) of a request."""
    assert request.headers.get("Content-Type", "").startswith("application/x-www-form-urlencoded")
    return dict(parse_qsl(request.content.decode(), keep_blank_values=True))


def json_body(request: httpx.Request) -> Any:
    """JSON body of a request."""
    assert request.headers.get("Content-Type") == "application/json"
    return json.loads(request.content)


def route(request: httpx.Request) -> tuple[str, str]:
    """(method, path) of a request."""
    return request.method, request.url.path


@contextmanager
def raises_reason(reason: str) -> Iterator[None]:
    """Expects an error detected by the library (code 666) with this reason."""
    with pytest.raises(OxiMailingError) as info:
        yield
    assert info.value.code == OxiMailingError.CODE_LIBRARY == 666
    assert info.value.reason == reason


@pytest.fixture
def api() -> Iterator[MockApi]:
    mock = MockApi()
    yield mock
    assert not mock.responses, "Some queued answers were not used."


@pytest.fixture
def client(api: MockApi) -> Iterator[OxiMailingClient]:
    with api.client() as c:
        yield c
