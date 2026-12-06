"""Application layer: the actions the interface offers, without any tkinter.

The interface (phase 4b-4d) only calls CampusApp methods and shows texts;
everything here can be tested without a window. Methods that use the
network are meant to run in a worker thread (CLAUDE.md section 3).
"""

import dataclasses
import functools
import logging
import sqlite3
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath

import keyring.errors
import requests

from aulari import auth, calendar_export, extras, news, organizer, scheduler, updates
from aulari.calendar_export import CalendarRequest, export_calendar
from aulari.config import THEMES, Settings, load_settings, save_settings
from aulari.moodle_client import MoodleClient, MoodleError
from aulari.organizer import LOCAL_TIMEZONE
from aulari.registry import Registry, RegistryError
from aulari.sync import (
    Course,
    NotOwnerError,
    Progress,
    Syncer,
    SyncLock,
    SyncLockedError,
    SyncSummary,
    SyncTarget,
    course_folder_path,
    course_root,
    load_machine_id,
    take_over_ownership,
)

REGISTRY_NAME = "registry.sqlite3"
DEADLINE_DAYS = 60
MAX_DEADLINES = 8
NEWS_DAYS = 30  # the News page shows what was downloaded in these last days
MAX_NEWS_ITEMS = 500

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Deadline:
    """An upcoming calendar event of a selected course (RF15)."""

    timestart: int
    course_alias: str
    name: str


@dataclass(frozen=True)
class NewsItem:
    """A file downloaded recently, for the News page (design.md section 15.5)."""

    course_alias: str
    section: str  # first folder inside the course, '' for files at its top
    name: str  # rest of the path inside the section
    is_new_version: bool
    downloaded_at: datetime  # local time
    folder: Path | None  # folder on disk that holds the file, if it exists
    seen: bool  # downloaded before 'Mark all as seen', or marked as seen by hand
    file_id: int = 0  # registry ids of the version, to mark it on its own
    version: int = 0


@dataclass(frozen=True)
class CalendarEntry:
    """An event of the selected courses, for the Calendar page."""

    timestart: int
    course_alias: str
    name: str
    kind: str  # calendar_export.KIND_SUBMISSION, KIND_QUIZ or KIND_OTHER
    url: str = ""  # the activity on the campus, '' if the event has none
    site_url: str = ""  # the campus of the event
    state: str = ""  # STATE_DONE or STATE_LATE for submissions and quizzes, else ''


@dataclass
class CalendarData:
    """Events of the active site and of the other sites shown with it."""

    entries: list[CalendarEntry] = field(default_factory=list)
    failed_sites: list[str] = field(default_factory=list)  # skipped: no session or an error


@dataclass(frozen=True)
class SiteSyncResult:
    """Outcome of one academic year in 'sync all': result, skip reason or error."""

    site_url: str
    result: SyncResult | None = None
    skipped_key: str = ""  # text key when the site was skipped
    error: Exception | None = None


class AppError(Exception):
    """A problem the user can fix; key is a text key of aulari/strings."""

    def __init__(self, key: str) -> None:
        """Keep the text key so the interface can show the translated message."""
        super().__init__(key)
        self.key = key


@dataclass(frozen=True)
class CourseChoice:
    """A course as shown in the selection list (RF3)."""

    course_id: int
    fullname: str
    is_new: bool
    selected: bool
    alias: str = ""  # folder alias once the course has been synced (RF4)
    code: str = ""  # course code from the name ('MO86254'), if it has one
    other_space: bool = False  # not a subject: listed under 'Other spaces' (D13)


@dataclass
class SyncResult:
    """Sync summary plus the calendar export result."""

    summary: SyncSummary
    calendar_path: Path | None = None
    calendar_events: int = 0
    calendar_error: str = ""
    news_path: Path | None = None  # Novedades.txt, if this sync changed anything (RF14)
    announcements: list[extras.Announcement] = field(default_factory=list)  # RF16
    announcements_error: str = ""


# Errors that only stop one site in 'sync all'.
SITE_ERRORS = (
    AppError,
    MoodleError,
    requests.RequestException,
    SyncLockedError,
    NotOwnerError,
    RegistryError,
    keyring.errors.KeyringError,
    OSError,
)


# State of a submission, quiz or VPL activity in the calendar: done (handed
# in on the campus or marked as done in Aulari) or late (its deadline passed
# without that). Quizzes and VPL activities are done only when the user marks them.
STATE_DONE = "done"
STATE_LATE = "late"
ASSIGN_MODULE = "assign"
ASSIGN_DUE = "due"
# (module, event type) of the deadline of each activity that can be late.
DEADLINES = {
    (ASSIGN_MODULE, ASSIGN_DUE),
    (extras.QUIZ_MODULE, extras.QUIZ_CLOSE),
    (extras.VPL_MODULE, extras.VPL_DUE),
}
MARKABLE_MODULES = {ASSIGN_MODULE, extras.QUIZ_MODULE, extras.VPL_MODULE}


def event_state(event: calendar_export.CalendarEvent, done: bool, now: int) -> str:
    """Return the calendar state of an event: STATE_DONE, STATE_LATE or ''.

    Only the deadline of an assignment, quiz or VPL activity (DEADLINES) can
    be late; any event of a done one is done.
    """
    result = ""
    deadline = (event.modulename, event.eventtype) in DEADLINES
    if event.modulename in MARKABLE_MODULES and event.instance:
        if done:
            result = STATE_DONE
        elif deadline and event.timestart < now:
            result = STATE_LATE
    return result


def _with_hand_mark(
    row: extras.SubmissionRow, done_quizzes: set[int], done_vpls: set[int]
) -> extras.SubmissionRow:
    """Return a quiz or VPL row with done set from the marks saved in Aulari."""
    if row.quiz_id:
        done = row.quiz_id in done_quizzes
    else:
        done = row.vpl_id in done_vpls
    result = dataclasses.replace(row, done=done)
    return result


def _event_start(event: calendar_export.CalendarEvent) -> int:
    """Sort key: event start time."""
    result = event.timestart
    return result


def _entry_start(entry: CalendarEntry) -> int:
    """Sort key: calendar entry start time."""
    result = entry.timestart
    return result


@dataclass
class SubfolderPlan:
    """What changes when the campus subfolder changes (RF20)."""

    changes: list[tuple[int, int, str]] = field(default_factory=list)  # site, course, new folder
    moves: list[tuple[str, str]] = field(default_factory=list)  # old, new section folder
    old_folders: list[str] = field(default_factory=list)

    def add(
        self, site_id: int, course_id: int, folders: tuple[str, str], sections: list[str]
    ) -> None:
        """Add one course: its (old, new) folder and the section folders to move."""
        old_folder, new_folder = folders
        self.changes.append((site_id, course_id, new_folder))
        self.old_folders.append(old_folder)
        for section in sections:
            self.moves.append((f"{old_folder}/{section}", f"{new_folder}/{section}"))


@dataclass
class StylePlan:
    """What changes on disk and in the registry when the space style changes (RF21)."""

    moves: list[tuple[int, str, str]] = field(default_factory=list)  # depth, old, new
    sections: list[dict] = field(default_factory=list)
    versions: list[dict] = field(default_factory=list)

    def ordered_moves(self) -> list[tuple[str, str]]:
        """Return the (old, new) moves without repeats, outer folders first."""
        result = [(old, new) for _depth, old, new in sorted(set(self.moves))]
        return result


def plan_section_styles(plan: StylePlan, sections: list[dict], style: str) -> None:
    """Add to plan the section folders whose name changes with style."""
    for section in sections:
        new_name = organizer.apply_space_style(section["plain_name"], style)
        if new_name != section["folder_name"]:
            folder = section["folder"]
            plan.moves.append((1, f"{folder}/{section['folder_name']}", f"{folder}/{new_name}"))
            plan.sections.append({**section, "folder_name": new_name})


def plan_version_styles(plan: StylePlan, versions: list[dict], style: str) -> None:
    """Add to plan the files (and their folders) whose path changes with style.

    Each folder is renamed inside its already renamed parent, so the moves
    of depth k start from the new names of the first k - 1 parts. A path
    that does not follow its original form (it should not happen) is left alone.
    """
    for row in versions:
        folder = row["folder"]
        prefix = folder + "/"
        old_parts = row["relative_path"][len(prefix) :].split("/")
        new_parts = organizer.styled_path(row["plain_path"], style).split("/")
        consistent = row["relative_path"].startswith(prefix) and len(old_parts) == len(new_parts)
        if consistent and old_parts != new_parts:
            for depth in range(1, len(new_parts) + 1):
                if old_parts[depth - 1] != new_parts[depth - 1]:
                    old = "/".join([*new_parts[: depth - 1], old_parts[depth - 1]])
                    new = "/".join(new_parts[:depth])
                    plan.moves.append((depth, f"{prefix}{old}", f"{prefix}{new}"))
            plan.versions.append({**row, "relative_path": prefix + "/".join(new_parts)})


def clean_folder_name(name: str) -> str:
    """Return a sanitized folder name typed by the user, or '' for a blank one.

    Raises: AppError('error_folder_invalid') if it has no usable characters.
    """
    result = ""
    if name.strip():
        try:
            result = organizer.sanitize_filename(name.strip())
        except ValueError as error:
            raise AppError("error_folder_invalid") from error
    return result


def site_year_dir(site: dict) -> str:
    """Return the academic year folder name of a saved site (its host if it has no year)."""
    result = site["year_folder"] or organizer.site_label(site["site_url"])
    return result


def move_and_update(pending: list[tuple[Path, Path]], update: Callable[[], None]) -> None:
    """Rename each (old, new) path, then call update; undo the moves if anything fails.

    An old path that does not exist (yet or any more) is skipped. Nothing is
    ever overwritten: a new path that already exists stops everything.

    Raises: FileExistsError if a new path is taken; OSError; sqlite3.Error; KeyError.
    """
    done = []
    try:
        for old_path, new_path in pending:
            if old_path.exists():
                # A case-only change ('SO' -> 'So') is the same folder on Windows.
                if new_path.exists() and not old_path.samefile(new_path):
                    raise FileExistsError(f"Already exists: {new_path.name}")
                new_path.parent.mkdir(parents=True, exist_ok=True)
                old_path.rename(new_path)
                done.append((old_path, new_path))
        update()
    except OSError, sqlite3.Error, KeyError:
        for old_path, new_path in reversed(done):
            new_path.rename(old_path)
        raise


class CampusApp:
    """Settings + login + course list + sync + calendar, for one user and site."""

    def __init__(
        self, app_dir: Path, client_factory: Callable[[str, str], MoodleClient] = MoodleClient
    ) -> None:
        """Load the settings from app_dir.

        Raises: json.JSONDecodeError if the config file is corrupt; OSError.
        """
        self.app_dir = app_dir
        self.settings: Settings = load_settings(app_dir)
        self._client_factory = client_factory

    # --- settings ------------------------------------------------------

    def save(self) -> None:
        """Save the settings. Raises: OSError."""
        save_settings(self.app_dir, self.settings)

    # --- several academic years (RF19) ---------------------------------

    def _active_site(self) -> dict:
        """Return the active site as a saved-site dict."""
        result = {
            "site_url": self.settings.site_url,
            "user_id": self.settings.user_id,
            "selected_courses": list(self.settings.selected_courses),
            "known_courses": list(self.settings.known_courses),
            "year_folder": self.settings.year_folder,
            "classified_courses": list(self.settings.classified_courses),
            "other_spaces": list(self.settings.other_spaces),
        }
        return result

    def _load_site(self, site: dict) -> None:
        """Make a saved site the active one."""
        self.settings.site_url = site["site_url"]
        self.settings.user_id = site["user_id"]
        self.settings.selected_courses = list(site["selected_courses"])
        self.settings.known_courses = list(site["known_courses"])
        self.settings.year_folder = site["year_folder"]
        self.settings.classified_courses = list(site.get("classified_courses", []))
        self.settings.other_spaces = list(site.get("other_spaces", []))

    def _find_other(self, site_url: str) -> dict | None:
        """Return the saved (inactive) site with that URL, or None."""
        result = None
        index = 0
        while index < len(self.settings.other_sites) and result is None:
            if self.settings.other_sites[index]["site_url"] == site_url:
                result = self.settings.other_sites[index]
            index = index + 1
        return result

    def sites(self) -> list[str]:
        """Return the URLs of every saved site, sorted (newest academic year last)."""
        urls = [site["site_url"] for site in self.settings.other_sites]
        result = sorted([self.settings.site_url, *urls])
        return result

    def previous_site(self) -> str | None:
        """Return the site that was active before the current one, if any."""
        result = None
        if self.settings.other_sites:
            result = self.settings.other_sites[-1]["site_url"]
        return result

    def suggested_site_url(self) -> str:
        """Return the current URL with the previous academic year ('2026-27' -> '2025-26')."""
        result = self.settings.site_url
        year = organizer.academic_year_from_site(result)
        if year is not None:
            first = int(year[:4]) - 1
            result = result.replace(year, f"{first}-{(first + 1) % 100:02d}")
        return result

    def switch_site(self, site_url: str) -> None:
        """Make another saved site active; the current one is kept in the list.

        Raises: AppError('error_site_unknown'); OSError when saving.
        """
        clean = site_url.strip().rstrip("/")
        if clean != self.settings.site_url:
            target = self._find_other(clean)
            if target is None:
                raise AppError("error_site_unknown")
            self.settings.other_sites.remove(target)
            self.settings.other_sites.append(self._active_site())
            self._load_site(target)
            self.save()

    def add_site(self, site_url: str) -> None:
        """Add a new site and make it active (the user then logs in).

        A site may be another academic year of e-aules or another campus
        without a year in its URL, such as caronte.uab.cat (D6).

        Raises: AppError('error_site_exists'); OSError.
        """
        clean = site_url.strip().rstrip("/")
        if clean in self.sites():
            raise AppError("error_site_exists")
        self.settings.other_sites.append(self._active_site())
        self._load_site(
            {
                "site_url": clean,
                "user_id": 0,
                "selected_courses": [],
                "known_courses": [],
                "year_folder": "",
            }
        )
        self.save()

    def remove_site(self, site_url: str) -> None:
        """Forget a site and delete its token; removing the active one activates another.

        The last remaining site is only logged out.

        Raises: AppError('error_site_unknown'); keyring.errors.KeyringError; OSError.
        """
        clean = site_url.strip().rstrip("/")
        if clean == self.settings.site_url:
            self.logout()
            if self.settings.other_sites:
                self._load_site(self.settings.other_sites.pop())
                self.save()
        else:
            target = self._find_other(clean)
            if target is None:
                raise AppError("error_site_unknown")
            if target["user_id"] > 0:
                auth.delete_token(clean, target["user_id"])
            self.settings.other_sites.remove(target)
            self.save()

    def set_site_url(self, site_url: str) -> None:
        """Change the site; the user must log in again for a new site."""
        clean = site_url.strip().rstrip("/")
        if self._find_other(clean) is not None:
            # A saved site: switch to it instead of creating a duplicate (RF19).
            self.switch_site(clean)
        elif clean != self.settings.site_url:
            self.settings.site_url = clean
            self.settings.user_id = 0
            self.settings.selected_courses = []
            self.settings.known_courses = []
            self.settings.year_folder = ""
            self.settings.classified_courses = []
            self.settings.other_spaces = []
        self.save()

    def set_destination(self, destination: Path) -> None:
        """Remember the destination folder."""
        self.settings.destination = str(destination)
        self.save()

    def set_selection(self, course_ids: list[int]) -> None:
        """Remember which courses are selected (RF3)."""
        self.settings.selected_courses = sorted(course_ids)
        self.save()

    def set_auto_sync(self, hours: int, runner: scheduler.Runner = scheduler.run_command) -> None:
        """Turn automatic sync on every 'hours' hours, or off with 0 (D7).

        Raises: ValueError for an unsupported interval; SchedulerError if the
        system scheduler refuses; OSError when saving the settings (or if
        systemctl is missing on Linux).
        """
        if hours == 0:
            scheduler.disable(runner)
        else:
            scheduler.enable(hours, runner)
        self.settings.auto_sync_hours = hours
        self.settings.auto_sync_program = scheduler.background_command()[0] if hours else ""
        self.save()

    def refresh_auto_sync(self, runner: scheduler.Runner = scheduler.run_command) -> bool:
        """Create the automatic sync task again if it is missing or runs another copy.

        Moving from the unzipped folder to the installed program (or the other
        way round) would leave the task running the old copy, and uninstalling
        deletes the task while the setting stays on. Only the packaged app on
        Windows, Linux and macOS does this, so a development run never touches the
        task. Returns True if the task was created again.

        Raises: SchedulerError if the scheduler refuses; OSError when saving.
        """
        result = False
        program = scheduler.background_command()[0]
        packaged = getattr(sys, "frozen", False) and scheduler.auto_sync_supported()
        hours = self.settings.auto_sync_hours
        if packaged and hours > 0:
            moved = program != self.settings.auto_sync_program
            if moved or not scheduler.is_enabled(runner):
                self.set_auto_sync(hours, runner)
                result = True
        return result

    # --- new versions ----------------------------------------------------

    def update_check_due(self, now: float) -> bool:
        """Return True if the window should ask GitHub for a newer version now."""
        result = self.settings.check_updates and updates.is_due(
            self.settings.last_update_check, now
        )
        return result

    def record_update_check(self, now: float) -> None:
        """Remember when the last check happened (it runs at most once a day).

        Raises: OSError when saving.
        """
        self.settings.last_update_check = now
        self.save()

    def set_check_updates(self, enabled: bool) -> None:
        """Turn the daily check for new versions on or off. Raises: OSError."""
        self.settings.check_updates = enabled
        self.save()

    def set_language_preference(self, language: str) -> None:
        """Remember the interface language ('' = follow the system)."""
        self.settings.language = language
        self.save()

    def set_theme(self, theme: str) -> None:
        """Remember the window theme: '' (follow the system), 'light' or 'dark'.

        Raises: ValueError for any other value; OSError when saving.
        """
        if theme not in THEMES:
            raise ValueError(f"Unknown theme: {theme!r}")
        self.settings.theme = theme
        self.save()

    def accept_first_run_notice(self) -> None:
        """Remember that the personal-use notice was shown (RF12)."""
        self.settings.first_run_notice_seen = True
        self.save()

    # --- login ---------------------------------------------------------

    def is_logged_in(self) -> bool:
        """Return True if there is a stored token for the current site and user.

        Raises: keyring.errors.KeyringError.
        """
        result = (
            self.settings.user_id > 0
            and auth.load_token(self.settings.site_url, self.settings.user_id) is not None
        )
        return result

    def site_has_session(self, site_url: str) -> bool:
        """Return True if a saved site (active or not) has a stored token.

        Raises: keyring.errors.KeyringError.
        """
        result = False
        if site_url == self.settings.site_url:
            result = self.is_logged_in()
        else:
            other = self._find_other(site_url)
            if other is not None and other["user_id"] > 0:
                result = auth.load_token(site_url, other["user_id"]) is not None
        return result

    def start_login(self) -> tuple[str, str]:
        """Return (launch.php URL to open in the browser, passport to keep)."""
        passport = auth.new_passport()
        result = (auth.build_launch_url(self.settings.site_url, passport), passport)
        return result

    def finish_login(self, pasted_url: str, passport: str) -> int:
        """Check the pasted redirect, store the token and return the user id.

        Raises: ValueError for a wrong redirect; InvalidTokenError, MoodleError,
        requests.RequestException; keyring.errors.KeyringError.
        """
        result = auth.login(self.settings.site_url, pasted_url, passport, self._client_factory)
        self._set_user(result)
        return result

    def needs_password_login(self) -> bool:
        """Return True if the site only allows username and password (typeoflogin 1, D9).

        Raises: MoodleError or requests.RequestException if the public config
        cannot be read (the interface then tries the browser, as before).
        """
        with self._client_factory(self.settings.site_url, "") as client:
            config = client.public_config()
        result = config.get("typeoflogin") == auth.LOGIN_VIA_APP
        return result

    def finish_password_login(self, username: str, password: str) -> int:
        """Log in with username and password, store the token and return the user id (D9).

        Raises: ValueError; MoodleError ('invalidlogin' for a wrong username or
        password); requests.RequestException; keyring.errors.KeyringError.
        """
        result = auth.password_login(
            self.settings.site_url, username, password, self._client_factory
        )
        self._set_user(result)
        return result

    def _set_user(self, user_id: int) -> None:
        """Remember the logged-in user; another user starts with an empty selection."""
        if user_id != self.settings.user_id:
            self.settings.selected_courses = []
            self.settings.known_courses = []
        self.settings.user_id = user_id
        self.save()

    def logout(self) -> None:
        """Delete the token from this computer (RF2).

        Raises: keyring.errors.KeyringError.
        """
        if self.settings.user_id > 0:
            auth.delete_token(self.settings.site_url, self.settings.user_id)
        self.settings.user_id = 0
        self.save()

    def _token(self) -> str:
        """Return the stored token.

        Raises: AppError('error_invalid_token') if there is none.
        """
        result = auth.load_token(self.settings.site_url, self.settings.user_id)
        if result is None:
            raise AppError("error_invalid_token")
        return result

    # --- courses -------------------------------------------------------

    def _fetch_courses(self) -> list[dict]:
        """Return the enrolled courses of the user.

        Raises: AppError, MoodleError, requests.RequestException.
        """
        with self._client_factory(self.settings.site_url, self._token()) as client:
            result = client.call("core_enrol_get_users_courses", {"userid": self.settings.user_id})
        return result

    def list_courses(self) -> list[CourseChoice]:
        """Return the courses for the selection list and remember them (RF3).

        First time: nothing is selected, the user chooses (on e-aules the
        'in progress' classification also includes spaces that are not
        subjects, design.md section 10). Later: the saved selection is kept,
        and courses never seen before are marked new and left unselected.

        Raises: AppError, MoodleError, requests.RequestException, OSError.
        """
        result = self._course_choices(remember=True)
        return result

    def _course_choices(self, remember: bool) -> list[CourseChoice]:
        """Build the course list; remember=False leaves 'known courses' untouched.

        Syncing every year in the background must not mark new courses as seen:
        the user still has to see them tagged as new.

        Raises: AppError, MoodleError, requests.RequestException, OSError.
        """
        enrolled = self._fetch_courses()
        aliases = self.course_aliases()
        first_time = not self.settings.known_courses
        known = set(self.settings.known_courses)
        selected = set(self.settings.selected_courses)
        result = []
        for course in enrolled:
            course_id = int(course["id"])
            fullname = str(course.get("fullname", ""))
            is_new = not first_time and course_id not in known
            result.append(
                CourseChoice(
                    course_id,
                    fullname,
                    is_new,
                    course_id in selected,
                    aliases.get(course_id, ""),
                    organizer.course_code(fullname),
                    self._is_other_space(course_id, fullname),
                )
            )
        if remember:
            self.settings.known_courses = sorted(int(course["id"]) for course in enrolled)
            self.save()
        return result

    # --- folders and news ----------------------------------------------

    # --- subjects and other spaces (D13) ------------------------------

    def _is_other_space(self, course_id: int, fullname: str) -> bool:
        """Return the user's choice for a course, or the automatic proposal if none."""
        if course_id in self.settings.classified_courses:
            result = course_id in self.settings.other_spaces
        else:
            result = organizer.looks_like_other_space(fullname)
        return result

    def classify_courses(self, other_spaces: list[int], subjects: list[int]) -> None:
        """Remember the user's choice: these courses are other spaces, those are subjects.

        Only the order of the list changes: what is synced is still decided
        by each course's checkbox (D13).

        Raises: OSError.
        """
        classified = set(self.settings.classified_courses) | set(other_spaces) | set(subjects)
        others = (set(self.settings.other_spaces) | set(other_spaces)) - set(subjects)
        self.settings.classified_courses = sorted(classified)
        self.settings.other_spaces = sorted(others)
        self.save()

    def year_folder(self) -> str:
        """Return the folder name of the active academic year ('2026-27' by default, RF20).

        A site without a year in its URL uses its host ('caronte.uab.cat', D6).
        """
        result = self.settings.year_folder or organizer.site_label(self.settings.site_url)
        return result

    def course_folder(self, choice: CourseChoice) -> Path | None:
        """Return the folder of a synced course on disk, or None if it does not exist.

        It is the course folder itself, above the campus subfolder (RF20).
        """
        result = None
        year_dir = self.year_folder()
        if choice.alias and self.settings.destination:
            folder = Path(self.settings.destination) / year_dir / choice.alias
            if folder.is_dir():
                result = folder
        return result

    def news_file(self) -> Path | None:
        """Return Novedades.txt of the current academic year, or None if there is none yet."""
        result = None
        year_dir = self.year_folder()
        if self.settings.destination:
            path = news.news_path(Path(self.settings.destination), year_dir)
            if path.is_file():
                result = path
        return result

    # --- upcoming deadlines (RF15) --------------------------------------

    def upcoming_deadlines(
        self, courses: list[CourseChoice], now: datetime | None = None
    ) -> list[Deadline]:
        """Return the next MAX_DEADLINES events of the selected courses (RF15).

        Only events from now to DEADLINE_DAYS days ahead are kept, sorted by date.

        Raises: AppError, MoodleError, requests.RequestException.
        """
        moment = now if now is not None else datetime.now(UTC)
        selected = [
            choice for choice in courses if choice.course_id in self.settings.selected_courses
        ]
        aliases = {
            choice.course_id: choice.alias or organizer.course_alias(choice.fullname)
            for choice in selected
        }
        result = []
        if aliases:
            with self._client_factory(self.settings.site_url, self._token()) as client:
                events = calendar_export.fetch_events(client, sorted(aliases), moment)
            start = int(moment.timestamp())
            end = int((moment + timedelta(days=DEADLINE_DAYS)).timestamp())
            upcoming = sorted(
                [event for event in events if start <= event.timestart <= end],
                key=_event_start,
            )
            result = [
                Deadline(event.timestart, aliases.get(event.course_id, ""), event.name)
                for event in upcoming[:MAX_DEADLINES]
            ]
        return result

    # --- aliases (RF4) --------------------------------------------------

    def _site_id(self, registry: Registry, year: str) -> int:
        """Return the registry id of the current site."""
        result = registry.get_or_create_site(self.settings.site_url, self.settings.user_id, year)
        return result

    def course_aliases(self) -> dict[int, str]:
        """Return {course id: folder alias} for the courses already synced.

        Raises: OSError, RegistryError.
        """
        result = {}
        if self.settings.user_id > 0:
            label = organizer.site_label(self.settings.site_url)
            with Registry(self.app_dir / REGISTRY_NAME) as registry:
                result = registry.course_aliases(self._site_id(registry, label))
        return result

    def rename_course(self, course_id: int, new_alias: str) -> str:
        """Rename a course alias: move its folder on disk and update the registry (RF4).

        The disk move happens first, under the sync lock; if the registry
        update fails, the folder is moved back. Returns the final alias.

        Raises: AppError('error_alias_invalid', 'error_alias_not_synced',
        'error_alias_taken', 'error_no_destination');
        SyncLockedError; OSError; sqlite3.Error.
        """
        target = self._target()
        try:
            alias = organizer.sanitize_filename(new_alias.strip())
        except ValueError as error:
            raise AppError("error_alias_invalid") from error
        with Registry(self.app_dir / REGISTRY_NAME) as registry:
            site_id = self._site_id(registry, target.academic_year)
            folders = registry.course_folders(site_id)
            if course_id not in folders:
                raise AppError("error_alias_not_synced")
            aliases = registry.course_aliases(site_id)
            others = {name.casefold() for cid, name in aliases.items() if cid != course_id}
            if alias.casefold() in others:
                raise AppError("error_alias_taken")
            # The campus subfolder, if any, moves with the course folder (RF20).
            old_root = course_root(folders[course_id])
            new_root = f"{PurePosixPath(old_root).parent.as_posix()}/{alias}"
            new_folder = new_root + folders[course_id][len(old_root) :]
            if new_root != old_root:
                update = functools.partial(
                    registry.rename_course_folder, site_id, course_id, alias, new_folder
                )
                self._move_folders([(old_root, new_root)], "error_alias_taken", update)
        return alias

    def _move_folders(
        self, moves: list[tuple[str, str]], taken_key: str, update: Callable[[], None]
    ) -> None:
        """Move folders inside the destination, then update the registry (RF4, RF20).

        moves holds (old, new) paths relative to the destination, in order; an
        old path that does not exist when its turn comes is skipped, so a move
        can depend on an earlier one (RF21). Everything runs under the sync
        lock. If a move or the update fails, what was already moved is moved
        back. Without a destination only the registry is updated.

        Raises: AppError(taken_key) if a new path already exists; ValueError
        if a path escapes the destination; SyncLockedError; OSError;
        sqlite3.Error; KeyError.
        """
        if not self.settings.destination:
            update()
        else:
            destination = Path(self.settings.destination)
            pairs = []
            for old, new in moves:
                old_path = destination / old
                new_path = destination / new
                # Check both stay inside, but keep the unresolved paths: resolve()
                # returns the on-disk case and would turn 'So' back into 'SO'.
                organizer.ensure_inside(destination, old_path)
                organizer.ensure_inside(destination, new_path)
                pairs.append((old_path, new_path))
            with SyncLock(destination):
                pending = [
                    (old_path, new_path) for old_path, new_path in pairs if old_path.exists()
                ]
                for old_path, new_path in pending:
                    # A case-only change ('SO' -> 'So') is the same folder on Windows.
                    if new_path.exists() and not old_path.samefile(new_path):
                        raise AppError(taken_key)
                try:
                    move_and_update(pairs, update)
                except FileExistsError as error:
                    raise AppError(taken_key) from error

    # --- academic year folder and campus subfolder (RF20) --------------

    def rename_year_folder(self, new_name: str) -> str:
        """Rename the folder of the active academic year ('2026-27' -> '2n Curs', RF20).

        The folder moves on disk with everything inside (courses, calendar,
        Novedades.txt, the user's own folders) and the registry is updated.
        An empty name goes back to the academic year. Returns the final name.

        Raises: AppError('error_folder_invalid', 'error_folder_taken');
        SyncLockedError; OSError; sqlite3.Error.
        """
        year = organizer.site_label(self.settings.site_url)
        old = self.year_folder()
        name = clean_folder_name(new_name) or year
        others = {site_year_dir(site).casefold() for site in self.settings.other_sites}
        if name.casefold() in others:
            raise AppError("error_folder_taken")
        if name != old:
            with Registry(self.app_dir / REGISTRY_NAME) as registry:
                # Every user of this site, also one whose session was closed.
                changes = []
                for site_id in registry.site_ids(self.settings.site_url):
                    for course_id, folder in registry.course_folders(site_id).items():
                        if folder.startswith(old + "/"):
                            changes.append((site_id, course_id, name + folder[len(old) :]))
                update = functools.partial(registry.move_course_folders, changes)
                self._move_folders([(old, name)], "error_folder_taken", update)
            self.settings.year_folder = "" if name == year else name
            self.save()
        return name

    def set_campus_subfolder(self, new_name: str) -> str:
        """Put the campus material of every course in a subfolder, or take it out (RF20).

        'Campus' turns '2n Curs/BD/01 - Tema 1' into '2n Curs/BD/Campus/01 - Tema 1';
        an empty name takes it out again. Only the section folders that Aulari
        created are moved: anything else in the course folder stays where it is.
        Returns the final name ('' = no subfolder).

        Raises: AppError('error_folder_invalid', 'error_folder_taken');
        SyncLockedError; OSError; sqlite3.Error.
        """
        name = clean_folder_name(new_name)
        if name != self.settings.campus_subfolder:
            with Registry(self.app_dir / REGISTRY_NAME) as registry:
                plan = self._subfolder_plan(registry, name)
                update = functools.partial(registry.move_course_folders, plan.changes)
                self._move_folders(plan.moves, "error_folder_taken", update)
            self.settings.campus_subfolder = name
            self.save()
            self._remove_empty_folders(plan.old_folders)
        return name

    def set_space_style(self, style: str) -> None:
        """Use spaces, '_' or '-' in the names Aulari creates, also the existing ones (RF21).

        Every section folder, subfolder and file Aulari downloaded is renamed
        from its original name, so changing back and forth loses nothing
        ('P1_enunciat.pdf' from Moodle keeps its '_'). Names the user typed
        (academic year folder, aliases, campus subfolder) are not touched.

        Raises: ValueError for an unknown style; AppError('error_names_taken')
        if a new name is already taken (nothing is changed); SyncLockedError;
        OSError; sqlite3.Error.
        """
        if style not in organizer.SPACE_STYLES:
            raise ValueError(f"Unknown space style: {style!r}")
        if style != self.settings.space_style:
            plan = StylePlan()
            with Registry(self.app_dir / REGISTRY_NAME) as registry:
                plan_section_styles(plan, registry.all_sections(), style)
                plan_version_styles(plan, registry.all_versions(), style)
                update = functools.partial(registry.rename_paths, plan.sections, plan.versions)
                self._move_folders(plan.ordered_moves(), "error_names_taken", update)
            self.settings.space_style = style
            self.save()

    def _subfolder_plan(self, registry: Registry, name: str) -> SubfolderPlan:
        """Return what changes when the campus subfolder becomes name.

        Every registered course of every academic year is included, also those
        of a year whose session was closed.

        Raises: AppError('error_folder_taken') if a section folder has that name.
        """
        result = SubfolderPlan()
        for site_id in registry.site_ids():
            for course_id, folder in registry.course_folders(site_id).items():
                sections = registry.section_folders(site_id, course_id)
                if name.casefold() in {section.casefold() for section in sections}:
                    raise AppError("error_folder_taken")
                root = PurePosixPath(course_root(folder))
                new_folder = course_folder_path(root.parent.as_posix(), root.name, name)
                if new_folder != folder:
                    result.add(site_id, course_id, (folder, new_folder), sections)
        return result

    def _remove_empty_folders(self, folders: list[str]) -> None:
        """Delete the old campus subfolders that were left empty (failures are logged)."""
        if self.settings.destination:
            destination = Path(self.settings.destination)
            for folder in folders:
                path = destination / folder
                if folder != course_root(folder) and path.is_dir() and not any(path.iterdir()):
                    try:
                        path.rmdir()
                    except OSError as error:
                        logger.warning("Could not remove an empty folder: %s", error)

    # --- sync ----------------------------------------------------------

    def _target(self) -> SyncTarget:
        """Return the sync target for the current settings.

        Raises: AppError('error_no_destination').
        """
        if not self.settings.destination:
            raise AppError("error_no_destination")
        result = SyncTarget(
            self.settings.site_url,
            self.settings.user_id,
            organizer.site_label(self.settings.site_url),
            Path(self.settings.destination),
            self.settings.year_folder,
            self.settings.campus_subfolder,
            self.settings.space_style,
        )
        return result

    def _selected_aliases(self, registry: Registry, site_id: int) -> dict[int, str]:
        """Return {course id: alias} of the selected courses already synced."""
        aliases = registry.course_aliases(site_id)
        result = {
            course_id: aliases[course_id]
            for course_id in self.settings.selected_courses
            if course_id in aliases
        }
        return result

    def _export_calendar(
        self, client: MoodleClient, registry: Registry, target: SyncTarget, result: SyncResult
    ) -> None:
        """Export the calendar of the selected courses into result (errors are kept)."""
        site_id = registry.get_or_create_site(target.site_url, target.user_id, target.academic_year)
        aliases = self._selected_aliases(registry, site_id)
        request = CalendarRequest(
            site_id,
            target.site_url,
            target.academic_year,
            target.destination,
            aliases,
            target.year_dir(),
        )
        try:
            path, count = export_calendar(client, registry, request, datetime.now(UTC))
            result.calendar_path = path
            result.calendar_events = count
        except (MoodleError, requests.RequestException, OSError) as error:
            result.calendar_error = str(error)

    def run_sync(
        self,
        courses: list[CourseChoice],
        progress: Callable[[Progress], None] | None = None,
        cancel: threading.Event | None = None,
        restore_missing: bool = False,
    ) -> SyncResult:
        """Sync the selected courses, then export the calendar (RF9, RF10).

        restore_missing downloads again the files deleted locally (RF8).

        Raises: AppError; SyncLockedError; NotOwnerError (offer take_over());
        OSError; RegistryError.
        """
        target = self._target()
        chosen = [
            Course(choice.course_id, choice.fullname)
            for choice in courses
            if choice.course_id in self.settings.selected_courses
        ]
        machine_id = load_machine_id(self.app_dir)
        with (
            self._client_factory(target.site_url, self._token()) as client,
            Registry(self.app_dir / REGISTRY_NAME) as registry,
        ):
            syncer = Syncer(client, registry, target, progress, cancel)
            summary = syncer.run(chosen, machine_id, restore_missing)
            result = SyncResult(summary)
            if not summary.invalid_token and not summary.cancelled:
                self._export_calendar(client, registry, target, result)
                self._check_announcements(client, registry, target, result)
        self._write_news(target, result)
        return result

    def run_sync_all(
        self,
        progress: Callable[[Progress], None] | None = None,
        cancel: threading.Event | None = None,
    ) -> list[SiteSyncResult]:
        """Sync every saved academic year, one after another, then return to the active one.

        Sites without a session or without selected courses are skipped; an
        error in one site does not stop the others. Cancelling stops between
        files and between sites.

        Raises: OSError if the settings cannot be saved when switching sites.
        """
        original = self.settings.site_url
        urls = self.sites()
        results = []
        index = 0
        try:
            while index < len(urls) and not (cancel is not None and cancel.is_set()):
                self.switch_site(urls[index])
                results.append(self._sync_active_site(progress, cancel))
                index = index + 1
        finally:
            self.switch_site(original)
        return results

    def _sync_active_site(
        self,
        progress: Callable[[Progress], None] | None,
        cancel: threading.Event | None,
    ) -> SiteSyncResult:
        """Sync the active site for run_sync_all(), turning errors into a result."""
        site_url = self.settings.site_url
        result = SiteSyncResult(site_url)
        try:
            if not self.settings.selected_courses:
                result = SiteSyncResult(site_url, skipped_key="site_skipped_no_courses")
            elif not self.is_logged_in():
                result = SiteSyncResult(site_url, skipped_key="site_skipped_no_session")
            else:
                courses = self._course_choices(remember=False)
                result = SiteSyncResult(site_url, self.run_sync(courses, progress, cancel))
        except SITE_ERRORS as error:
            result = SiteSyncResult(site_url, error=error)
        return result

    def _check_announcements(
        self, client: MoodleClient, registry: Registry, target: SyncTarget, result: SyncResult
    ) -> None:
        """Look for new announcements in the selected courses (errors are kept, RF16)."""
        site_id = registry.get_or_create_site(target.site_url, target.user_id, target.academic_year)
        aliases = self._selected_aliases(registry, site_id)
        try:
            result.announcements = extras.new_announcements(client, registry, site_id, aliases)
        except (MoodleError, requests.RequestException) as error:
            result.announcements_error = str(error)

    # --- submissions and grades (RF17, RF18) ----------------------------

    def _aliases_for(self, courses: list[CourseChoice], selected_only: bool) -> dict[int, str]:
        """Return {course id: alias} (computed alias for courses never synced)."""
        result = {
            choice.course_id: choice.alias or organizer.course_alias(choice.fullname)
            for choice in courses
            if not selected_only or choice.course_id in self.settings.selected_courses
        }
        return result

    def submissions(self, courses: list[CourseChoice]) -> list[extras.SubmissionRow]:
        """Return the assignments, quizzes and VPL activities of the selected courses.

        Sorted by due date. Assignments carry their submission state; quizzes
        and VPL activities come from the calendar events (no function of theirs
        is called) and are done only when the user marks them. Each row says
        whether it was marked as done in Aulari.

        Raises: AppError, MoodleError, requests.RequestException, OSError,
        RegistryError, sqlite3.Error.
        """
        aliases = self._aliases_for(courses, selected_only=True)
        others = []
        with self._client_factory(self.settings.site_url, self._token()) as client:
            rows = extras.submissions(client, aliases)
            if aliases:
                events = calendar_export.fetch_events(client, sorted(aliases), datetime.now(UTC))
                others = extras.calendar_rows(events, aliases, extras.QUIZ_MODULE)
                others.extend(extras.calendar_rows(events, aliases, extras.VPL_MODULE))
        label = organizer.site_label(self.settings.site_url)
        with Registry(self.app_dir / REGISTRY_NAME) as registry:
            site_id = self._site_id(registry, label)
            done = registry.done_assignments(site_id)
            done_quizzes = registry.done_quizzes(site_id)
            done_vpls = registry.done_vpls(site_id)
        result = [dataclasses.replace(row, done=row.assignment_id in done) for row in rows]
        result.extend([_with_hand_mark(row, done_quizzes, done_vpls) for row in others])
        result.sort(key=extras.row_due)
        return result

    def set_submissions_done(
        self,
        assignment_ids: list[int],
        done: bool,
        quiz_ids: list[int] | None = None,
        vpl_ids: list[int] | None = None,
    ) -> None:
        """Mark assignments, quizzes and VPL activities as done in Aulari, or remove the mark.

        Nothing goes to Moodle.

        Raises: OSError, RegistryError, sqlite3.Error.
        """
        label = organizer.site_label(self.settings.site_url)
        with Registry(self.app_dir / REGISTRY_NAME) as registry:
            site_id = self._site_id(registry, label)
            registry.set_assignments_done(site_id, assignment_ids, done)
            registry.set_quizzes_done(site_id, quiz_ids or [], done)
            registry.set_vpls_done(site_id, vpl_ids or [], done)

    def course_grades(self, courses: list[CourseChoice]) -> list[extras.CourseGrade]:
        """Return the overall grade of each course (all enrolled courses, RF18).

        Raises: AppError, MoodleError, requests.RequestException.
        """
        names = {choice.course_id: choice.fullname for choice in courses}
        with self._client_factory(self.settings.site_url, self._token()) as client:
            result = extras.course_grades(client, self.settings.user_id, names)
        return result

    def grade_items(self, course_id: int) -> list[extras.GradeItem]:
        """Return the detailed grade report of one course (RF18).

        Raises: AppError, MoodleError, requests.RequestException.
        """
        with self._client_factory(self.settings.site_url, self._token()) as client:
            result = extras.grade_items(client, course_id, self.settings.user_id)
        return result

    # --- news, announcements and calendar (Phase 6.3b) ------------------

    def _news_item(self, row: dict, seen_at: str, marks: dict[tuple[int, int], bool]) -> NewsItem:
        """Return the NewsItem of a registry row; a mark by hand wins over seen_at."""
        parts = row["plain_path"].split("/")
        section = parts[0] if len(parts) > 1 else ""
        name = "/".join(parts[1:]) if len(parts) > 1 else parts[0]
        folder = None
        if self.settings.destination:
            candidate = (Path(self.settings.destination) / row["relative_path"]).parent
            if candidate.is_dir():
                folder = candidate
        result = NewsItem(
            row["alias"],
            section,
            name,
            row["version"] > 1,
            datetime.fromisoformat(row["downloaded_at"]).astimezone(LOCAL_TIMEZONE),
            folder,
            marks.get((row["file_id"], row["version"]), row["downloaded_at"] <= seen_at),
            row["file_id"],
            row["version"],
        )
        return result

    def recent_news(self) -> list[NewsItem]:
        """Return the files downloaded in the last NEWS_DAYS days, newest first.

        Raises: OSError, RegistryError, sqlite3.Error.
        """
        result = []
        if self.settings.user_id > 0:
            since = (datetime.now(UTC) - timedelta(days=NEWS_DAYS)).isoformat(timespec="seconds")
            label = organizer.site_label(self.settings.site_url)
            with Registry(self.app_dir / REGISTRY_NAME) as registry:
                site_id = self._site_id(registry, label)
                rows = registry.recent_versions(site_id, since, MAX_NEWS_ITEMS)
                seen_at = registry.news_seen_at(site_id)
                marks = registry.news_marks(site_id)
            result = [self._news_item(row, seen_at, marks) for row in rows]
        return result

    def set_news_seen(self, items: list[NewsItem], seen: bool) -> None:
        """Mark single news items as seen or not seen (to keep one as a reminder).

        Raises: OSError, RegistryError, sqlite3.Error.
        """
        if self.settings.user_id > 0:
            versions = [(item.file_id, item.version) for item in items]
            label = organizer.site_label(self.settings.site_url)
            with Registry(self.app_dir / REGISTRY_NAME) as registry:
                registry.set_news_marks(self._site_id(registry, label), versions, seen)

    def mark_news_seen(self) -> None:
        """Mark every file downloaded until now as seen in the News page.

        Raises: OSError, RegistryError, sqlite3.Error.
        """
        if self.settings.user_id > 0:
            label = organizer.site_label(self.settings.site_url)
            with Registry(self.app_dir / REGISTRY_NAME) as registry:
                registry.mark_news_seen(self._site_id(registry, label))

    def announcements(self, courses: list[CourseChoice]) -> list[extras.AnnouncementRow]:
        """Return the announcements of the selected courses with their read flag (RF16).

        Raises: AppError, MoodleError, requests.RequestException, OSError,
        RegistryError, sqlite3.Error.
        """
        aliases = self._aliases_for(courses, selected_only=True)
        with self._client_factory(self.settings.site_url, self._token()) as client:
            rows = extras.announcement_rows(client, self.settings.site_url, aliases)
        label = organizer.site_label(self.settings.site_url)
        with Registry(self.app_dir / REGISTRY_NAME) as registry:
            site_id = self._site_id(registry, label)
            read = registry.read_discussions(site_id, [row.discussion_id for row in rows])
        result = [dataclasses.replace(row, read=row.discussion_id in read) for row in rows]
        return result

    def mark_announcements_read(self, discussion_ids: list[int]) -> None:
        """Remember announcements as read (only their ids are stored).

        Raises: OSError, RegistryError, sqlite3.Error.
        """
        label = organizer.site_label(self.settings.site_url)
        with Registry(self.app_dir / REGISTRY_NAME) as registry:
            registry.mark_discussions_read(self._site_id(registry, label), discussion_ids)

    def calendar_entries(self, courses: list[CourseChoice]) -> list[CalendarEntry]:
        """Return the events of the selected courses, from 30 days ago to a year ahead.

        Submissions, quizzes and VPL activities carry their state: done or
        late (event_state).

        Raises: AppError, MoodleError, requests.RequestException, OSError,
        RegistryError, sqlite3.Error.
        """
        aliases = self._aliases_for(courses, selected_only=True)
        result = []
        if aliases:
            with self._client_factory(self.settings.site_url, self._token()) as client:
                events = calendar_export.fetch_events(client, sorted(aliases), datetime.now(UTC))
                done = self._done_activities(client, events)
            now = int(datetime.now(UTC).timestamp())
            result = [
                CalendarEntry(
                    event.timestart,
                    aliases.get(event.course_id, ""),
                    event.name,
                    calendar_export.event_kind(event),
                    event.url,
                    state=event_state(event, (event.modulename, event.instance) in done, now),
                )
                for event in sorted(events, key=_event_start)
            ]
        return result

    def _done_activities(
        self, client: MoodleClient, events: list[calendar_export.CalendarEvent]
    ) -> set[tuple[str, int]]:
        """Return (module, id) of the activities of the events that are done.

        An assignment is done if it is handed in on the campus (one request
        per assignment) or marked in Aulari; a quiz or VPL activity only if
        marked in Aulari.

        Raises: InvalidTokenError, requests.RequestException, OSError,
        RegistryError, sqlite3.Error.
        """
        label = organizer.site_label(self.settings.site_url)
        with Registry(self.app_dir / REGISTRY_NAME) as registry:
            site_id = self._site_id(registry, label)
            marked_assignments = registry.done_assignments(site_id)
            quizzes = registry.done_quizzes(site_id)
            vpls = registry.done_vpls(site_id)
        result = {(ASSIGN_MODULE, number) for number in marked_assignments}
        result.update({(extras.QUIZ_MODULE, number) for number in quizzes})
        result.update({(extras.VPL_MODULE, number) for number in vpls})
        assignments = {
            event.instance
            for event in events
            if event.modulename == ASSIGN_MODULE and event.instance
        }
        for assignment_id in sorted(assignments - marked_assignments):
            if extras.submission_status(client, assignment_id) == extras.STATUS_SUBMITTED:
                result.add((ASSIGN_MODULE, assignment_id))
        return result

    def calendar_sites(self) -> list[str]:
        """Return the other saved sites shown in the calendar (the active one never is)."""
        others = set(self.sites()) - {self.settings.site_url}
        result = [url for url in self.settings.calendar_sites if url in others]
        return result

    def set_calendar_sites(self, site_urls: list[str]) -> None:
        """Remember which other sites the calendar shows. Raises: OSError when saving."""
        self.settings.calendar_sites = sorted(set(site_urls))
        self.save()

    def calendar_of_sites(self, courses: list[CourseChoice]) -> CalendarData:
        """Return the events of the active site and of the other sites shown with it.

        courses are those of the active site. Another site without a session,
        without selected courses or with an error is skipped and listed; it
        does not stop the others. Each event knows its site.

        Raises: what calendar_entries() raises, for the active site only;
        OSError if the settings cannot be saved when switching sites.
        """
        original = self.settings.site_url
        result = CalendarData()
        for entry in self.calendar_entries(courses):
            result.entries.append(dataclasses.replace(entry, site_url=original))
        others = self.calendar_sites()
        try:
            for site_url in others:
                self.switch_site(site_url)
                self._add_site_calendar(result)
        finally:
            self.switch_site(original)
        result.entries.sort(key=_entry_start)
        return result

    def _add_site_calendar(self, data: CalendarData) -> None:
        """Add the events of the active site to data, or list it if it cannot give them."""
        site_url = self.settings.site_url
        added = False
        try:
            if self.settings.selected_courses and self.is_logged_in():
                for entry in self.calendar_entries(self._course_choices(remember=False)):
                    data.entries.append(dataclasses.replace(entry, site_url=site_url))
                added = True
        except SITE_ERRORS as error:
            logger.warning("Calendar of %s not available: %s", site_url, type(error).__name__)
        if not added:
            data.failed_sites.append(site_url)

    def export_calendar_now(self) -> Path:
        """Write calendari.ics again for the synced selected courses and return its path (D3).

        Raises: AppError('error_no_destination', 'error_calendar_no_courses');
        MoodleError; requests.RequestException; OSError; RegistryError.
        """
        target = self._target()
        with (
            self._client_factory(target.site_url, self._token()) as client,
            Registry(self.app_dir / REGISTRY_NAME) as registry,
        ):
            site_id = registry.get_or_create_site(
                target.site_url, target.user_id, target.academic_year
            )
            aliases = self._selected_aliases(registry, site_id)
            if not aliases:
                raise AppError("error_calendar_no_courses")
            request = CalendarRequest(
                site_id,
                target.site_url,
                target.academic_year,
                target.destination,
                aliases,
                target.year_dir(),
            )
            path, _count = export_calendar(client, registry, request, datetime.now(UTC))
        return path

    def _write_news(self, target: SyncTarget, result: SyncResult) -> None:
        """Add this sync's changes to Novedades.txt (a failure is only logged)."""
        path = news.news_path(target.destination, target.year_dir())
        try:
            if news.write_news(path, result.summary.changes, datetime.now(LOCAL_TIMEZONE)):
                result.news_path = path
        except OSError as error:
            logger.warning("Could not write %s: %s", path.name, error)

    def take_over(self) -> None:
        """Make this computer the owner of the destination folder (D2).

        Raises: AppError('error_no_destination'); OSError.
        """
        if not self.settings.destination:
            raise AppError("error_no_destination")
        take_over_ownership(Path(self.settings.destination), load_machine_id(self.app_dir))
