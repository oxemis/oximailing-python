"""Account components: user, senders, tracking accounts, callbacks."""

from __future__ import annotations

from typing import ClassVar

from .._data import Data
from ..objects import Callback, SenderList, TrackingAccount, User
from ._base import Component, account


class UserAPI(Component):
    """Your OxiMailing account.

    See https://api.oximailing.com/doc/#/user
    """

    def get_user(self) -> User:
        """Gets information about your account: company name, credits and their validity, subscription,
        daily limit, features of the API, tracking accounts, SMTP access, scheduled maintenance.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/user/get_user
        """
        return User._from_data(Data.of(self._transport.request("GET", "/user").json()))


class SendersAPI(Component):
    """Authorized senders. To send from an address, it must be a validated sender (or belong to an
    authenticated domain, see ``domains_api``). When you add an address, a validation email is sent to it;
    the address stays pending until the link of this email is clicked.

    See https://api.oximailing.com/doc/#/senders
    """

    LANGUAGE_EN: ClassVar[str] = "en"
    LANGUAGE_FR: ClassVar[str] = "fr"

    def get_senders(self) -> SenderList:
        """Gets the validated and pending senders in one call.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/senders/get_senders
        """
        return SenderList._from_data(Data.of(self._transport.request("GET", "/senders").json()))

    def get_validated_senders(self) -> list[str]:
        """Gets the addresses that can be used as sender (empty list if none).

        :raises OxiMailingError:
        """
        return list(self.get_senders().validated)

    def get_pending_senders(self) -> list[str]:
        """Gets the addresses waiting for validation (empty list if none).

        :raises OxiMailingError:
        """
        return list(self.get_senders().pending)

    def add_sender(self, email: str, language: str = "en") -> None:
        """Adds a sender. A validation email is sent to the address: it becomes a validated sender once
        the link of this email is clicked. The address is sent in the body of the request.

        :param email: address to add.
        :param language: language of the validation email: ``LANGUAGE_EN`` (``"en"``, default) or
            ``LANGUAGE_FR`` (``"fr"``).
        :raises OxiMailingError: 400 when the address is invalid.
        See https://api.oximailing.com/doc/#/senders/post_senders
        """
        self._transport.request("POST", "/senders", form={"email": email, "lng": language})

    def delete_sender(self, email: str) -> None:
        """Removes a sender.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/senders/delete_senders
        """
        # The API reads this parameter from the query string only for DELETE.
        self._transport.request("DELETE", "/senders", query={"email": email})


class TrackingAccountsAPI(Component):
    """Tracking accounts. Each one has its own unsubscribe list and records its own events.

    See https://api.oximailing.com/doc/#/tracking/get_trackingaccounts
    """

    CAPTION_MAX_LENGTH: ClassVar[int] = 25
    """Maximum length of a caption."""

    def get_tracking_accounts(self) -> list[TrackingAccount]:
        """Gets your tracking accounts.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/tracking/get_trackingaccounts
        """
        json = self._transport.request("GET", "/trackingaccounts").json()
        return [TrackingAccount._from_data(a) for a in Data.list_of(json)]

    def rename_tracking_account(self, tracking_account_id: str, caption: str) -> None:
        """Gives an internal caption to a tracking account (never shown to your recipients).

        :param caption: new caption (25 characters at most; ``""`` removes it).
        :raises OxiMailingError: 400 when the tracking account is unknown.
        See https://api.oximailing.com/doc/#/tracking/post_trackingaccounts
        """
        self._transport.request(
            "POST", "/trackingaccounts", form={"trackingaccountid": tracking_account_id, "caption": caption}
        )


class CallbacksAPI(Component):
    """Callbacks: a URL of your system that OxiMailing calls when events are recorded (one per tracking
    account).

    Your URL must answer ``OK`` with HTTP 200 when it is called with ``test=1``, and when it receives a
    posted file ``data.json`` holding the events (same structure as the ``data`` part of
    ``tracking_api.get_events()``).

    See https://api.oximailing.com/doc/#/callbacks
    """

    MIN_INTERVAL: ClassVar[int] = 300
    """Minimum interval between two calls of the callback, in seconds."""

    def get_callback(self, tracking_account_id: str = "") -> Callback | None:
        """Gets the callback of a tracking account.

        :param tracking_account_id: tracking account (``""`` = default account).
        :return: ``None`` when no callback is set.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/callbacks/get_callbacks
        """
        json = self._transport.request(
            "GET", "/callbacks", query={"trackingaccountid": account(tracking_account_id)}
        ).json()
        return Callback._from_data(Data.of(json)) if isinstance(json, dict) else None

    def set_callback(self, url: str, min_interval: int | None = None, tracking_account_id: str = "") -> None:
        """Sets the callback of a tracking account. The API calls the URL in test mode first: it must
        answer ``OK``.

        :param min_interval: minimum time between two calls, in seconds (300 at least; ``None``: default
            of the API).
        :param tracking_account_id: tracking account (``""`` = default account).
        :raises OxiMailingError: 400 when the URL is invalid or does not answer ``OK``.
        See https://api.oximailing.com/doc/#/callbacks/post_callbacks
        """
        self._transport.request(
            "POST",
            "/callbacks",
            form={"url": url, "mininterval": min_interval, "trackingaccountid": account(tracking_account_id)},
        )

    def delete_callback(self, tracking_account_id: str = "") -> None:
        """Removes the callback of a tracking account.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/callbacks/delete_callbacks
        """
        self._transport.request("DELETE", "/callbacks", query={"trackingaccountid": account(tracking_account_id)})
