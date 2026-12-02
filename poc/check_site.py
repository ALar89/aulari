"""Caronte research, step 5 (CLAUDE.md section 8): what works on a second site?

Uses the session that Aulari already stored in the keyring (log in with
Aulari first) and the app's own client, so only whitelisted read functions
are called, with the honest User-Agent. It checks:
- which whitelisted functions the site offers to this user (site_info);
- the Moodle release;
- every function Aulari uses, once each, printing only OK or the error code;
- the module types (modname) in the enrolled courses, marking the ones Aulari
  does not download.

Only counts, function names, module types and error codes are printed: never
course names, file names, grades or the token. Full responses are saved with
secrets redacted to %LOCALAPPDATA%\\aulari\\recordings\\<host>\\ (they may
contain personal data such as grades: they stay on this computer).

Usage (PowerShell, venv active, from the project folder):
    python poc\\check_site.py https://caronte.uab.cat
"""

import json
import os
import sys
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import keyring.errors
import requests
from explore_api import sanitize_for_recording

from aulari import auth, calendar_export
from aulari.config import load_settings
from aulari.moodle_client import ALLOWED_FUNCTIONS, MoodleClient, MoodleError, array_param

EXPECTED_ARGS = 2  # script name + site URL
# Module types Aulari downloads (moodle_items: files, folders, pages, links and
# the attachments of assignment statements).
SUPPORTED_MODULES = {"resource", "folder", "page", "url", "assign"}
# Asked through lib/ajax/service-nologin.php, so it never appears in site_info.
NOLOGIN_FUNCTIONS = {"tool_mobile_get_public_config"}


def app_dir() -> Path:
    """Return Aulari's data folder on Windows.

    Raises: KeyError if LOCALAPPDATA is not defined.
    """
    result = Path(os.environ["LOCALAPPDATA"]) / "aulari"
    return result


def find_user_id(site_url: str) -> int:
    """Return the user id Aulari saved for this site, or 0 if it has none.

    Raises: OSError or json.JSONDecodeError if the settings cannot be read.
    """
    settings = load_settings(app_dir())
    sites = [{"site_url": settings.site_url, "user_id": settings.user_id}]
    sites.extend(settings.other_sites)
    result = 0
    index = 0
    while index < len(sites) and result == 0:
        if sites[index]["site_url"].rstrip("/") == site_url:
            result = int(sites[index]["user_id"])
        index = index + 1
    return result


def save(site_url: str, name: str, data: object) -> None:
    """Save one response, with secrets redacted, under recordings\\<host>\\.

    Raises: OSError on write errors.
    """
    folder = app_dir() / "recordings" / (urlparse(site_url).hostname or "site")
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    with (folder / f"{name}_{stamp}.json").open("w", encoding="utf-8") as out_file:
        json.dump(sanitize_for_recording(data), out_file, indent=2, ensure_ascii=False)


def check(label: str, step: Callable[[], str]) -> bool:
    """Run one check, print 'OK: <detail>' or the error, and return success."""
    success = False
    try:
        detail = step()
        print(f"  {label:<42} OK  {detail}")
        success = True
    except MoodleError as error:
        print(f"  {label:<42} ERROR  Moodle {error.errorcode}")
    except requests.RequestException as error:
        print(f"  {label:<42} ERROR  network {type(error).__name__}")
    return success


class SiteChecker:
    """The checks of one site, sharing the client and what earlier checks found."""

    def __init__(self, client: MoodleClient, site_url: str, user_id: int) -> None:
        """Remember the client; nothing is called until run()."""
        self.client = client
        self.site_url = site_url
        self.user_id = user_id
        self.course_ids: list[int] = []
        self.assignment_id = 0
        self.news_forum_id = 0

    def call(self, function: str, params: dict | None = None) -> dict | list:
        """Call a function, save its response and return it.

        Raises: MoodleError, requests.RequestException, ValueError.
        """
        result = self.client.call(function, params)
        save(self.site_url, function, result)
        return result

    def site_info(self) -> str:
        """Print which whitelisted functions the site offers; return the release."""
        data = self.call("core_webservice_get_site_info")
        offered = {function.get("name") for function in data.get("functions", [])}
        for name in sorted(ALLOWED_FUNCTIONS - NOLOGIN_FUNCTIONS):
            state = "offered" if name in offered else "NOT OFFERED"
            print(f"      {name:<42} {state}")
        result = f"release {data.get('release', '?')}"
        return result

    def courses(self) -> str:
        """Remember the enrolled course ids; return how many there are."""
        data = self.call("core_enrol_get_users_courses", {"userid": self.user_id})
        self.course_ids = sorted(int(course["id"]) for course in data)
        result = f"{len(self.course_ids)} courses"
        return result

    def contents(self) -> str:
        """Count module types in every course and print the unsupported ones."""
        modules = Counter()
        for course_id in self.course_ids:
            sections = self.call("core_course_get_contents", {"courseid": course_id})
            for section in sections:
                modules.update(module.get("modname", "?") for module in section.get("modules", []))
        for modname, count in sorted(modules.items()):
            mark = "" if modname in SUPPORTED_MODULES else "   <- not downloaded by Aulari"
            print(f"      {modname:<20} {count:>4}{mark}")
        result = f"{sum(modules.values())} modules"
        return result

    def calendar(self) -> str:
        """Fetch the calendar events as the calendar export does."""
        now = datetime.now(UTC)
        events = calendar_export.fetch_events(self.client, self.course_ids, now)
        result = f"{len(events)} events"
        return result

    def assignments(self) -> str:
        """List assignments and remember one for the submission status check."""
        data = self.call("mod_assign_get_assignments", array_param("courseids", self.course_ids))
        found = []
        for course in data.get("courses", []):
            found.extend(course.get("assignments", []))
        if found:
            self.assignment_id = int(found[0]["id"])
        result = f"{len(found)} assignments"
        return result

    def submission_status(self) -> str:
        """Ask the status of one assignment (RF17)."""
        result = "no assignment to check"
        if self.assignment_id:
            self.call("mod_assign_get_submission_status", {"assignid": self.assignment_id})
            result = "answered"
        return result

    def forums(self) -> str:
        """Find the news forums and remember one (RF16)."""
        data = self.call(
            "mod_forum_get_forums_by_courses", array_param("courseids", self.course_ids)
        )
        news = [forum for forum in data if forum.get("type") == "news"]
        if news:
            self.news_forum_id = int(news[0]["id"])
        result = f"{len(data)} forums, {len(news)} news forums"
        return result

    def discussions(self) -> str:
        """List the announcements of one news forum (RF16)."""
        result = "no news forum to check"
        if self.news_forum_id:
            data = self.call("mod_forum_get_forum_discussions", {"forumid": self.news_forum_id})
            result = f"{len(data.get('discussions', []))} announcements"
        return result

    def grades(self) -> str:
        """Ask the overall grades (RF18)."""
        data = self.call("gradereport_overview_get_course_grades", {"userid": self.user_id})
        result = f"{len(data.get('grades', []))} course grades"
        return result

    def grade_items(self) -> str:
        """Ask the detailed grades of one course (RF18)."""
        result = "no course to check"
        if self.course_ids:
            params = {"courseid": self.course_ids[0], "userid": self.user_id}
            self.call("gradereport_user_get_grade_items", params)
            result = "answered"
        return result

    def run(self) -> int:
        """Run every check in order and return how many failed."""
        steps = [
            ("core_webservice_get_site_info", self.site_info),
            ("core_enrol_get_users_courses", self.courses),
            ("core_course_get_contents (all courses)", self.contents),
            ("core_calendar_get_calendar_events", self.calendar),
            ("mod_assign_get_assignments", self.assignments),
            ("mod_assign_get_submission_status", self.submission_status),
            ("mod_forum_get_forums_by_courses", self.forums),
            ("mod_forum_get_forum_discussions", self.discussions),
            ("gradereport_overview_get_course_grades", self.grades),
            ("gradereport_user_get_grade_items", self.grade_items),
        ]
        failures = 0
        for label, step in steps:
            if not check(label, step):
                failures = failures + 1
        return failures


def main(argv: list[str]) -> int:
    """Read the stored session, run the checks and return the exit code (0 = all OK)."""
    exit_code = 1
    if len(argv) != EXPECTED_ARGS:
        print("Usage: python poc\\check_site.py https://<moodle-site-url>")
    else:
        site_url = argv[1].rstrip("/")
        try:
            user_id = find_user_id(site_url)
            token = auth.load_token(site_url, user_id) if user_id else None
            if token is None:
                print("No session for this site: log in to it with Aulari first.")
            else:
                print(f"Site {site_url}, user id {user_id}, token length {len(token)}")
                with MoodleClient(site_url, token) as client:
                    failures = SiteChecker(client, site_url, user_id).run()
                print(f"\n{failures} check(s) failed. Responses saved under recordings.")
                exit_code = 0 if failures == 0 else 1
        except (OSError, json.JSONDecodeError, keyring.errors.KeyringError) as error:
            print(f"Could not read Aulari's settings or session: {type(error).__name__}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
