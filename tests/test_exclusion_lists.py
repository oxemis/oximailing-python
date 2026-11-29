from __future__ import annotations

import pytest

from conftest import MockApi, json_body, query, route
from oximailing import BouncedEmail, OxiMailingClient, UnsubscribedEmail
from oximailing._paris import PARIS


def test_blacklisted_emails(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        {
            "query": {"x-oximailing-cs": "7", "x-oximailing-lastid": "12"},
            "data": [{"Id": 12, "Email": "jane@example.com"}, {"Id": 10, "Email": "joe@example.com"}],
        }
    )
    assert client.blacklists_api.get_blacklisted_emails() == {12: "jane@example.com", 10: "joe@example.com"}
    assert route(api.last) == ("GET", "/blacklists")
    assert query(api.last) == {}

    api.json({"query": [], "data": [{"Id": 13, "Email": "new@example.com"}]})
    client.blacklists_api.get_blacklisted_emails(12, "trk2")
    assert query(api.last) == {"lastid": "12", "trackingaccountid": "trk2"}

    api.no_content()
    assert client.blacklists_api.get_blacklisted_emails() == {}


@pytest.mark.parametrize("method", ["POST", "DELETE"])
def test_addresses_are_sent_in_a_json_body(api: MockApi, client: OxiMailingClient, method: str) -> None:
    unsub = client.blacklists_api.add_emails if method == "POST" else client.blacklists_api.remove_emails
    bounce = client.bounces_api.add_emails if method == "POST" else client.bounces_api.remove_emails

    api.ok()
    unsub(["jane@example.com"], "trk2")
    assert route(api.last) == (method, "/blacklists")
    assert json_body(api.last) == {"Emails": ["jane@example.com"]}
    assert query(api.last) == {"trackingaccountid": "trk2"}

    api.ok()
    unsub("a@example.com; b@example.com;")
    assert json_body(api.last) == {"Emails": ["a@example.com", "b@example.com"]}
    assert api.last.url.query == b"", "Addresses must not be in the URL."

    api.ok()
    bounce(("old@example.com",))
    assert route(api.last) == (method, "/bounces")
    assert json_body(api.last) == {"Emails": ["old@example.com"]}
    assert api.last.url.query == b""


def test_unsubscribe_list_page_with_details(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        {
            "query": {"x-oximailing-cs": "7", "x-oximailing-lastid": "99", "x-oximailing-details": "1"},
            "data": [
                {"Id": 1, "Email": "jane@example.com", "DateAdded": "2026-11-01T10:00:00+01:00", "Source": "link"},
                {"Id": 2, "Email": "joe@example.com", "DateAdded": None, "Source": None},
            ],
        }
    )
    page = client.blacklists_api.get_entries(-1, 2, True)
    assert query(api.last) == {"limit": "2", "details": "1"}
    assert page.sync_version == "7"
    assert page.last_id == 99
    assert page.max_id == 2
    assert page.details_complete is True
    assert page.emails == ["jane@example.com", "joe@example.com"]
    assert len(page) == 2
    first = page.entries[0]
    assert isinstance(first, UnsubscribedEmail)
    assert first.source == UnsubscribedEmail.SOURCE_LINK
    assert first.date_added is not None and first.date_added.date().isoformat() == "2026-11-01"
    assert page.entries[1].source is None
    assert page.entries[1].date_added is None


def test_empty_page(api: MockApi, client: OxiMailingClient) -> None:
    api.no_content()
    page = client.blacklists_api.get_entries()
    assert len(page) == 0
    assert page.max_id is None
    assert page.sync_version is None
    assert page.details_complete is None


def test_iterate_entries_follows_the_cursor(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"query": {}, "data": [{"Id": 1, "Email": "a@example.com"}, {"Id": 2, "Email": "b@example.com"}]})
    api.json({"query": {}, "data": [{"Id": 3, "Email": "c@example.com"}]})
    emails = [entry.email for entry in client.blacklists_api.iterate_entries(-1, 2, tracking_account_id="trk2")]
    assert emails == ["a@example.com", "b@example.com", "c@example.com"]
    assert query(api.requests[0]) == {"limit": "2", "trackingaccountid": "trk2"}
    assert query(api.requests[1]) == {"lastid": "2", "limit": "2", "trackingaccountid": "trk2"}


def test_iterate_stops_on_a_full_page_without_progress(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"query": {}, "data": [{"Id": 5, "Email": "a@example.com"}]})
    api.json({"query": {}, "data": [{"Id": 5, "Email": "a@example.com"}]})
    assert len(list(client.bounces_api.iterate_entries(-1, 1))) == 2
    assert len(api.requests) == 2


def test_sync_info(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        {
            "Accounts": [
                {"Id": "trk1", "Caption": "Newsletter", "Cs": "4", "LastId": 120},
                {"Id": "trk2", "Caption": "Old", "Cs": None, "LastId": 0, "Error": "Tracking server unavailable"},
            ]
        }
    )
    infos = client.blacklists_api.get_sync_info(True)
    assert query(api.last) == {"info": "1", "force": "1"}
    assert infos[0].sync_version == "4"
    assert infos[0].last_id == 120
    assert not infos[0].has_error
    assert infos[1].sync_version is None
    assert infos[1].has_error

    api.json({"Accounts": []})
    assert client.blacklists_api.get_sync_info() == []
    assert query(api.last) == {"info": "1"}


def test_bounce_list(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"query": {"x-oximailing-cs": "2"}, "data": [{"Id": 5, "Email": "old@example.com"}]})
    assert client.bounces_api.get_bounced_emails() == {5: "old@example.com"}
    assert route(api.last) == ("GET", "/bounces")

    api.json(
        {
            "query": {"x-oximailing-cs": "2", "x-oximailing-lastid": "5", "x-oximailing-details": "0"},
            "data": [
                {
                    "Id": 5,
                    "Email": "old@example.com",
                    "DateAdded": "2026-10-01 12:00:00",
                    "Type": "hard",
                    "Reason": "user unknown",
                }
            ],
        }
    )
    page = client.bounces_api.get_entries(-1, 100, True, True)
    assert query(api.last) == {"limit": "100", "details": "1", "force": "1"}
    assert page.details_complete is False
    entry = page.entries[0]
    assert isinstance(entry, BouncedEmail)
    assert entry.type == BouncedEmail.TYPE_HARD
    assert entry.reason == "user unknown"
    assert entry.date_added is not None
    assert entry.date_added.tzinfo is PARIS, "A date without offset is Paris time."
    offset = entry.date_added.utcoffset()
    assert offset is not None and offset.total_seconds() == 7200  # summer time

    api.no_content()
    assert client.bounces_api.get_bounced_emails() == {}


def test_complaints_tolerate_null_dates(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        [
            {
                "SendingId": 42,
                "Email": "jane@example.com",
                "FromName": "Example",
                "FromMail": "news@example.com",
                "Subject": "Hello",
                "MessageDate": None,
                "ComplaintDate": "2026-11-02T08:00:00+01:00",
                "ComplaintOperator": "Orange",
            }
        ]
    )
    complaints = client.complaints_api.get_complaints()
    assert route(api.last) == ("GET", "/complaints")
    assert complaints[0].sending_id == 42
    assert complaints[0].message_date is None
    assert complaints[0].complaint_date is not None
    assert complaints[0].complaint_operator == "Orange"

    api.no_content()
    assert client.complaints_api.get_complaints() == []
