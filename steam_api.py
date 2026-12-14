"""Calls to the Steam Store API."""

import json
import urllib.parse
import urllib.request

STORE_API_BASE = "https://store.steampowered.com/api"
REQUEST_TIMEOUT = 10  # seconds
HEADERS = {"User-Agent": "steamerizer/0.1"}


def _open(url: str):
    if urllib.parse.urlparse(url).scheme != "https":
        raise ValueError(f"Refusing non-HTTPS URL: {url}")
    request = urllib.request.Request(url, headers=HEADERS)
    return urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT)


def _get(endpoint: str, **params) -> dict:
    """Send a GET request to a Steam Store API endpoint and return the decoded JSON."""
    url = f"{STORE_API_BASE}/{endpoint}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    with _open(url) as response:
        return json.load(response)


def get_app_details(appid: int, filters: str = "basic") -> dict | None:
    """The Store's details for an app, or None if the Store has no page for it."""
    entry = _get("appdetails", appids=appid, filters=filters).get(str(appid)) or {}
    data = entry.get("data")
    return data if entry.get("success") and isinstance(data, dict) else None


def get_header_image_url(appid: int) -> str | None:
    """URL of the app's horizontal header image (460x215)."""
    details = get_app_details(appid)
    return details.get("header_image") if details else None


def download(url: str) -> bytes:
    with _open(url) as response:
        return response.read()
