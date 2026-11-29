"""Tracking and history components."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any, ClassVar

from .._data import Data
from ..errors import OxiMailingError
from ..objects import (
    Event,
    HistoryLog,
    HistorySending,
    Report,
    SendingStatistics,
    Statistics,
    StatisticsBySending,
)
from ._base import Component, SendingIds, account, format_date, id_list


class TrackingAPI(Component):
    """Tracking of your emails: events, statistics and report URLs. Tracking must be enabled on the
    message (``Message.track_emails = True``).

    See https://api.oximailing.com/doc/#/tracking
    """

    EVENT_TYPE_ALL: ClassVar[str] = "all"
    EVENT_TYPE_CLICK: ClassVar[str] = "click"
    EVENT_TYPE_OPEN: ClassVar[str] = "open"
    EVENT_TYPE_UNSUB: ClassVar[str] = "unsub"
    EVENT_TYPE_SOFT_BOUNCE: ClassVar[str] = "softbounce"
    EVENT_TYPE_HARD_BOUNCE: ClassVar[str] = "hardbounce"
    EVENT_TYPE_SENT: ClassVar[str] = "sent"
    EVENT_TYPE_COMPLAINT: ClassVar[str] = "complaint"

    LANGUAGE_EN: ClassVar[str] = "en"
    LANGUAGE_FR: ClassVar[str] = "fr"

    def get_events(
        self,
        event_type: str | Iterable[str],
        email: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        sending_id: int | None = None,
        tracking_account_id: str = "",
    ) -> list[Event]:
        """Gets the events recorded on your tracked emails.

        Period:

        - no date: the last 7 days;
        - only ``end``: from ``end`` - 7 days; only ``start``: until ``start`` + 7 days;
        - both dates: the period as is, without length limit;
        - ``start`` can't be older than 3 years: an older start is moved to 3 years ago and the end is
          then recomputed to start + 7 days.

        ``end`` is excluded. When you filter on a sending without tracking account, the other tracking
        accounts are searched if the default one has no event for this sending (giving the account is
        faster).

        :param event_type: type(s) of events: one of the ``EVENT_TYPE_*`` constants, an iterable of them,
            or a string like ``"open,click"``. ``EVENT_TYPE_ALL`` for everything (``"sent"`` is only
            available on selected accounts).
        :param email: only the events of this address.
        :param start: minimum date of the events.
        :param end: maximum date of the events (excluded).
        :param sending_id: only the events of this sending.
        :param tracking_account_id: tracking account (``""`` = default account).
        :return: the events (empty list if none).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/tracking/get_events
        """
        types = event_type if isinstance(event_type, str) else ",".join(t.strip() for t in event_type)
        json = self._transport.request(
            "GET",
            "/events",
            query={
                "type": types,
                "email": email or None,
                "start": format_date(start),
                "end": format_date(end),
                "sendingid": sending_id or None,
                "trackingaccountid": account(tracking_account_id),
            },
        ).json()
        return [Event._from_data(e) for e in Data.of(json).data_list("data")]

    def get_report_url(self, sending_id: int, lng: str = "en") -> str:
        """Gets the URL of the tracking report of a sending. When several reports are returned, the first
        one is given: see :meth:`get_reports`.

        :param lng: language of the report: ``LANGUAGE_EN`` (default) or ``LANGUAGE_FR``.
        :return: URL of the report (``""`` if none).
        :raises OxiMailingError: 404 when the sending is unknown.
        See https://api.oximailing.com/doc/#/tracking/get_report
        """
        reports = self.get_reports(sending_id, lng)
        return reports[0].url if reports else ""

    def get_reports(self, sending_ids: SendingIds, lng: str = "en") -> list[Report]:
        """Gets the URLs of the tracking reports of one or several sendings. Sendings of the same tracking
        campaign share one report: there is one entry per campaign.

        :param sending_ids: one ID, an iterable of IDs, or ``"12,13"``.
        :param lng: language of the reports: ``LANGUAGE_EN`` (default) or ``LANGUAGE_FR``.
        :raises OxiMailingError: 404 when no sending is known.
        See https://api.oximailing.com/doc/#/tracking/get_report
        """
        json = self._transport.request("GET", "/report", query={"sendingid": id_list(sending_ids), "lng": lng}).json()
        return [Report._from_data(r) for r in Data.list_of(json)]

    def get_statistics(
        self, sending_ids: SendingIds | None = None, start: datetime | None = None, end: datetime | None = None
    ) -> Statistics | None:
        """Gets the statistics of sendings, summed into one object: either of the given sendings, or of the
        sendings made between two dates.

        Dates: when only one is given, the period is 30 days; ``start`` can't be older than 365 days.

        :param sending_ids: sending ID(s) (one, an iterable, or ``"12,13"``), or ``None`` to use the dates.
        :param start: minimum date of the sendings (only without sending IDs).
        :param end: maximum date of the sendings (only without sending IDs).
        :return: ``None`` when no tracking is found.
        :raises OxiMailingError: ``REASON_INVALID_ARGUMENT`` when both or none of sending IDs and dates are
            given.
        See https://api.oximailing.com/doc/#/tracking/get_statistics
        """
        query = _statistics_query(sending_ids, start, end, by_sending=False)
        json = self._transport.request("GET", "/statistics", query=query).json()
        return Statistics._from_data(Data.of(json)) if isinstance(json, dict) else None

    def get_statistics_by_sending(
        self, sending_ids: SendingIds | None = None, start: datetime | None = None, end: datetime | None = None
    ) -> StatisticsBySending | None:
        """Gets the statistics with one entry per sending, to attribute them to your campaigns. Same
        parameters as :meth:`get_statistics`.

        :return: ``None`` when no tracking is found.
        :raises OxiMailingError: ``REASON_INVALID_ARGUMENT`` when both or none of sending IDs and dates are
            given.
        See https://api.oximailing.com/doc/#/tracking/get_statistics
        """
        query = _statistics_query(sending_ids, start, end, by_sending=True)
        json = self._transport.request("GET", "/statistics", query=query).json()
        if not isinstance(json, dict):
            return None
        data = Data.of(json)
        meta = data.data("query")
        return StatisticsBySending(
            sendings=tuple(SendingStatistics._from_data(item) for item in data.data_list("data")),
            sending_ids_not_found=tuple(data.int_list("SendingIdsNotFound")),
            start_date=meta.instant("x-startdate"),
            end_date=meta.instant("x-enddate"),
        )


def _statistics_query(
    sending_ids: SendingIds | None, start: datetime | None, end: datetime | None, *, by_sending: bool
) -> dict[str, Any]:
    ids = "" if sending_ids is None else id_list(sending_ids)
    has_dates = start is not None or end is not None
    if ids != "" and has_dates:
        raise OxiMailingError.library(
            OxiMailingError.REASON_INVALID_ARGUMENT, "Give either sending IDs or dates, not both."
        )
    if ids == "" and not has_dates:
        raise OxiMailingError.library(OxiMailingError.REASON_INVALID_ARGUMENT, "Give sending IDs or at least one date.")
    return {
        "sendingid": ids or None,
        "start": format_date(start),
        "end": format_date(end),
        "bysending": "1" if by_sending else None,
    }


class HistoryAPI(Component):
    """History of your sendings, and delivery logs.

    See https://api.oximailing.com/doc/#/history
    """

    TYPE_ALL: ClassVar[str] = "all"
    """Every sending."""
    TYPE_SMTP: ClassVar[str] = "smtp"
    """Emails sent through the SMTP access (grouped by hour)."""
    TYPE_CAMPAIGN: ClassVar[str] = "campaign"
    """Campaigns, from the OxiMailing software or from the web application."""
    TYPE_API: ClassVar[str] = "api"
    """Sendings of your own program through this API."""

    SOURCE_SOFTWARE: ClassVar[str] = "software"
    """Sent with the OxiMailing software installed on a computer."""
    SOURCE_APP: ClassVar[str] = "app"
    """Sent with the OxiMailing web application."""
    SOURCE_API: ClassVar[str] = "api"
    """Sent by your own program through the API."""

    def get_sendings(
        self,
        sending_type: str = "all",
        start: datetime | None = None,
        end: datetime | None = None,
        sending_id: int | None = None,
        source: str | None = None,
    ) -> list[HistorySending]:
        """Gets the sendings made on your account.

        Period: no date = the last 7 days; only ``end``: from ``end`` - 7 days; only ``start``: until
        ``start`` + 7 days; 365 days at most.

        :param sending_type: ``TYPE_ALL`` (default), ``TYPE_SMTP``, ``TYPE_CAMPAIGN`` or ``TYPE_API``.
        :param start: minimum date of the sendings.
        :param end: maximum date of the sendings.
        :param sending_id: only this sending.
        :param source: only the sendings made with this tool: ``SOURCE_SOFTWARE``, ``SOURCE_APP`` or
            ``SOURCE_API`` (excludes SMTP sendings).
        :return: most recent first (empty list if none).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/history/get_history
        """
        json = self._transport.request(
            "GET",
            "/history",
            query={
                "type": sending_type,
                "start": format_date(start),
                "end": format_date(end),
                "sendingid": sending_id,
                "source": source,
            },
        ).json()
        return [HistorySending._from_data(s) for s in Data.of(json).data_list("data")]

    def get_logs(self, email: str, start: datetime | None = None, end: datetime | None = None) -> list[HistoryLog]:
        """Gets the delivery logs of an address: the technical answers of the server of the recipient. Logs
        must be activated on your account: contact the support (HTTP 503 otherwise).

        Period: no date = the last 7 days; 7 days at most.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/history/get_history_logs
        """
        json = self._transport.request(
            "GET", "/history/logs", query={"email": email, "start": format_date(start), "end": format_date(end)}
        ).json()
        return [HistoryLog._from_data(log) for log in Data.list_of(json)]
