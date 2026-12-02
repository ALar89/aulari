"""Tell the user when a newer Aulari is published (decided on 2026-12-02).

When the window opens, at most once a day, Aulari asks GitHub for the latest
release and, if it is newer, the interface offers to open its page. Nothing
is downloaded or run by the app (CLAUDE.md section 4): the user downloads
the installer (Windows) or the disk image (macOS) from that page.

The request goes to api.github.com with the honest User-Agent and no data of
the user, the campus or the token; it can be turned off in the window. This
is the only connection that does not go to the user's Moodle site.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

import requests

from aulari import PROJECT_URL, __version__

LATEST_RELEASE_API = "https://api.github.com/repos/ALar89/aulari/releases/latest"
RELEASES_PAGE_PREFIX = PROJECT_URL + "/releases/"
CHECK_INTERVAL_SECONDS = 24 * 60 * 60
TIMEOUT_SECONDS = 10
USER_AGENT = f"Aulari/{__version__} (+{PROJECT_URL})"
_VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")


@dataclass(frozen=True)
class Release:
    """A published version and the page where it can be downloaded."""

    version: str  # '0.7.0', without the leading 'v'
    page_url: str


def parse_version(text: str) -> tuple[int, int, int] | None:
    """Return (major, minor, patch) from 'v0.7.0' or '0.7.0', or None if it is not one."""
    result = None
    match = _VERSION.fullmatch(text.strip())
    if match is not None:
        result = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    return result


def is_newer(latest: str, current: str) -> bool:
    """Return True if latest is a higher version than current (bad versions: False)."""
    latest_parts = parse_version(latest)
    current_parts = parse_version(current)
    result = latest_parts is not None and current_parts is not None and latest_parts > current_parts
    return result


def is_due(last_check: float, now: float) -> bool:
    """Return True if the last check is a day old or more (or never happened)."""
    result = now - last_check >= CHECK_INTERVAL_SECONDS
    return result


def fetch_latest_release(get: Callable[..., requests.Response] = requests.get) -> Release:
    """Ask GitHub for the latest published release.

    Raises: requests.RequestException on network/HTTP errors or invalid JSON;
    ValueError if the answer has no valid version or an unexpected page URL.
    """
    headers = {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
    with get(LATEST_RELEASE_API, headers=headers, timeout=TIMEOUT_SECONDS) as response:
        response.raise_for_status()
        data = response.json()
    tag = str(data.get("tag_name", "")) if isinstance(data, dict) else ""
    page_url = str(data.get("html_url", "")) if isinstance(data, dict) else ""
    parts = parse_version(tag)
    if parts is None:
        raise ValueError("The latest release has no valid version")
    if not page_url.startswith(RELEASES_PAGE_PREFIX):
        raise ValueError("The latest release points to an unexpected page")
    result = Release(".".join(str(part) for part in parts), page_url)
    return result


def newer_release(
    current: str = __version__, fetch: Callable[[], Release] = fetch_latest_release
) -> Release | None:
    """Return the latest release if it is newer than current, otherwise None.

    Raises: requests.RequestException or ValueError from fetch.
    """
    latest = fetch()
    result = latest if is_newer(latest.version, current) else None
    return result
