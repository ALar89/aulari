"""Unit tests for aulari.updates (new version notice) with a fake GitHub answer."""

import json
import unittest

import requests

from aulari import updates
from aulari.updates import Release

PAGE = "https://github.com/ALar89/aulari/releases/tag/v0.9.1"
HTTP_ERROR_STATUS = 400


class FakeResponse:
    """Minimal stand-in for requests.Response."""

    def __init__(self, data: object, status_code: int = 200) -> None:
        """Keep the canned JSON and status."""
        self.data = data
        self.status_code = status_code

    def __enter__(self) -> FakeResponse:
        """Support 'with'."""
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Nothing to close."""

    def raise_for_status(self) -> None:
        """Raise HTTPError for 4xx/5xx, like requests does."""
        if self.status_code >= HTTP_ERROR_STATUS:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self) -> object:
        """Return the canned data (a copy, as a real parse would)."""
        return json.loads(json.dumps(self.data))


class FakeGet:
    """Records the request and returns one canned response."""

    def __init__(self, response: FakeResponse) -> None:
        """Keep the response to return."""
        self.response = response
        self.calls = []

    def __call__(self, url: str, headers: dict, timeout: float) -> FakeResponse:
        """Record the call and return the response."""
        self.calls.append({"url": url, "headers": headers, "timeout": timeout})
        return self.response


class VersionTests(unittest.TestCase):
    """parse_version(), is_newer() and is_due()."""

    def test_parse_and_compare(self) -> None:
        """Tags with or without 'v' compare as numbers, not text."""
        self.assertEqual(updates.parse_version("v0.10.2"), (0, 10, 2))
        self.assertIsNone(updates.parse_version("v1.0"))
        self.assertTrue(updates.is_newer("v0.10.0", "0.9.9"))
        self.assertFalse(updates.is_newer("0.6.0", "0.6.0"))
        self.assertFalse(updates.is_newer("nightly", "0.6.0"))

    def test_once_a_day(self) -> None:
        """A check is due after 24 hours, or if it never happened."""
        day = updates.CHECK_INTERVAL_SECONDS
        self.assertTrue(updates.is_due(0.0, 10.0 * day))
        self.assertFalse(updates.is_due(5.0 * day, 5.5 * day))
        self.assertTrue(updates.is_due(5.0 * day, 6.0 * day))


class FetchTests(unittest.TestCase):
    """fetch_latest_release() and newer_release()."""

    def test_latest_release(self) -> None:
        """Only the public release API is asked, with the honest User-Agent."""
        get = FakeGet(FakeResponse({"tag_name": "v0.9.1", "html_url": PAGE}))
        self.assertEqual(updates.fetch_latest_release(get), Release("0.9.1", PAGE))
        call = get.calls[0]
        self.assertEqual(call["url"], updates.LATEST_RELEASE_API)
        self.assertTrue(call["headers"]["User-Agent"].startswith("Aulari/"))

    def test_bad_answers(self) -> None:
        """No version, or a page outside the project, is refused; HTTP errors pass up."""
        cases = [
            FakeResponse({"tag_name": "latest", "html_url": PAGE}),
            FakeResponse({"tag_name": "v0.9.1", "html_url": "https://evil.test/aulari"}),
        ]
        for response in cases:
            with self.assertRaises(ValueError):
                updates.fetch_latest_release(FakeGet(response))
        with self.assertRaises(requests.HTTPError):
            updates.fetch_latest_release(FakeGet(FakeResponse({}, 403)))

    def test_newer_release(self) -> None:
        """Only a higher version is offered."""
        release = Release("0.9.1", PAGE)
        self.assertEqual(updates.newer_release("0.6.0", lambda: release), release)
        self.assertIsNone(updates.newer_release("0.9.1", lambda: release))


if __name__ == "__main__":
    unittest.main()
