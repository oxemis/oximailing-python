"""HTTP transport shared by every component of a client (internal)."""

from __future__ import annotations

import base64
import json
import math
import platform
import time
from collections.abc import Mapping
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from ._version import __version__
from .errors import OxiMailingError

DEFAULT_BASE_URL = "https://api.oximailing.com"
DEFAULT_TIMEOUT = 30.0
DEFAULT_CONNECT_TIMEOUT = 10.0
DEFAULT_MAX_RETRIES = 3
USER_AGENT_PREFIX = "oximailing-python/"

#: Longest wait honoured for a Retry-After header, in seconds.
MAX_RETRY_DELAY = 30.0

#: A multipart file part: (file name, content, content type or None).
FilePart = tuple[str, bytes, str | None]


class ApiResponse:
    """Successful answer of the API (2xx): status, headers and raw body."""

    __slots__ = ("content", "headers", "status_code")

    def __init__(self, status_code: int, headers: httpx.Headers, content: bytes) -> None:
        self.status_code = status_code
        self.headers = headers
        self.content = content

    def header(self, name: str) -> str | None:
        """Value of a header (case-insensitive name), ``None`` if absent."""
        value = self.headers.get(name)
        return value if isinstance(value, str) else None

    @property
    def is_empty(self) -> bool:
        """``True`` for a 204 or an empty body."""
        return self.status_code == 204 or self.content.strip() == b""

    def json(self) -> Any:
        """Decoded JSON body; ``None`` for an empty answer (204).

        A valid but "empty" JSON value (``[]``, ``0``, ``false``) is returned as is.
        """
        if self.is_empty:
            return None
        try:
            return json.loads(self.content)
        except ValueError as e:
            text = self.content.decode("utf-8", errors="replace")
            raise OxiMailingError.library(
                OxiMailingError.REASON_INVALID_RESPONSE,
                "Invalid JSON answer from API : " + text,
                http_status=self.status_code,
                response_body=text,
            ) from e


class Transport:
    """One ``httpx.Client``, authentication, User-Agent, retries on HTTP 429 and conversion of every
    failure into :class:`OxiMailingError`."""

    def __init__(
        self,
        login: str,
        password: str,
        *,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        user_agent: str | None = None,
        transport: httpx.BaseTransport | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        base = DEFAULT_BASE_URL if base_url is None else base_url
        # Invalid options are programming errors: TypeError, as in the JavaScript library.
        if not isinstance(base, str) or base.strip() == "":
            raise TypeError("Option 'base_url' must be a non-empty string.")
        for name, value in (("timeout", timeout), ("connect_timeout", connect_timeout)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                raise TypeError(f"Option '{name}' must be a positive number of seconds.")
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise TypeError("Option 'max_retries' must be a positive integer or 0.")
        if user_agent is not None and not isinstance(user_agent, str):
            raise TypeError("Option 'user_agent' must be a string.")
        if transport is not None and http_client is not None:
            raise TypeError("Give either 'transport' or 'http_client', not both.")
        if transport is not None and not isinstance(transport, httpx.BaseTransport):
            raise TypeError("Option 'transport' must be an httpx.BaseTransport (e.g. httpx.MockTransport).")
        if http_client is not None and not isinstance(http_client, httpx.Client):
            raise TypeError("Option 'http_client' must be an httpx.Client.")

        self.base_url = base.strip().rstrip("/")
        self.max_retries = max_retries
        self.user_agent = f"{USER_AGENT_PREFIX}{__version__} (Python {platform.python_version()})"
        if user_agent is not None and user_agent.strip() != "":
            self.user_agent += " " + user_agent.strip()
        credentials = f"{login}:{password}".encode()
        self._headers = {
            "Authorization": "Basic " + base64.b64encode(credentials).decode("ascii"),
            "User-Agent": self.user_agent,
            "Accept": "application/json",
        }
        self._owns_client = http_client is None
        self._http = http_client or httpx.Client(
            transport=transport,
            timeout=httpx.Timeout(float(timeout), connect=float(connect_timeout)),
            follow_redirects=True,
        )

    def close(self) -> None:
        """Closes the HTTP client (only if it was created by the library)."""
        if self._owns_client:
            self._http.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        query: Mapping[str, Any] | None = None,
        json_body: Any = None,
        raw_json: str | bytes | None = None,
        form: Mapping[str, Any] | None = None,
        files: Mapping[str, FilePart] | None = None,
        accept: str | None = None,
    ) -> ApiResponse:
        """Sends a request and returns the successful answer.

        :param query: query parameters (``None`` values are dropped, booleans become ``"1"``/``"0"``).
        :param json_body: payload sent as JSON (``Content-Type: application/json``).
        :param raw_json: JSON already encoded, sent as is.
        :param form: form fields (``application/x-www-form-urlencoded``, or multipart with ``files``).
        :param files: multipart file parts.
        :raises OxiMailingError: on an error answer, a network error, or after the 429 retries.
        """
        headers = dict(self._headers)
        if accept is not None:
            headers["Accept"] = accept
        kwargs: dict[str, Any] = {}
        params = normalize_parameters(query or {})
        if params:
            kwargs["params"] = params
        if raw_json is not None or json_body is not None:
            content = raw_json if raw_json is not None else encode_json(json_body)
            kwargs["content"] = content.encode("utf-8") if isinstance(content, str) else content
            headers["Content-Type"] = "application/json"
        elif files is not None:
            kwargs["files"] = {name: part for name, part in files.items()}
            if form:
                kwargs["data"] = normalize_parameters(form)
        elif form is not None:
            kwargs["data"] = normalize_parameters(form)
        kwargs["headers"] = headers

        url = self.base_url + path
        attempt = 0
        while True:
            try:
                response = self._http.request(method, url, **kwargs)
                body = response.read()
            except httpx.HTTPError as e:
                raise OxiMailingError(
                    "Network error calling the OxiMailing API: " + str(e),
                    is_network_error=isinstance(e, httpx.TransportError),
                ) from e

            status = response.status_code
            if status == 429 and attempt < self.max_retries:
                attempt += 1
                self._wait(response, attempt)
                continue
            if status < 200 or status > 299:
                text = body.decode("utf-8", errors="replace")
                raise OxiMailingError.from_response(status, text, response.reason_phrase)
            return ApiResponse(status, response.headers, body)

    @staticmethod
    def _wait(response: httpx.Response, attempt: int) -> None:
        delay = float(attempt)
        header = (response.headers.get("Retry-After") or "").strip()
        if header != "":
            try:
                delay = float(math.ceil(float(header)))
            except ValueError:
                try:
                    when = parsedate_to_datetime(header)
                    if when.tzinfo is None:
                        when = when.replace(tzinfo=timezone.utc)
                    delay = (when - datetime.now(timezone.utc)).total_seconds()
                except (TypeError, ValueError, IndexError):
                    pass
        delay = max(0.0, min(MAX_RETRY_DELAY, delay))
        if delay > 0:
            time.sleep(delay)


def normalize_parameters(parameters: Mapping[str, Any]) -> dict[str, str]:
    """Drops ``None`` values and converts booleans to ``"1"``/``"0"`` and numbers to strings.
    Callers needing ``"true"``/``"false"`` (Cloud) pass strings."""
    result: dict[str, str] = {}
    for name, value in parameters.items():
        if value is None:
            continue
        if isinstance(value, bool):
            result[name] = "1" if value else "0"
        else:
            result[name] = str(value)
    return result


def encode_json(payload: Any) -> str:
    """Encodes a payload as JSON (UTF-8, compact)."""
    try:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError) as e:
        raise OxiMailingError.library(
            OxiMailingError.REASON_INVALID_ARGUMENT, "Unable to encode the request as JSON: " + str(e)
        ) from e


__all__ = ["ApiResponse", "FilePart", "Transport", "encode_json", "normalize_parameters"]
