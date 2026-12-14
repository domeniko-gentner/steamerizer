"""Date formatting that follows the user's own Windows region settings.

Windows' GetDateFormatEx/GetTimeFormatEx are used with the user's default locale, so
custom formats set under Settings > Time & language > Region are respected too.
Elsewhere, or if the call fails, an ISO-like format is used.
"""

import ctypes
import sys
from datetime import datetime

DATE_SHORTDATE = 0x01
TIME_NOSECONDS = 0x02

if sys.platform == "win32":
    from ctypes import wintypes

    class _SYSTEMTIME(ctypes.Structure):
        _fields_ = [(name, wintypes.WORD) for name in (
            "wYear", "wMonth", "wDayOfWeek", "wDay", "wHour", "wMinute", "wSecond", "wMilliseconds")]

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


def _windows_format(dt: datetime) -> str | None:
    st = _SYSTEMTIME(dt.year, dt.month, dt.isoweekday() % 7, dt.day, dt.hour, dt.minute, dt.second, 0)
    buf = ctypes.create_unicode_buffer(128)
    # None as the locale name means LOCALE_NAME_USER_DEFAULT.
    if not _kernel32.GetDateFormatEx(None, DATE_SHORTDATE, ctypes.byref(st), None, buf, len(buf), None):
        return None
    date = buf.value
    if not _kernel32.GetTimeFormatEx(None, TIME_NOSECONDS, ctypes.byref(st), None, buf, len(buf)):
        return None
    return f"{date} {buf.value}"


def local_datetime(value: str | datetime) -> str:
    """Format a local datetime (or its ISO string) as the user's short date and time."""
    dt = datetime.fromisoformat(value) if isinstance(value, str) else value
    if sys.platform == "win32":
        try:
            formatted = _windows_format(dt)
        except (OSError, AttributeError):
            formatted = None
        if formatted:
            return formatted
    return dt.strftime("%Y-%m-%d %H:%M")
