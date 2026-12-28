"""Contact lists component."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from typing import Any, ClassVar

from .._data import Data, to_int
from .._transport import encode_json
from ..errors import OxiMailingError
from ..message import Recipient
from ..objects import ContactDeleteResult, ContactImportResult, ContactList, ContactPage
from ._base import Component, Emails, email_list

#: Contacts to add: addresses, ``{address: {field: value}}``, or rows with an ``"email"`` key.
Contacts = Mapping[str, Mapping[str, Any] | None] | Iterable[str | Mapping[str, Any]]


class ListsAPI(Component):
    """Contact lists managed in OxiMailing, and their contacts. To send a message to a list, see
    ``Message.set_list()``.

    See https://api.oximailing.com/doc/#/contacts
    """

    MODE_IGNORE: ClassVar[str] = "ignore"
    """Contacts already in the list are not imported again."""
    MODE_INSERT: ClassVar[str] = "insert"
    """Every contact is imported, duplicates included."""
    MODE_UPDATE: ClassVar[str] = "update"
    """Contacts already in the list are updated with the new values."""

    def get_lists(self, with_types: bool = False, with_counts: bool = True) -> list[ContactList]:
        """Gets your contact lists (empty list if you have none).

        :param with_types: also get the label and type of the fields, and the base fields
            (``ContactList.extra_field_definitions``, ``base_fields``).
        :param with_counts: count the contacts of each list (default). ``False`` is much faster on large
            accounts: ``nb_contacts`` is then ``None``.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/contacts/get_lists
        """
        json = self._transport.request(
            "GET",
            "/lists",
            query={"withTypes": "true" if with_types else None, "withCounts": None if with_counts else "0"},
        ).json()
        return [ContactList._from_data(item) for item in Data.list_of(json)]

    def get_list(self, list_id: int, with_types: bool = False) -> ContactList | None:
        """Gets one contact list.

        :param with_types: also get the label and type of the fields, and the base fields.
        :return: ``None`` when there is no list with this ID.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/contacts/get_lists__ListId_
        """
        try:
            json = self._transport.request(
                "GET", f"/lists/{int(list_id)}", query={"withTypes": "true" if with_types else None}
            ).json()
        except OxiMailingError as e:
            if e.http_status == 404:
                return None
            raise
        return ContactList._from_data(Data.of(json)) if isinstance(json, dict) else None

    def create_list(self, name: str, extra_fields: Iterable[str] = ()) -> ContactList:
        """Creates an empty list.

        :param name: name of the list.
        :param extra_fields: custom fields stored with each contact, in addition to the base fields
            (e.g. ``["CustomerName", "CustomerId"]``).
        :return: the new list.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/contacts/post_lists_
        """
        form: dict[str, Any] = {"name": name}
        fields = list(extra_fields)
        if fields:
            form["structure"] = ";".join(fields)
        return ContactList._from_data(Data.of(self._transport.request("POST", "/lists", form=form).json()))

    def rename_list(self, list_id: int, new_name: str) -> ContactList:
        """Renames a list.

        :return: the list, updated.
        :raises OxiMailingError: 404 when there is no list with this ID.
        See https://api.oximailing.com/doc/#/contacts/post_lists__ListId__rename
        """
        json = self._transport.request("POST", f"/lists/{int(list_id)}/rename", form={"name": new_name}).json()
        return ContactList._from_data(Data.of(json))

    def delete_list(self, list_id: int) -> None:
        """Deletes a list and its contacts, permanently.
        :raises OxiMailingError: 404 when there is no list with this ID.
        See https://api.oximailing.com/doc/#/contacts/delete_lists__ListId_
        """
        self._transport.request("DELETE", f"/lists/{int(list_id)}")

    def get_contacts(self, list_id: int, limit: int | None = None, offset: int | None = None) -> ContactPage:
        """Gets the contacts of a list, all of them or one page.

        :param limit: maximum number of contacts (``None``: all of them).
        :param offset: number of contacts to skip (0-based).
        :return: the contacts and the pagination counters (total number of contacts...).
        :raises OxiMailingError: 404 when there is no list with this ID.
        See https://api.oximailing.com/doc/#/contacts/get_lists__ListId__contacts
        """
        response = self._transport.request(
            "GET", f"/lists/{int(list_id)}/contacts", query={"limit": limit, "offset": offset}
        )
        json = response.json()
        contacts: list[dict[str, Any]] = []
        if isinstance(json, list):
            for contact in json:
                if isinstance(contact, dict):
                    contacts.append({str(k): v for k, v in contact.items()})
        return ContactPage(
            contacts=tuple(contacts),
            from_index=to_int(response.header("x-contacts-from")),
            to_index=to_int(response.header("x-contacts-to")),
            total=to_int(response.header("x-contacts-nbcontacts")),
        )

    def iterate_contacts(self, list_id: int, page_size: int = 1000) -> Iterator[dict[str, Any]]:
        """Iterates over every contact of a list, page by page.

        :param page_size: contacts per call (default 1000).
        :raises OxiMailingError:
        """
        page_size = max(1, page_size)
        offset = 0
        while True:
            page = self.get_contacts(list_id, page_size, offset)
            yield from page.contacts
            offset += len(page)
            if len(page) < page_size or (page.total is not None and offset >= page.total):
                return

    def add_contacts(self, list_id: int, contacts: Contacts, mode: str = "ignore") -> ContactImportResult:
        """Adds contacts to a list (sent in the body of the request).

        ``contacts`` can be:

        - a list of addresses: ``["jane@example.com", "joe@example.com"]``;
        - addresses with their fields: ``{"jane@example.com": {"CustomerName": "Jane", "CustomerId": 12}}``;
        - a list of rows with an ``"email"`` key: ``[{"email": "jane@example.com", "CustomerName": "Jane"}]``.

        Fields must exist in the list (see :meth:`create_list`).

        :param mode: what to do with contacts already in the list: ``MODE_IGNORE`` (default),
            ``MODE_INSERT`` or ``MODE_UPDATE``.
        :raises OxiMailingError: 404 when there is no list with this ID; ``REASON_INVALID_ARGUMENT`` when a
            row has no ``"email"``.
        See https://api.oximailing.com/doc/#/contacts/post_lists__ListId__contacts
        """
        json = self._transport.request(
            "POST",
            f"/lists/{int(list_id)}/contacts",
            form={"contacts": encode_json(_normalize_contacts(contacts)), "mode": mode},
        ).json()
        return ContactImportResult._from_data(Data.of(json))

    def set_tracking_consent(
        self, list_id: int, consents: Mapping[str, bool], overwrite_recipient_choice: bool = False
    ) -> ContactImportResult:
        """Sets the consent to open tracking (GDPR / French CNIL) of contacts of a list. Their other fields
        are not changed; an address which is not in the list yet is added to it.

        When recipients made a different choice themselves (consent link of your emails, subscription form),
        their choice is kept: see ``ContactImportResult.consent_kept``.

        :param consents: consent by address: ``{"jane@example.com": True, "joe@example.com": False}``.
        :param overwrite_recipient_choice: replace the choice made by the recipients themselves. Only if they
            have since told you of a different choice.
        :raises OxiMailingError: 404 when there is no list with this ID; ``REASON_INVALID_ARGUMENT`` when a
            consent is not a boolean.
        See https://api.oximailing.com/doc/#/contacts/post_lists__ListId__contacts
        """
        contacts: dict[str, dict[str, bool]] = {}
        for email, consent in consents.items():
            if not isinstance(consent, bool):
                raise OxiMailingError.library(
                    OxiMailingError.REASON_INVALID_ARGUMENT, "Each consent must be a boolean, by address."
                )
            contacts[email] = {Recipient.TRACKING_CONSENT_KEY: consent}
        json = self._transport.request(
            "POST",
            f"/lists/{int(list_id)}/contacts",
            form={
                "contacts": encode_json(contacts),
                "mode": self.MODE_UPDATE,
                "overwriteRecipientChoice": "1" if overwrite_recipient_choice else None,
            },
        ).json()
        return ContactImportResult._from_data(Data.of(json))

    def delete_contacts(self, list_id: int, emails: Emails) -> ContactDeleteResult:
        """Deletes contacts from a list, permanently.

        :param emails: addresses (iterable, or string separated by ``;``).
        :raises OxiMailingError: 404 when there is no list with this ID.
        See https://api.oximailing.com/doc/#/contacts/delete_lists__ListId__contacts
        """
        # The API reads this parameter from the query string only for DELETE.
        json = self._transport.request(
            "DELETE", f"/lists/{int(list_id)}/contacts", query={"emails": ";".join(email_list(emails))}
        ).json()
        return ContactDeleteResult._from_data(Data.of(json))


def _normalize_contacts(contacts: Contacts) -> Any:
    if isinstance(contacts, Mapping):
        return {str(email): dict(fields or {}) for email, fields in contacts.items()}
    items = list(contacts)
    if all(isinstance(c, str) for c in items):
        return items
    result: dict[str, dict[str, Any]] = {}
    for contact in items:
        if isinstance(contact, str):
            result[contact] = {}
            continue
        row = dict(contact)
        email: str | None = None
        for key in list(row):
            if str(key).lower() == "email" and isinstance(row[key], str):
                email = row.pop(key)
        if email is None:
            raise OxiMailingError.library(OxiMailingError.REASON_INVALID_ARGUMENT, "Each contact must have an 'email'.")
        result[email] = row
    return result
