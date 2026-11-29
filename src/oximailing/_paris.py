"""Time zone of the API (Europe/Paris).

``zoneinfo`` needs the time zone database of the system, which Windows (and some slim containers)
don't have without the ``tzdata`` package. Rather than adding a dependency, the library falls back
to the rules in force in France since 1996: CET (UTC+1), and CEST (UTC+2) from the last Sunday of
March to the last Sunday of October, changes at 01:00 UTC.
"""

from __future__ import annotations

from datetime import datetime, timedelta, tzinfo

_CET = timedelta(hours=1)
_CEST = timedelta(hours=2)
_ZERO = timedelta(0)


def _last_sunday(year: int, month: int) -> datetime:
    """Last Sunday of the month, at 00:00 (naive)."""
    day = datetime(year, month + 1, 1) - timedelta(days=1)
    return day - timedelta(days=(day.weekday() + 1) % 7)


class _EuropeParis(tzinfo):
    """Europe/Paris with the current EU rules (fallback when the system has no tz database)."""

    def utcoffset(self, dt: datetime | None) -> timedelta:
        if dt is None:
            return _CET
        naive = dt.replace(tzinfo=None)
        # Local wall times: summer time from 02:00 (CET) on the last Sunday of March,
        # back to winter time at 03:00 (CEST) on the last Sunday of October.
        start = _last_sunday(naive.year, 3).replace(hour=2)
        end = _last_sunday(naive.year, 10).replace(hour=3)
        if start <= naive < end - timedelta(hours=1):
            return _CEST
        if end - timedelta(hours=1) <= naive < end:
            # Ambiguous hour: the first occurrence (fold=0) is still summer time.
            return _CET if dt.fold else _CEST
        return _CET

    def dst(self, dt: datetime | None) -> timedelta:
        return self.utcoffset(dt) - _CET if dt is not None else _ZERO

    def tzname(self, dt: datetime | None) -> str:
        return "CEST" if dt is not None and self.utcoffset(dt) == _CEST else "CET"

    def fromutc(self, dt: datetime) -> datetime:
        utc = dt.replace(tzinfo=None)
        start = _last_sunday(utc.year, 3).replace(hour=1)
        end = _last_sunday(utc.year, 10).replace(hour=1)
        if start <= utc < end:
            return (utc + _CEST).replace(tzinfo=self)
        fold = 1 if end <= utc < end + timedelta(hours=1) else 0
        return (utc + _CET).replace(tzinfo=self, fold=fold)

    def __repr__(self) -> str:
        return "Europe/Paris"


def _paris() -> tzinfo:
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo("Europe/Paris")
    except Exception:  # ZoneInfoNotFoundError: no time zone database on this system
        return _EuropeParis()


PARIS: tzinfo = _paris()
"""Time zone used by the API for dates without offset and for calendar days."""
