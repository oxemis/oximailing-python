"""The only exception raised by this library for API and network failures."""

from __future__ import annotations

import json
from typing import Any, ClassVar


class OxiMailingError(Exception):
    """Error of the OxiMailing API, of the network, or of an answer that can't be read.

    - For an error returned by the API, ``code`` and ``http_status`` hold the HTTP status
      (400, 401, 403, 404, 406, 413, 429, 500...) and ``message`` the message of the API.
      Some errors carry a machine-readable ``reason`` and ``details``, for example
      :attr:`REASON_DATA_QUALITY` or :attr:`REASON_UNKNOWN_MERGE_FIELDS` on ``/send``.
    - For a network error (DNS, timeout, connection refused), ``code`` is 0, ``http_status`` is
      ``None``, ``is_network_error`` is ``True`` and ``__cause__`` holds the original ``httpx`` error.
    - For an error detected by the library, ``code`` is :attr:`CODE_LIBRARY` (666) and ``reason`` one of
      :attr:`REASON_INVALID_ARGUMENT` (e.g. statistics without sending IDs nor dates),
      :attr:`REASON_INVALID_RESPONSE` (the answer is not valid JSON, or not what was expected),
      :attr:`REASON_FILE_NOT_FOUND` and :attr:`REASON_INVALID_FILE` (local file missing or unreadable).
    - ``reason`` is ``None`` for an HTTP error without reason (429 after the retries included) and for a
      network error.

    Only an invalid option of the client raises a standard ``TypeError``.
    """

    REASON_DATA_QUALITY: ClassVar[str] = "DATA_QUALITY"
    """``/send`` refused the sending: too many recipients are invalid or filtered (HTTP 406)."""

    REASON_UNKNOWN_MERGE_FIELDS: ClassVar[str] = "UNKNOWN_MERGE_FIELDS"
    """``/send`` refused the sending: merge fields of the message are missing in the recipients'
    metadata (HTTP 400). ``details`` is a list of ``{"Field": str, "MissingFor": int}``."""

    CODE_LIBRARY: ClassVar[int] = 666
    """Code of the errors detected by the library (historical value)."""
    CODE_INVALID_JSON: ClassVar[int] = 666
    """Same as :attr:`CODE_LIBRARY` (an answer that is not valid JSON is an error detected by the library)."""

    REASON_INVALID_ARGUMENT: ClassVar[str] = "INVALID_ARGUMENT"
    """Error detected by the library: an argument is invalid (code 666)."""
    REASON_INVALID_RESPONSE: ClassVar[str] = "INVALID_RESPONSE"
    """Error detected by the library: the answer of the API is not what was expected (code 666)."""
    REASON_FILE_NOT_FOUND: ClassVar[str] = "FILE_NOT_FOUND"
    """Error detected by the library: a local file doesn't exist (code 666)."""
    REASON_INVALID_FILE: ClassVar[str] = "INVALID_FILE"
    """Error detected by the library: a local file can't be read (code 666)."""

    def __init__(
        self,
        message: str,
        *,
        code: int = 0,
        http_status: int | None = None,
        reason: str | None = None,
        details: Any = None,
        response_body: str | None = None,
        is_network_error: bool = False,
    ) -> None:
        super().__init__(message)
        self.message: str = message
        """Message of the API (or description of the failure)."""
        self.code: int = code
        """HTTP status of the answer, 0 for a network error, 666 for an invalid JSON answer."""
        self.http_status: int | None = http_status
        """HTTP status of the answer, ``None`` for a network error."""
        self.reason: str | None = reason
        """Machine-readable reason given by the API (see the ``REASON_*`` constants; 401 errors may
        also carry one, for example ``"TOKEN_INVALID"``), ``None`` otherwise."""
        self.details: Any = details
        """Details given by the API with the error, decoded from JSON (``None`` if none)."""
        self.response_body: str | None = response_body
        """Raw body of the answer, ``None`` for a network error."""
        self.is_network_error: bool = is_network_error
        """``True`` when no answer was received (DNS error, timeout, connection refused...).
        The original error is available as ``__cause__``."""

    def __str__(self) -> str:
        return self.message

    def __repr__(self) -> str:
        return f"OxiMailingError({self.message!r}, code={self.code!r}, reason={self.reason!r})"

    @classmethod
    def library(
        cls, reason: str, message: str, *, http_status: int | None = None, response_body: str | None = None
    ) -> OxiMailingError:
        """Builds an error detected by the library (code 666) with one of the ``REASON_INVALID_*`` /
        ``REASON_FILE_NOT_FOUND`` reasons."""
        return cls(message, code=cls.CODE_LIBRARY, reason=reason, http_status=http_status, response_body=response_body)

    @classmethod
    def from_response(cls, http_status: int, body: str, reason_phrase: str = "") -> OxiMailingError:
        """Builds the error from an error answer of the API (``{"Code", "Message", "Reason"?, "Details"?}``).

        Keys are read without case. When the body holds no message, the HTTP reason phrase is used.
        """
        message = ""
        reason: str | None = None
        details: Any = None
        try:
            decoded = json.loads(body) if body.strip() != "" else None
        except ValueError:
            decoded = None
        if isinstance(decoded, dict):
            for key, value in decoded.items():
                name = str(key).lower()
                if name == "message":
                    message = _scalar_to_string(value) or ""
                elif name == "reason":
                    reason = _scalar_to_string(value)
                elif name == "details":
                    details = value
        if message == "":
            message = reason_phrase if reason_phrase != "" else f"HTTP error {http_status}"
        return cls(
            message,
            code=http_status,
            http_status=http_status,
            reason=reason,
            details=details,
            response_body=body,
        )


def _scalar_to_string(value: Any) -> str | None:
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (str, int, float)):
        return str(value)
    return None
