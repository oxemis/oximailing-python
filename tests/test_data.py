"""Reading of the API data: case, types, dates, time zone."""

from __future__ import annotations

import dataclasses
from datetime import date, datetime, timedelta, timezone

import pytest

from oximailing import CapacityCheckDetail, Sending, User
from oximailing._data import Data, format_instant, parse_day, parse_instant
from oximailing._paris import _EuropeParis


def test_keys_without_case_and_tolerant_types() -> None:
    d = Data({"Credits": "12", "ratio": "1.5", "Active": "yes", "Off": 0, "Name": 12.0, "List": "3, 4,x"})
    assert d.integer("credits") == 12
    assert d.decimal("RATIO") == 1.5
    assert d.boolean("active") is True
    assert d.boolean("off") is False
    assert d.string("name") == "12"
    assert d.int_list("list") == [3, 4]
    assert d.integer("missing", -1) == -1
    assert d.nullable_bool("name") is True, "A non-zero number is true, as in PHP."
    assert d.nullable_bool("list") is None
    assert Data.of("not an object").to_dict() == {}
    assert Data.list_of({"not": "a list"}) == []


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-11-02T10:00:00+01:00", datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)),
        ("2026-11-02T09:00:00Z", datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)),
        ("2026-11-02T10:00:00+0100", datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)),
        ("2026-11-02 10:00:00", datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)),
        ("2026-07-02 10:00:00", datetime(2026, 7, 2, 8, 0, tzinfo=timezone.utc)),
        ("2026-11-02T10:00:00.5+01:00", datetime(2026, 11, 2, 9, 0, 0, 500000, tzinfo=timezone.utc)),
    ],
)
def test_instants(value: str, expected: datetime) -> None:
    parsed = parse_instant(value)
    assert parsed is not None and parsed.tzinfo is not None
    assert parsed == expected


@pytest.mark.parametrize("value", [None, "", "  ", "0000-00-00 00:00:00", "not a date"])
def test_unreadable_instants(value: str | None) -> None:
    assert parse_instant(value) is None


def test_days() -> None:
    assert parse_day("2026-12-31") == date(2026, 12, 31)
    assert parse_day("2026-12-31 23:59:59") == date(2026, 12, 31)
    assert parse_day("0000-00-00") is None
    assert parse_day("2026-02-30") is None
    assert parse_day(None) is None


def test_format_instant() -> None:
    assert format_instant(None) is None
    assert format_instant(datetime(2026, 12, 1, 10, 0, 0, 999, tzinfo=timezone.utc)) == "2026-12-01T10:00:00+00:00"


def test_fallback_time_zone_matches_the_rules_of_paris() -> None:
    paris = _EuropeParis()
    winter = datetime(2026, 1, 15, 12, 0, tzinfo=paris)
    summer = datetime(2026, 7, 15, 12, 0, tzinfo=paris)
    assert winter.utcoffset() == timedelta(hours=1)
    assert summer.utcoffset() == timedelta(hours=2)
    assert summer.dst() == timedelta(hours=1)
    assert summer.tzname() == "CEST" and winter.tzname() == "CET"
    # Changes on the last Sunday of March (2026-03-29) and of October (2026-10-25) at 01:00 UTC
    assert datetime(2026, 3, 29, 0, 59, tzinfo=timezone.utc).astimezone(paris).hour == 1
    assert datetime(2026, 3, 29, 1, 0, tzinfo=timezone.utc).astimezone(paris).hour == 3
    first = datetime(2026, 10, 25, 0, 30, tzinfo=timezone.utc).astimezone(paris)
    second = datetime(2026, 10, 25, 1, 30, tzinfo=timezone.utc).astimezone(paris)
    assert (first.hour, first.fold, second.hour, second.fold) == (2, 0, 2, 1)
    assert first.utcoffset() == timedelta(hours=2) and second.utcoffset() == timedelta(hours=1)


def test_objects_are_immutable_and_serializable() -> None:
    user = User.from_dict({"CompanyName": "Example", "TrackingAccounts": [{"ID": "trk1"}]})
    with pytest.raises(dataclasses.FrozenInstanceError):
        user.company_name = "Other"  # type: ignore[misc]
    as_dict = dataclasses.asdict(user)
    assert as_dict["company_name"] == "Example"
    assert as_dict["tracking_accounts"][0]["id"] == "trk1"
    assert "raw_data" not in repr(user)


def test_unknown_or_wrong_typed_fields_keep_defaults() -> None:
    detail = CapacityCheckDetail.from_dict({"MaxPerSending": None, "DailyLimit": "n/a", "Unknown": 1})
    assert detail.max_per_sending == -1
    assert detail.daily_limit == -1
    sending = Sending.from_dict({"SendingId": None, "OK": "not a list", "Blocked": None})
    assert sending.sending_id == 0 and sending.ok == () and sending.filtered == ()
