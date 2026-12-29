"""Date formatting that follows the user's own region settings (LC_TIME)."""

import locale
from datetime import datetime


def _locale_format(dt: datetime) -> str | None:
    try:
        locale.setlocale(locale.LC_TIME, "")  # Python starts with the C locale's formats
    except locale.Error:
        return None  # the configured locale isn't installed
    if locale.setlocale(locale.LC_TIME) in ("C", "POSIX", "C.UTF-8"):
        return None  # no region set: ISO is clearer than C's month/day/two-digit year
    time_format = locale.nl_langinfo(locale.T_FMT)
    twelve_hour = any(code in time_format for code in ("%r", "%I", "%l", "%p"))
    return dt.strftime("%x %I:%M %p" if twelve_hour else "%x %H:%M")


def local_datetime(value: str | datetime) -> str:
    """Format a local datetime (or its ISO string) as the user's short date and time.

    Without a usable locale, an ISO-like format is used.
    """
    dt = datetime.fromisoformat(value) if isinstance(value, str) else value
    return _locale_format(dt) or dt.strftime("%Y-%m-%d %H:%M")
