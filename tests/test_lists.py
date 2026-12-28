from __future__ import annotations

import json
from typing import Any

import pytest

from conftest import MockApi, form, query, raises_reason, route
from oximailing import ContactField, ListsAPI, OxiMailingClient, OxiMailingError


def contact_list(list_id: int) -> dict[str, Any]:
    return {
        "ListId": list_id,
        "ListName": "Newsletter",
        "NbContacts": 200,
        "ExtraFields": ["CustomerName", "CustomerId"],
        "CreateAt": "2026-01-01T10:00:00+01:00",
        "UpdateAt": None,
    }


def test_get_lists(api: MockApi, client: OxiMailingClient) -> None:
    api.json([contact_list(1)])
    lists = client.lists_api.get_lists()
    assert route(api.last) == ("GET", "/lists")
    assert query(api.last) == {}
    first = lists[0]
    assert first.id == 1
    assert first.name == "Newsletter"
    assert first.nb_contacts == 200
    assert first.extra_fields == ["CustomerName", "CustomerId"]
    assert first.created_at is not None and first.created_at.date().isoformat() == "2026-01-01"
    assert first.updated_at is None

    api.json(
        [
            {
                "ListId": 2,
                "ListName": "Customers",
                "NbContacts": None,
                "ExtraFields": [{"key": "CustomerName", "label": "Customer name", "type": "text"}],
                "BaseFields": [{"key": "trackingConsent", "label": "Consentement au suivi", "type": "boolean"}],
            }
        ]
    )
    lists = client.lists_api.get_lists(True, False)
    assert query(api.last) == {"withTypes": "true", "withCounts": "0"}
    assert lists[0].nb_contacts is None
    assert lists[0].extra_fields == ["CustomerName"]
    assert lists[0].extra_field_definitions == (ContactField(key="CustomerName", label="Customer name", type="text"),)
    assert lists[0].base_fields[0].key == "trackingConsent"

    api.no_content()
    assert client.lists_api.get_lists() == []


def test_get_list(api: MockApi, client: OxiMailingClient) -> None:
    api.json(contact_list(3))
    found = client.lists_api.get_list(3, with_types=True)
    assert found is not None and found.id == 3
    assert route(api.last) == ("GET", "/lists/3")
    assert query(api.last) == {"withTypes": "true"}

    api.json({"Code": 404, "Message": "List not found"}, 404)
    assert client.lists_api.get_list(99) is None

    api.json({"Code": 500, "Message": "Oops"}, 500)
    with pytest.raises(Exception, match="Oops"):
        client.lists_api.get_list(99)


def test_create_rename_delete(api: MockApi, client: OxiMailingClient) -> None:
    api.json(contact_list(4))
    created = client.lists_api.create_list("Newsletter", ["CustomerName", "CustomerId"])
    assert created.id == 4
    assert route(api.last) == ("POST", "/lists")
    assert form(api.last) == {"name": "Newsletter", "structure": "CustomerName;CustomerId"}

    api.json(contact_list(5))
    client.lists_api.create_list("Plain")
    assert form(api.last) == {"name": "Plain"}

    api.json(contact_list(4))
    client.lists_api.rename_list(4, "Renamed")
    assert route(api.last) == ("POST", "/lists/4/rename")
    assert form(api.last) == {"name": "Renamed"}

    api.ok()
    client.lists_api.delete_list(4)
    assert route(api.last) == ("DELETE", "/lists/4")


def test_get_contacts_reads_the_pagination_headers(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        [{"id": 1, "email": "jane@example.com", "CustomerName": "Jane"}],
        200,
        {"X-Contacts-From": "50", "x-contacts-to": "51", "x-contacts-nbcontacts": "120"},
    )
    page = client.lists_api.get_contacts(4, 50, 50)
    assert route(api.last) == ("GET", "/lists/4/contacts")
    assert query(api.last) == {"limit": "50", "offset": "50"}
    assert page.contacts[0]["email"] == "jane@example.com"
    assert page.from_index == 50
    assert page.to_index == 51
    assert page.total == 120
    assert len(page) == 1

    api.json([])
    page = client.lists_api.get_contacts(4)
    assert query(api.last) == {}
    assert page.contacts == ()
    assert page.total is None


def test_iterate_contacts(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        [{"id": 1, "email": "a@example.com"}, {"id": 2, "email": "b@example.com"}], 200, {"x-contacts-nbcontacts": "3"}
    )
    api.json([{"id": 3, "email": "c@example.com"}], 200, {"x-contacts-nbcontacts": "3"})
    emails = [c["email"] for c in client.lists_api.iterate_contacts(4, 2)]
    assert emails == ["a@example.com", "b@example.com", "c@example.com"]
    assert query(api.requests[0]) == {"limit": "2", "offset": "0"}
    assert query(api.requests[1]) == {"limit": "2", "offset": "2"}


def test_add_contacts_in_the_body(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"added": 2, "invalid": 0, "ignored": 1, "updated": 0})
    result = client.lists_api.add_contacts(
        4,
        {"jane@example.com": {"CustomerName": "Jane"}, "joe@example.com": {"CustomerName": "Joe"}},
        ListsAPI.MODE_UPDATE,
    )
    assert route(api.last) == ("POST", "/lists/4/contacts")
    assert api.last.url.query == b"", "Addresses must not be in the URL."
    sent = form(api.last)
    assert sent["mode"] == "update"
    assert json.loads(sent["contacts"]) == {
        "jane@example.com": {"CustomerName": "Jane"},
        "joe@example.com": {"CustomerName": "Joe"},
    }
    assert result.added == 2
    assert result.ignored == 1

    api.json({"added": 2})
    client.lists_api.add_contacts(4, ["jane@example.com", "joe@example.com"])
    assert form(api.last)["contacts"] == '["jane@example.com","joe@example.com"]'
    assert form(api.last)["mode"] == "ignore"

    api.json({"added": 2})
    client.lists_api.add_contacts(4, [{"Email": "jane@example.com", "CustomerName": "Jane"}, "joe@example.com"])
    assert json.loads(form(api.last)["contacts"]) == {
        "jane@example.com": {"CustomerName": "Jane"},
        "joe@example.com": {},
    }

    api.json({"added": 1})
    client.lists_api.add_contacts(4, {"jane@example.com": None})
    assert form(api.last)["contacts"] == '{"jane@example.com":{}}', "An empty field list stays a JSON object."

    with raises_reason(OxiMailingError.REASON_INVALID_ARGUMENT):
        client.lists_api.add_contacts(4, [{"CustomerName": "No address"}])


def test_set_tracking_consent(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"added": 0, "invalid": 0, "ignored": 0, "updated": 2, "consentKept": 1})
    result = client.lists_api.set_tracking_consent(4, {"jane@example.com": True, "joe@example.com": False})
    assert route(api.last) == ("POST", "/lists/4/contacts")
    assert api.last.url.query == b"", "Addresses must not be in the URL."
    assert form(api.last) == {
        "contacts": '{"jane@example.com":{"trackingConsent":true},"joe@example.com":{"trackingConsent":false}}',
        "mode": "update",
    }
    assert result.updated == 2
    assert result.consent_kept == 1

    api.json({"updated": 1})
    result = client.lists_api.set_tracking_consent(4, {"jane@example.com": True}, overwrite_recipient_choice=True)
    assert form(api.last)["overwriteRecipientChoice"] == "1"
    assert result.consent_kept == 0

    with raises_reason(OxiMailingError.REASON_INVALID_ARGUMENT):
        client.lists_api.set_tracking_consent(4, {"jane@example.com": "false"})  # type: ignore[dict-item]


def test_delete_contacts(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"deleted": 1, "not_found": 1})
    result = client.lists_api.delete_contacts(4, ["jane@example.com", "unknown@example.com"])
    assert route(api.last) == ("DELETE", "/lists/4/contacts")
    assert query(api.last) == {"emails": "jane@example.com;unknown@example.com"}
    assert result.deleted == 1
    assert result.not_found == 1
