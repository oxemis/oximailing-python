"""Tolerant, case-insensitive reader of the JSON objects returned by the API (internal)."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

from ._paris import PARIS

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off", ""}
_DAY = re.compile(r"^\s*(\d{4})-(\d{2})-(\d{2})")
_OFFSET = re.compile(r"([+-]\d{2})(\d{2})$")
_FRACTION = re.compile(r"\.(\d+)")


class Data:
    """Reads a decoded JSON object without failing.

    Keys are matched without case; missing keys, ``null`` values and unexpected types fall back to
    the given default: an object built from an API answer never fails on a field that is absent,
    null or of another type.
    """

    __slots__ = ("_raw", "_values")

    def __init__(self, raw: Mapping[Any, Any] | None = None) -> None:
        self._raw: dict[str, Any] = {str(k): v for k, v in (raw or {}).items()}
        self._values: dict[str, Any] = {k.lower(): v for k, v in self._raw.items()}

    @staticmethod
    def of(value: Any) -> Data:
        """Reader of any decoded JSON value (anything but an object gives an empty reader)."""
        return Data(value) if isinstance(value, Mapping) else Data()

    @staticmethod
    def list_of(value: Any) -> list[Data]:
        """Readers of a JSON array of objects (anything but an array gives an empty list)."""
        if not isinstance(value, list):
            return []
        return [Data.of(item) for item in value]

    def to_dict(self) -> dict[str, Any]:
        """Original data, with its original keys."""
        return dict(self._raw)

    def has(self, key: str) -> bool:
        return key.lower() in self._values

    def raw(self, key: str) -> Any:
        return self._values.get(key.lower())

    def string(self, key: str, default: str = "") -> str:
        value = self.nullable_string(key)
        return default if value is None else value

    def nullable_string(self, key: str) -> str | None:
        return to_string(self.raw(key))

    def integer(self, key: str, default: int = 0) -> int:
        value = self.nullable_int(key)
        return default if value is None else value

    def nullable_int(self, key: str) -> int | None:
        return to_int(self.raw(key))

    def decimal(self, key: str, default: float = 0.0) -> float:
        value = self.raw(key)
        if isinstance(value, bool):
            return float(value)
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value.strip())
            except ValueError:
                return default
        return default

    def boolean(self, key: str, default: bool = False) -> bool:
        value = self.nullable_bool(key)
        return default if value is None else value

    def nullable_bool(self, key: str) -> bool | None:
        value = self.raw(key)
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return value != 0
        if isinstance(value, str):
            text = value.strip().lower()
            if text in _TRUE:
                return True
            if text in _FALSE:
                return False
        return None

    def data(self, key: str) -> Data:
        """Nested object (empty reader when absent)."""
        return Data.of(self.raw(key))

    def data_list(self, key: str) -> list[Data]:
        """Nested array of objects."""
        return Data.list_of(self.raw(key))

    def string_list(self, key: str) -> list[str]:
        """Nested array of scalars, as strings."""
        value = self.raw(key)
        if not isinstance(value, list):
            return []
        return [s for s in (to_string(item) for item in value) if s is not None]

    def nullable_dict(self, key: str) -> dict[str, Any] | None:
        """Nested object as a dict (``None`` when absent or not an object)."""
        value = self.raw(key)
        if isinstance(value, Mapping):
            return {str(k): v for k, v in value.items()}
        return None

    def json_dict(self, key: str) -> dict[str, Any]:
        """Nested object, also when the API sends it as a JSON string (empty dict otherwise)."""
        value = self.raw(key)
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                return {}
        if isinstance(value, Mapping):
            return {str(k): v for k, v in value.items()}
        return {}

    def int_list(self, key: str) -> list[int]:
        """Comma-separated list of integers (``"12,13"``) or JSON array of integers."""
        value = self.raw(key)
        if isinstance(value, bool):
            return []
        if isinstance(value, int):
            return [value]
        if isinstance(value, str):
            value = value.split(",")
        if not isinstance(value, list):
            return []
        result: list[int] = []
        for item in value:
            if isinstance(item, bool):
                continue
            if isinstance(item, int):
                result.append(item)
            elif isinstance(item, str):
                number = to_int(item)
                if number is not None:
                    result.append(number)
        return result

    def instant(self, key: str) -> datetime | None:
        """Instant (RFC 3339, or ``"Y-m-d H:i:s"`` in the time zone of the API)."""
        return parse_instant(self.nullable_string(key))

    def day(self, key: str) -> date | None:
        """Calendar day (``"YYYY-MM-DD"``, possibly followed by a time that is ignored)."""
        return parse_day(self.nullable_string(key))


def to_string(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else str(value)
    return None


def to_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(text)
        except ValueError:
            pass
        try:
            return int(float(text))
        except (ValueError, OverflowError):
            return None
    return None


def parse_instant(value: str | None) -> datetime | None:
    """Reads an instant. Without offset, the time is in the time zone of the API (Paris).

    Returns ``None`` when the value is absent, empty, ``"0000-00-00..."`` or unreadable.
    """
    if value is None:
        return None
    text = value.strip()
    if text == "" or text.startswith("0000-00-00"):
        return None
    if text[-1:] in ("Z", "z"):
        text = text[:-1] + "+00:00"
    text = _OFFSET.sub(r"\1:\2", text) if re.search(r"[T ]\d{2}:\d{2}.*[+-]\d{4}$", text) else text
    # Python 3.10 only reads 3 or 6 digits of fractions of a second.
    text = _FRACTION.sub(lambda m: "." + (m.group(1) + "000000")[:6], text, count=1)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=PARIS)
    return parsed


def parse_day(value: str | None) -> date | None:
    """Reads a calendar day (the beginning of the value, ``"YYYY-MM-DD"``)."""
    if value is None:
        return None
    match = _DAY.match(value)
    if match is None or match.group(1) == "0000":
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def parse_day_or_instant(value: str | None) -> date | None:
    """Reads a day; when the value is an instant with an offset, its day in Paris."""
    if value is None:
        return None
    text = value.strip()
    if len(text) > 10:
        instant = parse_instant(text)
        if instant is not None:
            return instant.astimezone(PARIS).date()
    return parse_day(text)


def format_instant(value: datetime | None) -> str | None:
    """Formats an instant for the API (RFC 3339). A naive datetime is taken as local time."""
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        value = value.astimezone()
    return value.replace(microsecond=0).isoformat()
