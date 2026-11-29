"""Base of the components (internal)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from .._data import format_instant
from .._transport import Transport

#: Sending IDs: one ID, ``"12,13"``, or an iterable of IDs.
SendingIds = int | str | Iterable[int | str]

#: E-mail addresses: one address, ``"a@example.com;b@example.com"``, or an iterable of addresses.
Emails = str | Iterable[str]


class Component:
    """Base class of the components. All components of a client share its HTTP transport."""

    def __init__(self, transport: Transport) -> None:
        self._transport = transport


def format_date(value: datetime | None) -> str | None:
    """Formats a date for the API (RFC 3339). A naive datetime is taken as local time."""
    return format_instant(value)


def email_list(emails: Emails) -> list[str]:
    """Normalizes addresses (iterable or ``"a;b"`` string) into a list of trimmed, non-empty strings."""
    items = emails.split(";") if isinstance(emails, str) else emails
    return [e.strip() for e in items if e.strip() != ""]


def id_list(sending_ids: SendingIds) -> str:
    """Normalizes sending IDs (``"1,2"``, ``1`` or ``[1, 2]``) into ``"1,2"``."""
    if isinstance(sending_ids, bool):
        raise TypeError("A sending ID must be an integer or a string.")
    if isinstance(sending_ids, int):
        return str(sending_ids)
    items = sending_ids.split(",") if isinstance(sending_ids, str) else sending_ids
    return ",".join(s for s in (str(i).strip() for i in items) if s != "")


def account(tracking_account_id: str) -> str | None:
    """Tracking account parameter: ``""`` means the default account (parameter not sent)."""
    return tracking_account_id if tracking_account_id != "" else None
