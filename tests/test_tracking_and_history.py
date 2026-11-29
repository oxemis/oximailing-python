from __future__ import annotations

from datetime import datetime, timedelta, timezone

from conftest import MockApi, query, raises_reason, route
from oximailing import Event, HistoryAPI, HistorySending, OxiMailingClient, OxiMailingError, TrackingAPI

PARIS_WINTER = timezone(timedelta(hours=1))


def test_get_events_with_several_types(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        {
            "query": {"x-startdate": "2026-11-01T00:00:00+01:00", "x-enddate": "2026-11-08T00:00:00+01:00"},
            "data": [
                {
                    "SendingId": "42",
                    "EventDate": "2026-11-02 10:00:00",
                    "EventEmail": "jane@example.com",
                    "EventType": "click",
                    "EventInfos": {"URL": "https://www.example.com", "EmailingName": "Welcome"},
                },
                {"SendingId": 42, "EventType": "open", "EventInfos": '{"EmailingName": "Welcome"}'},
            ],
        }
    )
    events = client.tracking_api.get_events(
        [Event.EVENT_TYPE_OPEN, Event.EVENT_TYPE_CLICK],
        "jane@example.com",
        datetime(2026, 11, 1, tzinfo=PARIS_WINTER),
        datetime(2026, 11, 8, tzinfo=PARIS_WINTER),
        42,
        "trk2",
    )
    assert route(api.last) == ("GET", "/events")
    assert query(api.last) == {
        "type": "open,click",
        "email": "jane@example.com",
        "start": "2026-11-01T00:00:00+01:00",
        "end": "2026-11-08T00:00:00+01:00",
        "sendingid": "42",
        "trackingaccountid": "trk2",
    }
    assert events[0].sending_id == 42
    assert events[0].event_info["URL"] == "https://www.example.com"
    assert events[0].event_date == datetime(2026, 11, 2, 10, 0, tzinfo=PARIS_WINTER)
    assert events[1].event_info == {"EmailingName": "Welcome"}, "EventInfos sent as a JSON string is decoded."

    api.no_content()
    assert client.tracking_api.get_events(TrackingAPI.EVENT_TYPE_ALL) == []
    assert query(api.last) == {"type": "all"}

    api.json({"data": []})
    client.tracking_api.get_events("open,click", email="")
    assert query(api.last) == {"type": "open,click"}


def test_reports(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        [
            {"SendingId": "1,2", "ReportUrl": "https://report.example.com/?1"},
            {"SendingId": "3", "ReportUrl": "https://report.example.com/?3"},
        ]
    )
    reports = client.tracking_api.get_reports([1, 2, 3], "fr")
    assert route(api.last) == ("GET", "/report")
    assert query(api.last) == {"sendingid": "1,2,3", "lng": "fr"}
    assert reports[0].sending_ids == (1, 2)
    assert reports[1].url == "https://report.example.com/?3"

    api.json([{"SendingId": 1, "ReportUrl": "https://report.example.com/?1"}])
    assert client.tracking_api.get_report_url(1) == "https://report.example.com/?1"
    assert query(api.last) == {"sendingid": "1", "lng": "en"}

    api.json([])
    assert client.tracking_api.get_report_url(1) == ""


def test_statistics(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"NbSent": 100, "NbOpeners": 40, "NbClicks": 12, "SendingIds": "1,2", "SendingIdsNotFound": "3"})
    stats = client.tracking_api.get_statistics([1, 2, 3])
    assert route(api.last) == ("GET", "/statistics")
    assert query(api.last) == {"sendingid": "1,2,3"}
    assert stats is not None
    assert stats.nb_sent == 100
    assert stats.nb_openers == 40
    assert stats.nb_clicks == 12
    assert stats.sending_ids == (1, 2)
    assert stats.sending_ids_not_found == (3,)

    api.json({"NbSent": 5, "x-startdate": "2026-11-01T00:00:00+01:00", "x-enddate": "2026-11-30T00:00:00+01:00"})
    stats = client.tracking_api.get_statistics(None, datetime(2026, 11, 1, tzinfo=PARIS_WINTER))
    assert query(api.last) == {"start": "2026-11-01T00:00:00+01:00"}
    assert stats is not None and stats.end_date is not None
    assert stats.end_date.date().isoformat() == "2026-11-30"

    api.no_content()
    assert client.tracking_api.get_statistics(1) is None
    api.json([])
    assert client.tracking_api.get_statistics("1, 2") is None
    assert query(api.last) == {"sendingid": "1,2"}


def test_statistics_by_sending(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        {
            "query": {},
            "data": [
                {
                    "SendingId": 1,
                    "CampaignId": "c1",
                    "CampaignName": "Welcome",
                    "NbSent": 10,
                    "NbOpeners": 4,
                    "NbRecipients": 10,
                    "NbConsenting": None,
                }
            ],
            "SendingIdsNotFound": "",
        }
    )
    result = client.tracking_api.get_statistics_by_sending("1")
    assert query(api.last) == {"sendingid": "1", "bysending": "1"}
    assert result is not None
    sending = result.sendings[0]
    assert sending.sending_id == 1
    assert sending.campaign_name == "Welcome"
    assert sending.nb_openers == 4, "Counters of Statistics are inherited."
    assert sending.nb_recipients == 10
    assert sending.nb_consenting is None
    assert result.sending_ids_not_found == ()
    assert result.start_date is None

    api.json({"query": {"x-startdate": "2026-11-01T00:00:00+01:00"}, "data": []})
    result = client.tracking_api.get_statistics_by_sending(end=datetime(2026, 11, 30, tzinfo=PARIS_WINTER))
    assert query(api.last) == {"end": "2026-11-30T00:00:00+01:00", "bysending": "1"}
    assert result is not None and result.start_date is not None

    api.no_content()
    assert client.tracking_api.get_statistics_by_sending(1) is None


def test_statistics_need_ids_or_dates(client: OxiMailingClient) -> None:
    with raises_reason(OxiMailingError.REASON_INVALID_ARGUMENT):
        client.tracking_api.get_statistics([1], datetime.now(timezone.utc))
    with raises_reason(OxiMailingError.REASON_INVALID_ARGUMENT):
        client.tracking_api.get_statistics()
    with raises_reason(OxiMailingError.REASON_INVALID_ARGUMENT):
        client.tracking_api.get_statistics_by_sending([])


def test_history(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        {
            "query": {"x-startdate": "2026-11-01T00:00:00+01:00", "x-enddate": "2026-11-08T00:00:00+01:00"},
            "data": [
                {
                    "SendingId": "10",
                    "StartDate": "2026-11-02 10:00:00",
                    "EndDate": "2026-11-02 10:05:00",
                    "TotalEmails": "100",
                    "Server": "srv1",
                    "SendingInfos": {
                        "type": "API",
                        "subject": "Hello",
                        "sender": "news@example.com",
                        "campaign": "Welcome",
                        "source": "API",
                    },
                },
                {
                    "SendingId": "11",
                    "StartDate": "2026-11-02 11:00:00",
                    "EndDate": None,
                    "TotalEmails": "3",
                    "Server": "srv2",
                    "SendingInfos": '{"type": "SMTP"}',
                },
            ],
        }
    )
    sendings = client.history_api.get_sendings(
        HistoryAPI.TYPE_ALL, datetime(2026, 11, 1, tzinfo=PARIS_WINTER), None, None, HistoryAPI.SOURCE_API
    )
    assert route(api.last) == ("GET", "/history")
    assert query(api.last) == {"type": "all", "start": "2026-11-01T00:00:00+01:00", "source": "api"}
    assert sendings[0].sending_id == 10
    assert sendings[0].type == HistorySending.TYPE_API
    assert sendings[0].source == HistorySending.SOURCE_API
    assert sendings[0].campaign == "Welcome"
    assert sendings[0].total_emails == 100
    assert sendings[0].start_date == datetime(2026, 11, 2, 10, 0, tzinfo=PARIS_WINTER)
    assert sendings[1].type == HistorySending.TYPE_SMTP
    assert sendings[1].subject is None
    assert sendings[1].end_date is None

    api.json({"data": []})
    client.history_api.get_sendings(HistoryAPI.TYPE_SMTP, sending_id=10)
    assert query(api.last) == {"type": "smtp", "sendingid": "10"}

    api.no_content()
    assert client.history_api.get_sendings() == []


def test_logs(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        [
            {
                "SendingId": 10,
                "Email": "jane@example.com",
                "Date": "2026-11-02 10:00:01",
                "Log": "to=<jane@example.com>, status=sent",
            }
        ]
    )
    logs = client.history_api.get_logs("jane@example.com")
    assert route(api.last) == ("GET", "/history/logs")
    assert query(api.last) == {"email": "jane@example.com"}
    assert logs[0].sending_id == 10
    assert logs[0].log == "to=<jane@example.com>, status=sent"
    assert logs[0].date is not None

    api.json([{"Email": "jane@example.com"}])
    start = datetime(2026, 11, 1, tzinfo=PARIS_WINTER)
    logs = client.history_api.get_logs("jane@example.com", start, start + timedelta(days=7))
    assert query(api.last) == {
        "email": "jane@example.com",
        "start": "2026-11-01T00:00:00+01:00",
        "end": "2026-11-08T00:00:00+01:00",
    }
    assert logs[0].sending_id is None
