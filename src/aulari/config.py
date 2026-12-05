"""User settings stored as JSON in the app data folder (never any secret).

The token lives only in the keyring (CLAUDE.md section 4); this file holds
the site, the user id, the destination folder and the course selection.
"""

import json
import os
import secrets
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from aulari import organizer

CONFIG_NAME = "config.json"
DEFAULT_HOST = "https://e-aules.uab.cat"
# Window theme of the Qt interface (design.md section 15.3): '' follows the system.
THEMES = ("", "light", "dark")


def default_site_url(now: datetime | None = None) -> str:
    """Return the e-aules URL of the current academic year (UAB by default, RF1, D6)."""
    moment = now if now is not None else datetime.now(UTC)
    year = organizer.academic_year_from_startdate(int(moment.timestamp()))
    result = f"{DEFAULT_HOST}/{year}"
    return result


@dataclass
class Settings:
    """Everything the app remembers between runs."""

    site_url: str = field(default_factory=default_site_url)
    user_id: int = 0
    destination: str = ""
    selected_courses: list[int] = field(default_factory=list)
    known_courses: list[int] = field(default_factory=list)
    # D13: courses the user classified, and those of them that are other spaces.
    # A course not classified yet follows the automatic proposal.
    classified_courses: list[int] = field(default_factory=list)
    other_spaces: list[int] = field(default_factory=list)
    first_run_notice_seen: bool = False
    language: str = ""  # '' = follow the system language
    auto_sync_hours: int = 0  # 0 = automatic sync off (D7)
    year_folder: str = ""  # folder of the active academic year; '' = '2026-27' (RF20)
    campus_subfolder: str = ""  # folder for the campus material in each course; '' = none
    space_style: str = ""  # '' keeps spaces in the names Aulari creates; '_' or '-' (RF21)
    check_updates: bool = True  # ask GitHub once a day for a newer version (updates.py)
    last_update_check: float = 0.0  # Unix time of the last check
    theme: str = ""  # '' = follow the system, 'light' or 'dark' (one of THEMES)
    # Program the automatic sync task runs (D7); if Aulari now runs from another
    # place (installed instead of unzipped), the task is created again.
    auto_sync_program: str = ""
    # Other saved sites whose events the Calendar page shows next to the active one.
    calendar_sites: list[str] = field(default_factory=list)
    # Other academic year sites (RF19): dicts with site_url, user_id,
    # selected_courses, known_courses, year_folder, classified_courses and
    # other_spaces. The active site uses the fields above.
    other_sites: list[dict] = field(default_factory=list)


def _int_list(value: object) -> list[int] | None:
    """Return value as a list of ints, or None if it is not one."""
    result = None
    if isinstance(value, list) and all(isinstance(item, int) for item in value):
        result = list(value)
    return result


def _text_list(value: object) -> list[str] | None:
    """Return value as a list of strings, or None if it is not one."""
    result = None
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        result = list(value)
    return result


def _text(value: object) -> str:
    """Return value if it is a string, or '' otherwise."""
    result = value if isinstance(value, str) else ""
    return result


def _one_of(value: object, allowed: tuple[str, ...]) -> str:
    """Return value if it is one of the allowed strings, or '' otherwise."""
    result = value if value in allowed else ""
    return result


def site_from_dict(data: object) -> dict | None:
    """Return a clean saved-site dict, or None if data is not a valid one."""
    result = None
    if isinstance(data, dict) and isinstance(data.get("site_url"), str) and data["site_url"]:
        user_id = data.get("user_id")
        result = {
            "site_url": data["site_url"],
            "user_id": user_id if isinstance(user_id, int) else 0,
            "selected_courses": _int_list(data.get("selected_courses")) or [],
            "known_courses": _int_list(data.get("known_courses")) or [],
            "year_folder": _text(data.get("year_folder")),
            "classified_courses": _int_list(data.get("classified_courses")) or [],
            "other_spaces": _int_list(data.get("other_spaces")) or [],
        }
    return result


def settings_from_dict(data: dict) -> Settings:
    """Build Settings from parsed JSON, keeping defaults for missing or wrong values."""
    result = Settings()
    if isinstance(data.get("site_url"), str) and data["site_url"]:
        result.site_url = data["site_url"]
    if isinstance(data.get("user_id"), int):
        result.user_id = data["user_id"]
    if isinstance(data.get("destination"), str):
        result.destination = data["destination"]
    selected = _int_list(data.get("selected_courses"))
    if selected is not None:
        result.selected_courses = selected
    known = _int_list(data.get("known_courses"))
    if known is not None:
        result.known_courses = known
    result.classified_courses = _int_list(data.get("classified_courses")) or []
    result.other_spaces = _int_list(data.get("other_spaces")) or []
    if isinstance(data.get("first_run_notice_seen"), bool):
        result.first_run_notice_seen = data["first_run_notice_seen"]
    if isinstance(data.get("language"), str):
        result.language = data["language"]
    if isinstance(data.get("auto_sync_hours"), int):
        result.auto_sync_hours = data["auto_sync_hours"]
    result.year_folder = _text(data.get("year_folder"))
    result.campus_subfolder = _text(data.get("campus_subfolder"))
    if isinstance(data.get("check_updates"), bool):
        result.check_updates = data["check_updates"]
    if isinstance(data.get("last_update_check"), (int, float)):
        result.last_update_check = float(data["last_update_check"])
    result.auto_sync_program = _text(data.get("auto_sync_program"))
    result.theme = _one_of(data.get("theme"), THEMES)
    result.calendar_sites = _text_list(data.get("calendar_sites")) or []
    if data.get("space_style") in organizer.SPACE_STYLES:
        result.space_style = data["space_style"]
    if isinstance(data.get("other_sites"), list):
        sites = [site_from_dict(item) for item in data["other_sites"]]
        result.other_sites = [site for site in sites if site is not None]
    return result


def load_settings(app_dir: Path) -> Settings:
    """Return the saved settings, or defaults if there is no config file yet.

    Raises: json.JSONDecodeError if the file is corrupt; OSError on read errors.
    """
    result = Settings()
    path = app_dir / CONFIG_NAME
    if path.is_file():
        with path.open(encoding="utf-8") as config_file:
            data = json.load(config_file)
        if isinstance(data, dict):
            result = settings_from_dict(data)
    return result


def save_settings(app_dir: Path, settings: Settings) -> None:
    """Save settings atomically (temporary file + replace).

    Raises: OSError on write errors (the previous file is kept intact).
    """
    app_dir.mkdir(parents=True, exist_ok=True)
    path = app_dir / CONFIG_NAME
    temp = app_dir / f".{CONFIG_NAME}.{secrets.token_hex(4)}.part"
    try:
        with temp.open("w", encoding="utf-8") as config_file:
            json.dump(asdict(settings), config_file, indent=2, ensure_ascii=False)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
