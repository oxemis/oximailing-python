"""Exclusion lists components: unsubscribe lists, bounce list, spam complaints."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import TypeVar

from .._data import Data
from .._transport import ApiResponse
from ..objects import (
    BouncedEmail,
    Complaint,
    ExclusionEntry,
    ExclusionListPage,
    TrackingAccountSyncInfo,
    UnsubscribedEmail,
)
from ._base import Component, Emails, account, email_list

_E = TypeVar("_E", bound=ExclusionEntry)


def _page(response: ApiResponse, build: Callable[[Data], _E]) -> ExclusionListPage[_E]:
    data = Data.of(response.json())
    query = data.data("query")
    return ExclusionListPage(
        entries=tuple(build(item) for item in data.data_list("data")),
        sync_version=query.nullable_string("x-oximailing-cs"),
        last_id=query.nullable_int("x-oximailing-lastid"),
        details_complete=query.boolean("x-oximailing-details") if query.has("x-oximailing-details") else None,
    )


def _iterate(fetch: Callable[[int], ExclusionListPage[_E]], last_id: int, page_size: int) -> Iterator[_E]:
    while True:
        page = fetch(last_id)
        yield from page.entries
        max_id = page.max_id
        if max_id is None or len(page) < page_size or max_id <= last_id:
            return
        last_id = max_id


class BlacklistsAPI(Component):
    """Unsubscribe lists: the addresses of the recipients who unsubscribed. Each tracking account has its
    own unsubscribe list; when ``tracking_account_id`` is ``""`` (default), the default tracking account is
    used (see ``tracking_accounts_api``). Recipients of the unsubscribe list are filtered out of your
    sendings.

    The historical name of the route is ``/blacklists``.

    See https://api.oximailing.com/doc/#/blacklists
    """

    def get_blacklisted_emails(self, last_id: int = -1, tracking_account_id: str = "") -> dict[int, str]:
        """Gets the addresses of an unsubscribe list (all of them, or those added after ``last_id``).
        See :meth:`get_entries` for pagination, details and synchronisation counters.

        :param last_id: only the addresses added after this ID (-1: all).
        :param tracking_account_id: tracking account (``""`` = default account).
        :return: addresses indexed by their ID (empty dict if the list is empty).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/blacklists/get_blacklists
        """
        page = self.get_entries(last_id, None, False, tracking_account_id)
        return {entry.id: entry.email for entry in page.entries}

    def get_entries(
        self, last_id: int = -1, limit: int | None = None, details: bool = False, tracking_account_id: str = ""
    ) -> ExclusionListPage[UnsubscribedEmail]:
        """Gets one page of an unsubscribe list, with its synchronisation counters.

        Pagination: with a ``limit``, entries are returned by ascending ID; pass the highest ID received
        (``ExclusionListPage.max_id``) as ``last_id`` of the next call, until a page is empty or shorter
        than ``limit`` (or use :meth:`iterate_entries`). Without ``limit``, everything after ``last_id`` is
        returned in one answer.

        :param last_id: only the entries after this ID (-1: from the beginning).
        :param limit: maximum number of entries (``None``: no limit).
        :param details: also get the date and the source of each unsubscription.
        :param tracking_account_id: tracking account (``""`` = default account).
        :return: the page (empty when there is nothing to return).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/blacklists/get_blacklists
        """
        response = self._transport.request(
            "GET",
            "/blacklists",
            query={
                "lastid": last_id if last_id >= 0 else None,
                "limit": limit,
                "details": 1 if details else None,
                "trackingaccountid": account(tracking_account_id),
            },
        )
        return _page(response, UnsubscribedEmail._from_data)

    def iterate_entries(
        self, last_id: int = -1, page_size: int = 5000, details: bool = False, tracking_account_id: str = ""
    ) -> Iterator[UnsubscribedEmail]:
        """Iterates over every entry of an unsubscribe list, page by page.

        :param last_id: start after this ID (-1: from the beginning).
        :param page_size: entries per call (default 5000).
        :param details: also get the date and the source of each unsubscription.
        :param tracking_account_id: tracking account (``""`` = default account).
        :raises OxiMailingError:
        """
        size = max(1, page_size)
        return _iterate(lambda lid: self.get_entries(lid, size, details, tracking_account_id), last_id, size)

    def get_sync_info(self, force: bool = False) -> list[TrackingAccountSyncInfo]:
        """Gets the synchronisation counters of the unsubscribe lists of every tracking account in one
        call, without any address: compare them with yours to download only the lists that changed (see
        :class:`TrackingAccountSyncInfo`).

        :param force: bypass the cache of the API and query the source now. Expensive: keep it for
            refreshes asked by a user, not for scheduled synchronisations.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/blacklists/get_blacklists
        """
        json = self._transport.request("GET", "/blacklists", query={"info": 1, "force": 1 if force else None}).json()
        return [TrackingAccountSyncInfo._from_data(a) for a in Data.of(json).data_list("Accounts")]

    def add_emails(self, emails: Emails, tracking_account_id: str = "") -> None:
        """Adds addresses to an unsubscribe list (sent in the body of the request, not in the URL).

        :param emails: addresses (iterable, or string separated by ``;``).
        :param tracking_account_id: tracking account (``""`` = default account).
        :raises OxiMailingError: 400 "Invalid e-mail list." when no address is valid.
        See https://api.oximailing.com/doc/#/blacklists/post_blacklists
        """
        self._transport.request(
            "POST",
            "/blacklists",
            query={"trackingaccountid": account(tracking_account_id)},
            json_body={"Emails": email_list(emails)},
        )

    def remove_emails(self, emails: Emails, tracking_account_id: str = "") -> None:
        """Removes addresses from an unsubscribe list: these recipients can receive your emails again.

        :param emails: addresses (iterable, or string separated by ``;``).
        :param tracking_account_id: tracking account (``""`` = default account).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/blacklists/delete_blacklists
        """
        self._transport.request(
            "DELETE",
            "/blacklists",
            query={"trackingaccountid": account(tracking_account_id)},
            json_body={"Emails": email_list(emails)},
        )


class BouncesAPI(Component):
    """Bounce list: invalid addresses (permanent errors) of your account. They are filtered out of your
    sendings.

    See https://api.oximailing.com/doc/#/bounces
    """

    def get_bounced_emails(self, last_id: int = -1) -> dict[int, str]:
        """Gets the addresses of the bounce list (all of them, or those added after ``last_id``).
        See :meth:`get_entries` for pagination, details and synchronisation counters.

        :return: addresses indexed by their ID (empty dict if the list is empty).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/bounces/get_bounces
        """
        return {entry.id: entry.email for entry in self.get_entries(last_id).entries}

    def get_entries(
        self, last_id: int = -1, limit: int | None = None, details: bool = False, force: bool = False
    ) -> ExclusionListPage[BouncedEmail]:
        """Gets one page of the bounce list, with its synchronisation counters.

        Pagination: with a ``limit``, entries are returned by ascending ID; pass the highest ID received
        (``ExclusionListPage.max_id``) as ``last_id`` of the next call, until a page is empty or shorter
        than ``limit`` (or use :meth:`iterate_entries`).

        :param last_id: only the entries after this ID (-1: from the beginning).
        :param limit: maximum number of entries (``None``: no limit).
        :param details: also get the date, the type and the reason of each bounce.
        :param force: bypass the cache of the API (data may otherwise be a few minutes old). Expensive:
            only for refreshes asked by a user, and only on the first page.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/bounces/get_bounces
        """
        response = self._transport.request(
            "GET",
            "/bounces",
            query={
                "lastid": last_id if last_id >= 0 else None,
                "limit": limit,
                "details": 1 if details else None,
                "force": 1 if force else None,
            },
        )
        return _page(response, BouncedEmail._from_data)

    def iterate_entries(
        self, last_id: int = -1, page_size: int = 5000, details: bool = False
    ) -> Iterator[BouncedEmail]:
        """Iterates over every entry of the bounce list, page by page.

        :param page_size: entries per call (default 5000).
        :param details: also get the date, the type and the reason of each bounce.
        :raises OxiMailingError:
        """
        size = max(1, page_size)
        return _iterate(lambda lid: self.get_entries(lid, size, details), last_id, size)

    def add_emails(self, emails: Emails) -> None:
        """Adds addresses to the bounce list (sent in the body of the request, not in the URL).

        :param emails: addresses (iterable, or string separated by ``;``).
        :raises OxiMailingError: 400 "Invalid e-mail list." when no address is valid.
        See https://api.oximailing.com/doc/#/bounces/post_bounces
        """
        self._transport.request("POST", "/bounces", json_body={"Emails": email_list(emails)})

    def remove_emails(self, emails: Emails) -> None:
        """Removes addresses from the bounce list: they can receive your emails again.

        :param emails: addresses (iterable, or string separated by ``;``).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/bounces/delete_bounces
        """
        self._transport.request("DELETE", "/bounces", json_body={"Emails": email_list(emails)})


class ComplaintsAPI(Component):
    """Spam complaints: notifications sent by the email operators when recipients click on "report spam".
    These addresses are blocked for your next sendings (contact the support to remove one).

    See https://api.oximailing.com/doc/#/complaints
    """

    def get_complaints(self) -> list[Complaint]:
        """Gets the spam complaints received on your emails (empty list if none).

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/complaints/get_complaints
        """
        json = self._transport.request("GET", "/complaints").json()
        return [Complaint._from_data(c) for c in Data.list_of(json)]
