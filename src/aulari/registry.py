"""Local SQLite registry of what was downloaded (docs/design.md section 6).

The database lives in the app data folder (%LOCALAPPDATA%\\aulari\\),
never inside the synced destination. Paths are stored relative to the
destination, with '/' separators.

A file is identified by (site, cmid, filearea, filepath, filename); 'site'
already includes the user id. Each download of a file is a row in
file_versions, so the history of 'Name (YYYY-MM-DD).ext' copies is kept.
This module only touches the database: moving folders or files on disk is
the job of the sync module.
"""

import enum
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Self

from aulari.organizer import apply_space_style

SCHEMA_VERSION = 9
STATE_PRESENT = "present"
STATE_MISSING = "missing"
STATE_REMOVED = "removed_in_moodle"
VALID_STATES = {STATE_PRESENT, STATE_MISSING, STATE_REMOVED}

_SCHEMA = """
CREATE TABLE sites (
    id            INTEGER PRIMARY KEY,
    site_url      TEXT    NOT NULL,
    user_id       INTEGER NOT NULL,
    academic_year TEXT    NOT NULL,
    UNIQUE (site_url, user_id)
);
CREATE TABLE courses (
    site_id   INTEGER NOT NULL REFERENCES sites (id),
    course_id INTEGER NOT NULL,
    alias     TEXT    NOT NULL,
    folder    TEXT    NOT NULL,
    PRIMARY KEY (site_id, course_id)
);
CREATE TABLE sections (
    site_id     INTEGER NOT NULL,
    course_id   INTEGER NOT NULL,
    section_id  INTEGER NOT NULL,
    folder_name TEXT    NOT NULL,
    PRIMARY KEY (site_id, course_id, section_id),
    FOREIGN KEY (site_id, course_id) REFERENCES courses (site_id, course_id)
);
CREATE TABLE files (
    id           INTEGER PRIMARY KEY,
    site_id      INTEGER NOT NULL,
    course_id    INTEGER NOT NULL,
    cmid         INTEGER NOT NULL,
    filearea     TEXT    NOT NULL,
    filepath     TEXT    NOT NULL,
    filename     TEXT    NOT NULL,
    state        TEXT    NOT NULL CHECK (state IN ('present', 'missing', 'removed_in_moodle')),
    last_checked TEXT    NOT NULL,
    UNIQUE (site_id, cmid, filearea, filepath, filename),
    FOREIGN KEY (site_id, course_id) REFERENCES courses (site_id, course_id)
);
CREATE TABLE file_versions (
    file_id       INTEGER NOT NULL REFERENCES files (id),
    version       INTEGER NOT NULL,
    relative_path TEXT    NOT NULL,
    timemodified  INTEGER NOT NULL,
    filesize      INTEGER NOT NULL,
    sha256        TEXT    NOT NULL,
    downloaded_at TEXT    NOT NULL,
    PRIMARY KEY (file_id, version)
);
"""

# Changes applied in order to reach SCHEMA_VERSION: {target version: SQL}.
_MIGRATIONS = {
    2: """
CREATE TABLE calendar_events (
    site_id      INTEGER NOT NULL REFERENCES sites (id),
    event_id     INTEGER NOT NULL,
    timemodified INTEGER NOT NULL,
    sequence     INTEGER NOT NULL,
    PRIMARY KEY (site_id, event_id)
);
""",
    3: """
CREATE TABLE checked_forums (
    site_id  INTEGER NOT NULL REFERENCES sites (id),
    forum_id INTEGER NOT NULL,
    PRIMARY KEY (site_id, forum_id)
);
CREATE TABLE seen_discussions (
    site_id       INTEGER NOT NULL REFERENCES sites (id),
    discussion_id INTEGER NOT NULL,
    PRIMARY KEY (site_id, discussion_id)
);
""",
    # RF21: the original names (with spaces), from which the names on disk are
    # built with the chosen space style. Older rows were created with spaces.
    4: """
ALTER TABLE sections ADD COLUMN plain_name TEXT NOT NULL DEFAULT '';
UPDATE sections SET plain_name = folder_name;
ALTER TABLE file_versions ADD COLUMN plain_path TEXT NOT NULL DEFAULT '';
UPDATE file_versions SET plain_path = (
    SELECT substr(file_versions.relative_path, length(c.folder) + 2)
    FROM files AS f JOIN courses AS c ON c.site_id = f.site_id AND c.course_id = f.course_id
    WHERE f.id = file_versions.file_id
);
""",
    # Phase 6.3b: announcements read in the window (ids only, never their text,
    # RF16) and the moment the user marked the news as seen.
    5: """
CREATE TABLE read_discussions (
    site_id       INTEGER NOT NULL REFERENCES sites (id),
    discussion_id INTEGER NOT NULL,
    PRIMARY KEY (site_id, discussion_id)
);
ALTER TABLE sites ADD COLUMN news_seen_at TEXT NOT NULL DEFAULT '';
""",
    # Assignments the user marked as done in Aulari (handed in outside the
    # campus, or not needed). Only their ids; nothing is sent to Moodle.
    6: """
CREATE TABLE done_assignments (
    site_id       INTEGER NOT NULL REFERENCES sites (id),
    assignment_id INTEGER NOT NULL,
    PRIMARY KEY (site_id, assignment_id)
);
""",
    # Files marked as seen or not seen one by one in the News page; they
    # override news_seen_at until the next 'Mark all as seen'.
    7: """
CREATE TABLE news_marks (
    site_id INTEGER NOT NULL REFERENCES sites (id),
    file_id INTEGER NOT NULL,
    version INTEGER NOT NULL,
    seen    INTEGER NOT NULL,
    PRIMARY KEY (site_id, file_id, version)
);
""",
    # Quizzes the user marked as done (Moodle's attempts are not read: one
    # may try again for a better grade). Only their ids; nothing goes to Moodle.
    8: """
CREATE TABLE done_quizzes (
    site_id INTEGER NOT NULL REFERENCES sites (id),
    quiz_id INTEGER NOT NULL,
    PRIMARY KEY (site_id, quiz_id)
);
""",
    # VPL activities the user marked as done (their web services are not in
    # the mobile app's service). Only their ids; nothing goes to Moodle.
    9: """
CREATE TABLE done_vpls (
    site_id INTEGER NOT NULL REFERENCES sites (id),
    vpl_id  INTEGER NOT NULL,
    PRIMARY KEY (site_id, vpl_id)
);
""",
}

_LATEST_VERSION = """
SELECT v.* FROM file_versions AS v
WHERE v.file_id = ? ORDER BY v.version DESC LIMIT 1
"""


class RegistryError(Exception):
    """The database cannot be used (for example, created by a newer version)."""


class FileStatus(enum.Enum):
    """Result of comparing a Moodle file with the registry."""

    NEW = "new"
    UNCHANGED = "unchanged"
    CHANGED = "changed"


@dataclass(frozen=True)
class FileKey:
    """Stable identity of a Moodle file inside one site (design.md section 6)."""

    cmid: int
    filearea: str
    filepath: str
    filename: str


def _now() -> str:
    """Return the current UTC time as an ISO 8601 string."""
    result = datetime.now(UTC).isoformat(timespec="seconds")
    return result


class Registry:
    """Connection to the registry database. Use it with 'with Registry(path) as r:'."""

    def __init__(self, path: Path) -> None:
        """Open (and create if needed) the database at path.

        Raises: sqlite3.Error if the file cannot be opened;
        RegistryError if it was created by a newer schema version.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        try:
            self._create_or_check_schema()
        except RegistryError, sqlite3.Error:
            # Do not leave the file open (Windows would keep it locked).
            self._conn.close()
            raise

    def __enter__(self) -> Self:
        """Allow 'with Registry(path) as registry:'."""
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Close the connection when the 'with' block ends."""
        self.close()

    def close(self) -> None:
        """Close the database connection."""
        self._conn.close()

    def _create_or_check_schema(self) -> None:
        """Create the tables on a new database, or check the schema version.

        Raises: RegistryError if the database comes from a newer version.
        """
        version = self._conn.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RegistryError(f"Registry schema {version} is newer than {SCHEMA_VERSION}")
        if version == 0:
            # New database: create the version 1 tables, then migrate.
            with self._conn:
                self._conn.executescript(_SCHEMA)
                self._conn.execute("PRAGMA user_version = 1")
            version = 1
        while version < SCHEMA_VERSION:
            version = version + 1
            with self._conn:
                self._conn.executescript(_MIGRATIONS[version])
                self._conn.execute(f"PRAGMA user_version = {version}")

    # --- sites, courses and sections -------------------------------------

    def get_or_create_site(self, site_url: str, user_id: int, academic_year: str) -> int:
        """Return the id of a site, creating it on first use."""
        with self._conn:
            self._conn.execute(
                "INSERT INTO sites (site_url, user_id, academic_year) VALUES (?, ?, ?) "
                "ON CONFLICT (site_url, user_id) DO NOTHING",
                (site_url, user_id, academic_year),
            )
        row = self._conn.execute(
            "SELECT id FROM sites WHERE site_url = ? AND user_id = ?", (site_url, user_id)
        ).fetchone()
        result = row["id"]
        return result

    def site_ids(self, site_url: str = "") -> list[int]:
        """Return the ids of the registered sites of a URL (any user), or of all sites."""
        rows = self._conn.execute(
            "SELECT id FROM sites WHERE ? = '' OR site_url = ? ORDER BY id", (site_url, site_url)
        ).fetchall()
        result = [row["id"] for row in rows]
        return result

    def ensure_course(self, site_id: int, course_id: int, alias: str, folder: str) -> dict:
        """Return the course row, creating it with alias and folder if it is new.

        An existing course keeps its alias and folder: use rename_course_folder().
        """
        with self._conn:
            self._conn.execute(
                "INSERT INTO courses (site_id, course_id, alias, folder) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (site_id, course_id) DO NOTHING",
                (site_id, course_id, alias, folder),
            )
        row = self._conn.execute(
            "SELECT * FROM courses WHERE site_id = ? AND course_id = ?", (site_id, course_id)
        ).fetchone()
        result = dict(row)
        return result

    def course_folders(self, site_id: int) -> dict[int, str]:
        """Return {course_id: folder} for every registered course of a site."""
        rows = self._conn.execute(
            "SELECT course_id, folder FROM courses WHERE site_id = ?", (site_id,)
        ).fetchall()
        result = {row["course_id"]: row["folder"] for row in rows}
        return result

    def course_aliases(self, site_id: int) -> dict[int, str]:
        """Return {course_id: alias} for every registered course of a site."""
        rows = self._conn.execute(
            "SELECT course_id, alias FROM courses WHERE site_id = ?", (site_id,)
        ).fetchall()
        result = {row["course_id"]: row["alias"] for row in rows}
        return result

    def section_folders(self, site_id: int, course_id: int) -> list[str]:
        """Return the folder names of the registered sections of a course, sorted."""
        rows = self._conn.execute(
            "SELECT folder_name FROM sections WHERE site_id = ? AND course_id = ? "
            "ORDER BY folder_name",
            (site_id, course_id),
        ).fetchall()
        result = [row["folder_name"] for row in rows]
        return result

    def _set_course_folder(self, site_id: int, course_id: int, new_folder: str) -> None:
        """Change a course folder and the stored paths under it (no transaction of its own).

        Raises: KeyError if the course is not registered.
        """
        row = self._conn.execute(
            "SELECT folder FROM courses WHERE site_id = ? AND course_id = ?", (site_id, course_id)
        ).fetchone()
        if row is None:
            raise KeyError(f"Course {course_id} is not registered")
        old_prefix = row["folder"] + "/"
        self._conn.execute(
            "UPDATE courses SET folder = ? WHERE site_id = ? AND course_id = ?",
            (new_folder, site_id, course_id),
        )
        self._conn.execute(
            "UPDATE file_versions SET relative_path = ? || substr(relative_path, ?) "
            "WHERE substr(relative_path, 1, ?) = ? AND file_id IN "
            "(SELECT id FROM files WHERE site_id = ? AND course_id = ?)",
            (
                new_folder + "/",
                len(old_prefix) + 1,
                len(old_prefix),
                old_prefix,
                site_id,
                course_id,
            ),
        )

    def rename_course_folder(
        self, site_id: int, course_id: int, new_alias: str, new_folder: str
    ) -> None:
        """Change a course alias and folder and every stored path, in one transaction (RF4).

        Raises: KeyError if the course is not registered.
        """
        with self._conn:
            self._set_course_folder(site_id, course_id, new_folder)
            self._conn.execute(
                "UPDATE courses SET alias = ? WHERE site_id = ? AND course_id = ?",
                (new_alias, site_id, course_id),
            )

    def move_course_folders(self, changes: list[tuple[int, int, str]]) -> None:
        """Change the folder of several courses and the paths under them (RF20).

        Each change is (site_id, course_id, new folder); all go in one transaction.

        Raises: KeyError if a course is not registered (nothing is changed).
        """
        with self._conn:
            for site_id, course_id, new_folder in changes:
                self._set_course_folder(site_id, course_id, new_folder)

    def section_folder(
        self, site_id: int, course_id: int, section_id: int, proposed: str, style: str = ""
    ) -> str:
        """Return the original name of a section folder, storing proposed if it is new.

        Once created, a section folder never changes, even if the teacher
        renames or reorders sections (design.md section 6). The name on disk
        is the original one with the space style applied (RF21).
        """
        with self._conn:
            self._conn.execute(
                "INSERT INTO sections (site_id, course_id, section_id, folder_name, plain_name) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT (site_id, course_id, section_id) DO NOTHING",
                (site_id, course_id, section_id, apply_space_style(proposed, style), proposed),
            )
        row = self._conn.execute(
            "SELECT plain_name FROM sections WHERE site_id = ? AND course_id = ? "
            "AND section_id = ?",
            (site_id, course_id, section_id),
        ).fetchone()
        result = row["plain_name"]
        return result

    # --- space style of the names (RF21) ------------------------------------

    def all_sections(self) -> list[dict]:
        """Return every section with its course folder, folder name and original name."""
        rows = self._conn.execute(
            "SELECT s.site_id, s.course_id, s.section_id, s.folder_name, s.plain_name, "
            "c.folder FROM sections AS s JOIN courses AS c "
            "ON c.site_id = s.site_id AND c.course_id = s.course_id"
        ).fetchall()
        result = [dict(row) for row in rows]
        return result

    def all_versions(self) -> list[dict]:
        """Return every file version with its course folder, path and original path."""
        rows = self._conn.execute(
            "SELECT v.file_id, v.version, v.relative_path, v.plain_path, c.folder "
            "FROM file_versions AS v JOIN files AS f ON f.id = v.file_id "
            "JOIN courses AS c ON c.site_id = f.site_id AND c.course_id = f.course_id"
        ).fetchall()
        result = [dict(row) for row in rows]
        return result

    def rename_paths(self, sections: list[dict], versions: list[dict]) -> None:
        """Store new section folder names and file paths, in one transaction (RF21).

        sections hold site_id, course_id, section_id and folder_name;
        versions hold file_id, version and relative_path.
        """
        with self._conn:
            for section in sections:
                self._conn.execute(
                    "UPDATE sections SET folder_name = ? "
                    "WHERE site_id = ? AND course_id = ? AND section_id = ?",
                    (
                        section["folder_name"],
                        section["site_id"],
                        section["course_id"],
                        section["section_id"],
                    ),
                )
            for version in versions:
                self._conn.execute(
                    "UPDATE file_versions SET relative_path = ? WHERE file_id = ? AND version = ?",
                    (version["relative_path"], version["file_id"], version["version"]),
                )

    # --- files and versions ----------------------------------------------

    def _file_id(self, site_id: int, key: FileKey) -> int | None:
        """Return the id of a registered file, or None."""
        row = self._conn.execute(
            "SELECT id FROM files WHERE site_id = ? AND cmid = ? AND filearea = ? "
            "AND filepath = ? AND filename = ?",
            (site_id, key.cmid, key.filearea, key.filepath, key.filename),
        ).fetchone()
        result = None if row is None else row["id"]
        return result

    def latest_version(self, site_id: int, key: FileKey) -> dict | None:
        """Return the newest version row of a file, or None if never downloaded."""
        result = None
        file_id = self._file_id(site_id, key)
        if file_id is not None:
            row = self._conn.execute(_LATEST_VERSION, (file_id,)).fetchone()
            result = None if row is None else dict(row)
        return result

    def classify(self, site_id: int, key: FileKey, timemodified: int, filesize: int) -> FileStatus:
        """Compare a Moodle file with the registry: NEW, UNCHANGED or CHANGED.

        A new version is detected when timemodified OR filesize differs.
        """
        latest = self.latest_version(site_id, key)
        if latest is None:
            result = FileStatus.NEW
        elif latest["timemodified"] != timemodified or latest["filesize"] != filesize:
            result = FileStatus.CHANGED
        else:
            result = FileStatus.UNCHANGED
        return result

    def record_download(
        self,
        site_id: int,
        course_id: int,
        key: FileKey,
        version: dict,
    ) -> bool:
        """Store a finished download; return True if it created a new version.

        version holds relative_path, plain_path (the original form of the path
        inside the course folder, RF21), timemodified, filesize and sha256. If the
        SHA-256 equals the latest version, no version is added: only its
        date and size are updated (design.md section 6).
        """
        created = False
        now = _now()
        with self._conn:
            self._conn.execute(
                "INSERT INTO files (site_id, course_id, cmid, filearea, filepath, filename, "
                "state, last_checked) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (site_id, cmid, filearea, filepath, filename) "
                "DO UPDATE SET course_id = excluded.course_id, state = excluded.state, "
                "last_checked = excluded.last_checked",
                (
                    site_id,
                    course_id,
                    key.cmid,
                    key.filearea,
                    key.filepath,
                    key.filename,
                    STATE_PRESENT,
                    now,
                ),
            )
            file_id = self._file_id(site_id, key)
            latest = self._conn.execute(_LATEST_VERSION, (file_id,)).fetchone()
            if latest is not None and latest["sha256"] == version["sha256"]:
                self._conn.execute(
                    "UPDATE file_versions SET timemodified = ?, filesize = ? "
                    "WHERE file_id = ? AND version = ?",
                    (version["timemodified"], version["filesize"], file_id, latest["version"]),
                )
            else:
                number = 1 if latest is None else latest["version"] + 1
                self._conn.execute(
                    "INSERT INTO file_versions (file_id, version, relative_path, timemodified, "
                    "filesize, sha256, downloaded_at, plain_path) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        file_id,
                        number,
                        version["relative_path"],
                        version["timemodified"],
                        version["filesize"],
                        version["sha256"],
                        now,
                        version["plain_path"],
                    ),
                )
                created = True
        return created

    def mark_seen(self, site_id: int, key: FileKey) -> None:
        """Update last_checked; a file back in Moodle stops being 'removed_in_moodle'."""
        with self._conn:
            self._conn.execute(
                "UPDATE files SET last_checked = ?, "
                "state = CASE WHEN state = ? THEN ? ELSE state END "
                "WHERE site_id = ? AND cmid = ? AND filearea = ? AND filepath = ? AND filename = ?",
                (
                    _now(),
                    STATE_REMOVED,
                    STATE_PRESENT,
                    site_id,
                    key.cmid,
                    key.filearea,
                    key.filepath,
                    key.filename,
                ),
            )

    def set_state(self, site_id: int, key: FileKey, state: str) -> None:
        """Set the state of a file: present, missing or removed_in_moodle.

        Raises: ValueError if state is not one of the valid states.
        """
        if state not in VALID_STATES:
            raise ValueError(f"Invalid state: {state}")
        with self._conn:
            self._conn.execute(
                "UPDATE files SET state = ? WHERE site_id = ? AND cmid = ? AND filearea = ? "
                "AND filepath = ? AND filename = ?",
                (state, site_id, key.cmid, key.filearea, key.filepath, key.filename),
            )

    def mark_removed(self, site_id: int, course_id: int, seen: set[FileKey]) -> int:
        """Mark files of a course not in seen as removed_in_moodle; return how many.

        Nothing is ever deleted locally (design.md section 6).
        """
        rows = self._conn.execute(
            "SELECT id, cmid, filearea, filepath, filename FROM files "
            "WHERE site_id = ? AND course_id = ? AND state != ?",
            (site_id, course_id, STATE_REMOVED),
        ).fetchall()
        removed_ids = [
            (row["id"],)
            for row in rows
            if FileKey(row["cmid"], row["filearea"], row["filepath"], row["filename"]) not in seen
        ]
        with self._conn:
            self._conn.executemany(
                f"UPDATE files SET state = '{STATE_REMOVED}' WHERE id = ?", removed_ids
            )
        result = len(removed_ids)
        return result

    def files_of_course(self, site_id: int, course_id: int) -> list[dict]:
        """Return every file of a course with its state and latest version (RF8, RF11)."""
        rows = self._conn.execute(
            "SELECT f.cmid, f.filearea, f.filepath, f.filename, f.state, v.version, "
            "v.relative_path, v.timemodified, v.filesize, v.sha256 FROM files AS f "
            "LEFT JOIN file_versions AS v ON v.file_id = f.id AND v.version = "
            "(SELECT MAX(version) FROM file_versions WHERE file_id = f.id) "
            "WHERE f.site_id = ? AND f.course_id = ? ORDER BY f.id",
            (site_id, course_id),
        ).fetchall()
        result = [dict(row) for row in rows]
        return result

    # --- news in the window (Phase 6.3b) ---------------------------------

    def recent_versions(self, site_id: int, since: str, limit: int) -> list[dict]:
        """Return the file versions downloaded since an ISO 8601 moment, newest first.

        Each row has the course id and alias, the version number (1 = new
        file), relative_path (from the destination), plain_path (inside the
        course folder) and downloaded_at.
        """
        rows = self._conn.execute(
            "SELECT f.course_id, c.alias, v.file_id, v.version, v.relative_path, v.plain_path, "
            "v.downloaded_at FROM file_versions AS v JOIN files AS f ON f.id = v.file_id "
            "JOIN courses AS c ON c.site_id = f.site_id AND c.course_id = f.course_id "
            "WHERE f.site_id = ? AND v.downloaded_at >= ? "
            "ORDER BY v.downloaded_at DESC, v.file_id DESC, v.version DESC LIMIT ?",
            (site_id, since, limit),
        ).fetchall()
        result = [dict(row) for row in rows]
        return result

    def news_seen_at(self, site_id: int) -> str:
        """Return when the news were last marked as seen (ISO 8601), or '' if never."""
        row = self._conn.execute(
            "SELECT news_seen_at FROM sites WHERE id = ?", (site_id,)
        ).fetchone()
        result = row["news_seen_at"] if row is not None else ""
        return result

    def mark_news_seen(self, site_id: int) -> None:
        """Remember that every news item downloaded until now was seen.

        The marks of single files are dropped: everything is seen now.
        """
        with self._conn:
            self._conn.execute("UPDATE sites SET news_seen_at = ? WHERE id = ?", (_now(), site_id))
            self._conn.execute("DELETE FROM news_marks WHERE site_id = ?", (site_id,))

    def news_marks(self, site_id: int) -> dict[tuple[int, int], bool]:
        """Return {(file id, version): seen} for the files marked one by one."""
        rows = self._conn.execute(
            "SELECT file_id, version, seen FROM news_marks WHERE site_id = ?", (site_id,)
        ).fetchall()
        result = {(row["file_id"], row["version"]): bool(row["seen"]) for row in rows}
        return result

    def set_news_marks(self, site_id: int, versions: list[tuple[int, int]], seen: bool) -> None:
        """Mark file versions as seen or not seen, one by one."""
        with self._conn:
            self._conn.executemany(
                "INSERT INTO news_marks (site_id, file_id, version, seen) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (site_id, file_id, version) DO UPDATE SET seen = excluded.seen",
                [(site_id, file_id, version, int(seen)) for file_id, version in versions],
            )

    # --- calendar ------------------------------------------------------

    def event_sequence(self, site_id: int, event_id: int, timemodified: int) -> int:
        """Return the iCalendar SEQUENCE of an event, raising it when the event changed.

        A new event starts at 0; each new timemodified adds 1, so calendars
        update the event instead of duplicating it (design.md section 8).
        """
        row = self._conn.execute(
            "SELECT timemodified, sequence FROM calendar_events WHERE site_id = ? AND event_id = ?",
            (site_id, event_id),
        ).fetchone()
        result = 0
        if row is not None:
            result = row["sequence"]
            if row["timemodified"] != timemodified:
                result = result + 1
        with self._conn:
            self._conn.execute(
                "INSERT INTO calendar_events (site_id, event_id, timemodified, sequence) "
                "VALUES (?, ?, ?, ?) ON CONFLICT (site_id, event_id) "
                "DO UPDATE SET timemodified = excluded.timemodified, sequence = excluded.sequence",
                (site_id, event_id, timemodified, result),
            )
        return result

    # --- announcements (RF16) ------------------------------------------

    def forum_checked(self, site_id: int, forum_id: int) -> bool:
        """Return True if this news forum was already checked once."""
        row = self._conn.execute(
            "SELECT 1 FROM checked_forums WHERE site_id = ? AND forum_id = ?", (site_id, forum_id)
        ).fetchone()
        result = row is not None
        return result

    def seen_discussions(self, site_id: int, discussion_ids: list[int]) -> set[int]:
        """Return which of discussion_ids were already seen."""
        result = set()
        for discussion_id in discussion_ids:
            row = self._conn.execute(
                "SELECT 1 FROM seen_discussions WHERE site_id = ? AND discussion_id = ?",
                (site_id, discussion_id),
            ).fetchone()
            if row is not None:
                result.add(discussion_id)
        return result

    def mark_discussions_seen(self, site_id: int, forum_id: int, discussion_ids: list[int]) -> None:
        """Remember the forum as checked and the discussions as seen."""
        with self._conn:
            self._conn.execute(
                "INSERT INTO checked_forums (site_id, forum_id) VALUES (?, ?) "
                "ON CONFLICT (site_id, forum_id) DO NOTHING",
                (site_id, forum_id),
            )
            self._conn.executemany(
                "INSERT INTO seen_discussions (site_id, discussion_id) VALUES (?, ?) "
                "ON CONFLICT (site_id, discussion_id) DO NOTHING",
                [(site_id, discussion_id) for discussion_id in discussion_ids],
            )

    def read_discussions(self, site_id: int, discussion_ids: list[int]) -> set[int]:
        """Return which of discussion_ids were opened or marked as read in the window."""
        result = set()
        for discussion_id in discussion_ids:
            row = self._conn.execute(
                "SELECT 1 FROM read_discussions WHERE site_id = ? AND discussion_id = ?",
                (site_id, discussion_id),
            ).fetchone()
            if row is not None:
                result.add(discussion_id)
        return result

    def mark_discussions_read(self, site_id: int, discussion_ids: list[int]) -> None:
        """Remember the discussions as read (only their ids are stored)."""
        with self._conn:
            self._conn.executemany(
                "INSERT INTO read_discussions (site_id, discussion_id) VALUES (?, ?) "
                "ON CONFLICT (site_id, discussion_id) DO NOTHING",
                [(site_id, discussion_id) for discussion_id in discussion_ids],
            )

    # --- assignments marked as done ------------------------------------

    def done_assignments(self, site_id: int) -> set[int]:
        """Return the ids of the assignments marked as done in Aulari."""
        rows = self._conn.execute(
            "SELECT assignment_id FROM done_assignments WHERE site_id = ?", (site_id,)
        ).fetchall()
        result = {row["assignment_id"] for row in rows}
        return result

    def set_assignments_done(self, site_id: int, assignment_ids: list[int], done: bool) -> None:
        """Mark assignments as done, or remove the mark."""
        pairs = [(site_id, assignment_id) for assignment_id in assignment_ids]
        with self._conn:
            if done:
                self._conn.executemany(
                    "INSERT INTO done_assignments (site_id, assignment_id) VALUES (?, ?) "
                    "ON CONFLICT (site_id, assignment_id) DO NOTHING",
                    pairs,
                )
            else:
                self._conn.executemany(
                    "DELETE FROM done_assignments WHERE site_id = ? AND assignment_id = ?", pairs
                )

    # --- quizzes marked as done ----------------------------------------

    def done_quizzes(self, site_id: int) -> set[int]:
        """Return the ids of the quizzes marked as done in Aulari."""
        rows = self._conn.execute(
            "SELECT quiz_id FROM done_quizzes WHERE site_id = ?", (site_id,)
        ).fetchall()
        result = {row["quiz_id"] for row in rows}
        return result

    def set_quizzes_done(self, site_id: int, quiz_ids: list[int], done: bool) -> None:
        """Mark quizzes as done, or remove the mark."""
        pairs = [(site_id, quiz_id) for quiz_id in quiz_ids]
        with self._conn:
            if done:
                self._conn.executemany(
                    "INSERT INTO done_quizzes (site_id, quiz_id) VALUES (?, ?) "
                    "ON CONFLICT (site_id, quiz_id) DO NOTHING",
                    pairs,
                )
            else:
                self._conn.executemany(
                    "DELETE FROM done_quizzes WHERE site_id = ? AND quiz_id = ?", pairs
                )

    # --- VPL activities marked as done ---------------------------------

    def done_vpls(self, site_id: int) -> set[int]:
        """Return the ids of the VPL activities marked as done in Aulari."""
        rows = self._conn.execute(
            "SELECT vpl_id FROM done_vpls WHERE site_id = ?", (site_id,)
        ).fetchall()
        result = {row["vpl_id"] for row in rows}
        return result

    def set_vpls_done(self, site_id: int, vpl_ids: list[int], done: bool) -> None:
        """Mark VPL activities as done, or remove the mark."""
        pairs = [(site_id, vpl_id) for vpl_id in vpl_ids]
        with self._conn:
            if done:
                self._conn.executemany(
                    "INSERT INTO done_vpls (site_id, vpl_id) VALUES (?, ?) "
                    "ON CONFLICT (site_id, vpl_id) DO NOTHING",
                    pairs,
                )
            else:
                self._conn.executemany(
                    "DELETE FROM done_vpls WHERE site_id = ? AND vpl_id = ?", pairs
                )
