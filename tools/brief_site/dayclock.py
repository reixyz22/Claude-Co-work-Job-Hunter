"""
What "today" means for the dashboard (2026-11-20: "day starts at the next brief
not midnight").

A day runs from the morning brief to the next morning brief, not midnight to
midnight. Anything done before `day_starts_at` (default 6, the 6am brief) counts
toward the previous day, so a late-night push lands on the day it belongs to.

Timezone: `timezone` in config.json (e.g. "America/Chicago") when the zone
database is available, otherwise the machine's local time. That matters because
the sweeps run in a UTC sandbox while the dashboard runs on the user's PC.
"""
import json, os
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))


def _cfg():
    for name in ("config.json", "config.example.json"):
        try:
            return json.load(open(os.path.join(HERE, name), encoding="utf-8"))
        except Exception:
            continue
    return {}


def day_starts_at():
    try:
        return int(_cfg().get("day_starts_at", 6))
    except Exception:
        return 6


def _tz():
    name = _cfg().get("timezone")
    if name:
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(name)
        except Exception:
            pass
    return None  # -> machine local time


def _local(dt):
    tz = _tz()
    return dt.astimezone(tz) if tz else dt.astimezone()


def _parse(ts):
    d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def logical_day(ts):
    """UTC timestamp string -> 'YYYY-MM-DD' of the user's working day."""
    try:
        loc = _local(_parse(ts))
    except Exception:
        return str(ts)[:10]
    return (loc - timedelta(hours=day_starts_at())).date().isoformat()


def today():
    return (_local(datetime.now(timezone.utc)) - timedelta(hours=day_starts_at())).date().isoformat()


def win_day(payload_date, ts):
    """A win carries the date the browser stamped. If that is just the calendar
    date it was typed on (the default), apply the day boundary; if the user
    deliberately backdated it ("log yesterday: ..."), keep their date."""
    pd = str(payload_date or "")[:10]
    try:
        cal = _local(_parse(ts)).date().isoformat()
    except Exception:
        return pd or str(ts)[:10]
    if not pd or pd == cal:
        return logical_day(ts)
    return pd
