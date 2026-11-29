"""Sending component."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any

from .._data import Data
from .._transport import encode_json
from ..errors import OxiMailingError
from ..message import Message
from ..objects import CapacityCheck, ScheduledSending, Sending
from ._base import Component, format_date

#: A planned sending for ``check_capacities()``: a number of emails, or (number, date or None).
Planning = int | tuple[int, datetime | None]


class SendAPI(Component):
    """Sending of messages: send now or schedule, check the sending capacity, manage the scheduled
    sendings.

    See https://api.oximailing.com/doc/#/send
    """

    def send(self, message: Message) -> Sending:
        """Sends a message (now, or at its scheduled date).

        Each call is followed by a pause of one second on the API side: send many recipients per message,
        or several messages with :meth:`send_multiple`, rather than one call per email.

        Errors worth handling (:class:`OxiMailingError`):

        - 400 with ``reason == OxiMailingError.REASON_UNKNOWN_MERGE_FIELDS``: ``{{fields}}`` of the message
          are missing in the metadata of recipients (``details`` says which ones);
        - 403: sender not validated, CC/BCC filtered, option reserved to premium accounts...;
        - 406 with ``reason == OxiMailingError.REASON_DATA_QUALITY``: too many invalid or filtered
          recipients, the sending is refused;
        - 413: message too large.

        :return: sending ID, accepted and blocked recipients.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/send/post_send
        """
        return self.send_json(encode_json(message.to_api_dict()))

    def send_multiple(self, messages: Iterable[Message]) -> list[Sending]:
        """Sends several messages in one call (one sending each). The API checks them all before sending
        any: if one is refused, none is sent.

        :return: one result per message, in the same order.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/send/post_send
        """
        payload = [m.to_api_dict() for m in messages]
        if not payload:
            return []
        return self.send_json_multiple(encode_json(payload))

    def send_json(self, message: str | Mapping[str, Any]) -> Sending:
        """Sends a message given as its JSON representation (a string, or a dict that is encoded).

        When the JSON holds several sendings (an array), the result of the first one is returned: use
        :meth:`send_json_multiple` to get all of them.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/send/post_send
        """
        results = self.send_json_multiple(message)
        if not results:
            raise OxiMailingError.library(OxiMailingError.REASON_INVALID_RESPONSE, "Empty answer from API to /send.")
        return results[0]

    def send_json_multiple(self, messages: str | Mapping[str, Any] | Sequence[Mapping[str, Any]]) -> list[Sending]:
        """Sends one or several sendings given as JSON (an object or an array of objects; a string is sent
        as is, anything else is encoded).

        :return: one result per sending.
        :raises OxiMailingError:
        """
        raw = messages if isinstance(messages, str) else encode_json(messages)
        json = self._transport.request("POST", "/send", raw_json=raw).json()
        if isinstance(json, list):
            return [Sending._from_data(item) for item in Data.list_of(json)]
        if isinstance(json, dict):
            return [Sending._from_data(Data.of(json))]
        return []

    def check_capacity(self, nb_mails: int, sending_date: datetime | None = None) -> CapacityCheck:
        """Checks whether a sending will be possible, without sending anything: nothing is reserved and no
        credit is consumed. Checks the available volume (subscription of the period and credits, minus what
        is already sent or scheduled), the maximum per sending and the daily quota.

        :param nb_mails: number of emails you intend to send.
        :param sending_date: planned date (``None``: immediate sending; 90 days ahead at most).
        :raises OxiMailingError: 400 for a non-positive number or an invalid date.
        See https://api.oximailing.com/doc/#/send/post_send_check
        """
        return self.check_capacities([(nb_mails, sending_date)])

    def check_capacities(self, plannings: Iterable[Planning]) -> CapacityCheck:
        """Checks several planned sendings at once. They are evaluated one after another and see each
        other: two sendings of 600 emails against a quota of 1000 per day make the second one fail.

        :param plannings: numbers of emails, or ``(number of emails, date or None)`` tuples.
        :raises OxiMailingError: ``REASON_INVALID_ARGUMENT`` when ``plannings`` is empty.
        See https://api.oximailing.com/doc/#/send/post_send_check
        """
        payload: list[dict[str, Any]] = []
        for planning in plannings:
            nb_mails, when = (planning, None) if isinstance(planning, int) else planning
            item: dict[str, Any] = {"NbMails": nb_mails}
            date = format_date(when)
            if date is not None:
                item["ScheduledDateTime"] = date
            payload.append(item)
        if not payload:
            raise OxiMailingError.library(
                OxiMailingError.REASON_INVALID_ARGUMENT, "At least one sending to check is required."
            )
        body: Any = payload[0] if len(payload) == 1 else payload
        json = self._transport.request("POST", "/send/check", json_body=body).json()
        return CapacityCheck._from_data(Data.of(json))

    def get_scheduled(self) -> list[ScheduledSending]:
        """Gets the scheduled sendings that are not sent yet (empty list if none).

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/send/get_scheduled
        """
        json = self._transport.request("GET", "/scheduled").json()
        return [ScheduledSending._from_data(s) for s in Data.list_of(json)]

    def delete_scheduled(self, sending_id: int) -> None:
        """Cancels a scheduled sending.
        :raises OxiMailingError: 404 when the sending is not found.
        See https://api.oximailing.com/doc/#/send/delete_scheduled
        """
        self._transport.request("DELETE", "/scheduled", query={"sendingid": sending_id})
