"""Unit tests for aulari.registry, using temporary SQLite files."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from aulari.registry import (
    STATE_MISSING,
    STATE_PRESENT,
    STATE_REMOVED,
    FileKey,
    FileStatus,
    Registry,
    RegistryError,
)

SITE_URL = "https://moodle.example.test/2026-27"
COURSE = 1072
KEY = FileKey(cmid=55132, filearea="content", filepath="/", filename="Tema 1.pdf")
OTHER_KEY = FileKey(cmid=55133, filearea="content", filepath="/practiques/", filename="P1.zip")


def version(path: str, timemodified: int = 1000, filesize: int = 50, sha256: str = "aa") -> dict:
    """Return the version data that record_download() expects."""
    return {
        "relative_path": path,
        "timemodified": timemodified,
        "filesize": filesize,
        "sha256": sha256,
        "plain_path": "/".join(path.split("/")[2:]),
    }


class RegistryTestCase(unittest.TestCase):
    """Base class: a fresh registry in a temporary folder, with one site and course."""

    def setUp(self) -> None:
        """Create the database, a site and a course."""
        self.folder = tempfile.TemporaryDirectory()
        self.db_path = Path(self.folder.name) / "data" / "registry.sqlite3"
        self.registry = Registry(self.db_path)
        self.site = self.registry.get_or_create_site(SITE_URL, 42, "2026-27")
        self.registry.ensure_course(self.site, COURSE, "SO", "2026-27/SO")

    def tearDown(self) -> None:
        """Close the database before deleting the folder (Windows locks open files)."""
        self.registry.close()
        self.folder.cleanup()


class SchemaTests(RegistryTestCase):
    """Tests for database creation and schema version."""

    def test_reopening_keeps_data(self) -> None:
        """Closing and opening again keeps the site and does not recreate tables."""
        self.registry.close()
        with Registry(self.db_path) as reopened:
            self.assertEqual(reopened.get_or_create_site(SITE_URL, 42, "2026-27"), self.site)

    def test_newer_schema_is_rejected(self) -> None:
        """A database from a newer app version raises RegistryError."""
        self.registry.close()
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA user_version = 99")
        conn.close()
        with self.assertRaises(RegistryError):
            Registry(self.db_path)

    def test_invalid_state_is_rejected_by_database(self) -> None:
        """The CHECK constraint protects the state column even from raw SQL."""
        self.registry.record_download(self.site, COURSE, KEY, version("2026-27/SO/a.pdf"))
        with self.assertRaises(sqlite3.IntegrityError), self.registry._conn:
            self.registry._conn.execute("UPDATE files SET state = 'deleted'")


class SiteCourseSectionTests(RegistryTestCase):
    """Tests for sites, courses and sections."""

    def test_site_is_created_once(self) -> None:
        """The same site and user give the same id; another user gets a new one."""
        self.assertEqual(self.registry.get_or_create_site(SITE_URL, 42, "2026-27"), self.site)
        self.assertNotEqual(self.registry.get_or_create_site(SITE_URL, 7, "2026-27"), self.site)

    def test_existing_course_keeps_alias(self) -> None:
        """ensure_course() never overwrites an alias chosen earlier."""
        course = self.registry.ensure_course(self.site, COURSE, "OTHER", "2026-27/OTHER")
        self.assertEqual(course["alias"], "SO")
        self.assertEqual(course["folder"], "2026-27/SO")

    def test_section_folder_is_fixed(self) -> None:
        """A renamed section in Moodle keeps its original folder."""
        first = self.registry.section_folder(self.site, COURSE, 900, "03 - Tema 3")
        second = self.registry.section_folder(self.site, COURSE, 900, "03 - Processos")
        self.assertEqual(first, "03 - Tema 3")
        self.assertEqual(second, "03 - Tema 3")


class VersionTests(RegistryTestCase):
    """Tests for classify() and record_download()."""

    def test_classify_new_unchanged_changed(self) -> None:
        """New until downloaded; changed if timemodified or filesize differ."""
        self.assertEqual(self.registry.classify(self.site, KEY, 1000, 50), FileStatus.NEW)
        self.registry.record_download(self.site, COURSE, KEY, version("2026-27/SO/a.pdf"))
        self.assertEqual(self.registry.classify(self.site, KEY, 1000, 50), FileStatus.UNCHANGED)
        self.assertEqual(self.registry.classify(self.site, KEY, 2000, 50), FileStatus.CHANGED)
        self.assertEqual(self.registry.classify(self.site, KEY, 1000, 51), FileStatus.CHANGED)

    def test_new_content_creates_version(self) -> None:
        """A different SHA-256 adds version 2 and keeps version 1."""
        first = self.registry.record_download(self.site, COURSE, KEY, version("2026-27/SO/a.pdf"))
        second = self.registry.record_download(
            self.site, COURSE, KEY, version("2026-27/SO/a (2026-11-06).pdf", 2000, 60, "bb")
        )
        self.assertTrue(first)
        self.assertTrue(second)
        latest = self.registry.latest_version(self.site, KEY)
        self.assertEqual(latest["version"], 2)
        self.assertEqual(latest["relative_path"], "2026-27/SO/a (2026-11-06).pdf")

    def test_same_content_only_updates_date(self) -> None:
        """Same SHA-256 with a new timemodified does not create a version (design §6)."""
        self.registry.record_download(self.site, COURSE, KEY, version("2026-27/SO/a.pdf"))
        created = self.registry.record_download(
            self.site, COURSE, KEY, version("ignored/path.pdf", 3000, 50, "aa")
        )
        self.assertFalse(created)
        latest = self.registry.latest_version(self.site, KEY)
        self.assertEqual(latest["version"], 1)
        self.assertEqual(latest["timemodified"], 3000)
        self.assertEqual(latest["relative_path"], "2026-27/SO/a.pdf")
        self.assertEqual(self.registry.classify(self.site, KEY, 3000, 50), FileStatus.UNCHANGED)


class StateTests(RegistryTestCase):
    """Tests for mark_removed(), mark_seen(), set_state() and files_of_course()."""

    def setUp(self) -> None:
        """Register two downloaded files."""
        super().setUp()
        self.registry.record_download(self.site, COURSE, KEY, version("2026-27/SO/a.pdf"))
        self.registry.record_download(self.site, COURSE, OTHER_KEY, version("2026-27/SO/P1.zip"))

    def states(self) -> dict:
        """Return {filename: state} for the course."""
        rows = self.registry.files_of_course(self.site, COURSE)
        return {row["filename"]: row["state"] for row in rows}

    def test_files_missing_from_moodle_are_marked(self) -> None:
        """Only files not seen in this sync become removed_in_moodle."""
        count = self.registry.mark_removed(self.site, COURSE, {KEY})
        self.assertEqual(count, 1)
        self.assertEqual(self.states(), {"Tema 1.pdf": STATE_PRESENT, "P1.zip": STATE_REMOVED})
        self.assertEqual(self.registry.mark_removed(self.site, COURSE, {KEY}), 0)

    def test_file_back_in_moodle_is_present_again(self) -> None:
        """mark_seen() undoes removed_in_moodle but not missing."""
        self.registry.mark_removed(self.site, COURSE, {KEY})
        self.registry.set_state(self.site, KEY, STATE_MISSING)
        self.registry.mark_seen(self.site, OTHER_KEY)
        self.registry.mark_seen(self.site, KEY)
        self.assertEqual(self.states(), {"Tema 1.pdf": STATE_MISSING, "P1.zip": STATE_PRESENT})

    def test_invalid_state_is_rejected(self) -> None:
        """set_state() only accepts the three valid states."""
        with self.assertRaises(ValueError):
            self.registry.set_state(self.site, KEY, "deleted")

    def test_files_of_course_shows_latest_version(self) -> None:
        """Each file appears once, with its newest version."""
        self.registry.record_download(
            self.site, COURSE, KEY, version("2026-27/SO/a (v2).pdf", 2000, 60, "bb")
        )
        rows = self.registry.files_of_course(self.site, COURSE)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["version"], 2)
        self.assertEqual(rows[0]["relative_path"], "2026-27/SO/a (v2).pdf")


class RenameTests(RegistryTestCase):
    """Tests for rename_course_folder() (RF4)."""

    def test_rename_updates_alias_and_paths(self) -> None:
        """Alias, folder and every version path change together."""
        self.registry.record_download(
            self.site, COURSE, KEY, version("2026-27/SO/00 - General/a.pdf")
        )
        self.registry.record_download(
            self.site, COURSE, KEY, version("2026-27/SO/00 - General/a (v2).pdf", 2, 2, "bb")
        )
        self.registry.rename_course_folder(self.site, COURSE, "SOP", "2026-27/SOP")
        course = self.registry.ensure_course(self.site, COURSE, "x", "x")
        self.assertEqual((course["alias"], course["folder"]), ("SOP", "2026-27/SOP"))
        paths = [
            row["relative_path"]
            for row in self.registry._conn.execute("SELECT relative_path FROM file_versions")
        ]
        self.assertEqual(
            sorted(paths), ["2026-27/SOP/00 - General/a (v2).pdf", "2026-27/SOP/00 - General/a.pdf"]
        )

    def test_rename_does_not_touch_similar_prefixes(self) -> None:
        """A folder named 'SO' must not rewrite paths of another course in 'SOP'."""
        self.registry.ensure_course(self.site, 2000, "SOP", "2026-27/SOP")
        self.registry.record_download(self.site, 2000, OTHER_KEY, version("2026-27/SOP/P1.zip"))
        self.registry.rename_course_folder(self.site, COURSE, "SO2", "2026-27/SO2")
        latest = self.registry.latest_version(self.site, OTHER_KEY)
        self.assertEqual(latest["relative_path"], "2026-27/SOP/P1.zip")

    def test_unknown_course_raises(self) -> None:
        """Renaming a course that is not registered raises KeyError."""
        with self.assertRaises(KeyError):
            self.registry.rename_course_folder(self.site, 999, "X", "2026-27/X")


class OriginalNamesMigrationTests(RegistryTestCase):
    """Schema 4 (RF21): older rows get their original names from the stored ones."""

    def test_version_3_database_is_migrated(self) -> None:
        """Section and file names created with spaces become their original names."""
        self.registry.section_folder(self.site, COURSE, 900, "03 - Tema 3")
        self.registry.record_download(
            self.site, COURSE, KEY, version("2026-27/SO/03 - Tema 3/Tema 1.pdf")
        )
        self.registry.close()
        conn = sqlite3.connect(self.db_path)
        with conn:
            conn.execute("ALTER TABLE sections DROP COLUMN plain_name")
            conn.execute("ALTER TABLE file_versions DROP COLUMN plain_path")
            conn.execute("DROP TABLE read_discussions")
            conn.execute("ALTER TABLE sites DROP COLUMN news_seen_at")
            conn.execute("DROP TABLE done_assignments")
            conn.execute("DROP TABLE news_marks")
            conn.execute("DROP TABLE done_quizzes")
            conn.execute("DROP TABLE done_vpls")
            conn.execute("PRAGMA user_version = 3")
        conn.close()
        self.registry = Registry(self.db_path)
        self.assertEqual(self.registry.section_folder(self.site, COURSE, 900, "x"), "03 - Tema 3")
        latest = self.registry.latest_version(self.site, KEY)
        self.assertEqual(latest["plain_path"], "03 - Tema 3/Tema 1.pdf")


class NewsAndReadTests(RegistryTestCase):
    """recent_versions(), news_seen_at() and read discussions (Phase 6.3b)."""

    def test_recent_versions(self) -> None:
        """Every version since the moment, newest first, with the course alias."""
        self.registry.record_download(self.site, COURSE, KEY, version("2026-27/SO/00 - G/a.pdf"))
        self.registry.record_download(
            self.site, COURSE, KEY, version("2026-27/SO/00 - G/a.pdf", sha256="bb")
        )
        rows = self.registry.recent_versions(self.site, "2000-01-01", 10)
        self.assertEqual([row["version"] for row in rows], [2, 1])
        self.assertEqual((rows[0]["alias"], rows[0]["plain_path"]), ("SO", "00 - G/a.pdf"))
        self.assertEqual(self.registry.recent_versions(self.site, "2999-01-01", 10), [])
        self.assertEqual(len(self.registry.recent_versions(self.site, "2000-01-01", 1)), 1)

    def test_news_seen(self) -> None:
        """Never seen gives ''; marking stores the current moment."""
        self.assertEqual(self.registry.news_seen_at(self.site), "")
        self.registry.mark_news_seen(self.site)
        self.assertGreater(self.registry.news_seen_at(self.site), "2026")

    def test_news_marks(self) -> None:
        """Single marks are kept and changed; 'mark all as seen' drops them."""
        self.registry.set_news_marks(self.site, [(1, 1), (2, 1)], seen=False)
        self.registry.set_news_marks(self.site, [(2, 1)], seen=True)
        self.assertEqual(self.registry.news_marks(self.site), {(1, 1): False, (2, 1): True})
        self.registry.mark_news_seen(self.site)
        self.assertEqual(self.registry.news_marks(self.site), {})

    def test_read_discussions(self) -> None:
        """Only the ids marked as read come back; marking twice is harmless."""
        self.registry.mark_discussions_read(self.site, [5, 6])
        self.registry.mark_discussions_read(self.site, [6])
        self.assertEqual(self.registry.read_discussions(self.site, [5, 6, 7]), {5, 6})


class DoneAssignmentsTests(RegistryTestCase):
    """Assignments marked as done in Aulari (only their ids)."""

    def test_mark_and_unmark(self) -> None:
        """Marking twice is harmless; unmarking removes only those ids."""
        self.registry.set_assignments_done(self.site, [6118, 6119], done=True)
        self.registry.set_assignments_done(self.site, [6118], done=True)
        self.assertEqual(self.registry.done_assignments(self.site), {6118, 6119})
        self.registry.set_assignments_done(self.site, [6119], done=False)
        self.assertEqual(self.registry.done_assignments(self.site), {6118})

    def test_quizzes_are_kept_apart(self) -> None:
        """A quiz and an assignment with the same id are marked separately."""
        self.registry.set_quizzes_done(self.site, [6118, 77], done=True)
        self.assertEqual(self.registry.done_quizzes(self.site), {6118, 77})
        self.assertEqual(self.registry.done_assignments(self.site), set())
        self.registry.set_quizzes_done(self.site, [77], done=False)
        self.assertEqual(self.registry.done_quizzes(self.site), {6118})

    def test_vpl_labs_are_kept_apart(self) -> None:
        """A VPL lab is marked apart from assignments and quizzes with the same id."""
        self.registry.set_vpls_done(self.site, [6118, 77], done=True)
        self.assertEqual(self.registry.done_vpls(self.site), {6118, 77})
        self.assertEqual(self.registry.done_quizzes(self.site), set())
        self.registry.set_vpls_done(self.site, [77], done=False)
        self.assertEqual(self.registry.done_vpls(self.site), {6118})


class FolderTests(RegistryTestCase):
    """course_aliases(), section_folders() and move_course_folders() (RF20)."""

    def test_aliases_and_sections(self) -> None:
        """Aliases come from their own column, not from the end of the folder path."""
        self.registry.ensure_course(self.site, 2000, "BD", "2n Curs/BD/Campus")
        self.registry.section_folder(self.site, 2000, 7, "01 - Tema 1")
        self.registry.section_folder(self.site, 2000, 3, "00 - General")
        self.assertEqual(self.registry.course_aliases(self.site)[2000], "BD")
        self.assertEqual(
            self.registry.section_folders(self.site, 2000), ["00 - General", "01 - Tema 1"]
        )

    def test_move_several_courses_at_once(self) -> None:
        """Every course folder and stored path changes; aliases stay."""
        self.registry.ensure_course(self.site, 2000, "BD", "2026-27/BD")
        self.registry.record_download(self.site, COURSE, KEY, version("2026-27/SO/00 - G/a.pdf"))
        self.registry.move_course_folders(
            [(self.site, COURSE, "2n Curs/SO/Campus"), (self.site, 2000, "2n Curs/BD/Campus")]
        )
        latest = self.registry.latest_version(self.site, KEY)
        self.assertEqual(latest["relative_path"], "2n Curs/SO/Campus/00 - G/a.pdf")
        self.assertEqual(self.registry.course_folders(self.site)[2000], "2n Curs/BD/Campus")
        self.assertEqual(self.registry.course_aliases(self.site)[COURSE], "SO")

    def test_unknown_course_changes_nothing(self) -> None:
        """One unknown course rolls back the whole change."""
        with self.assertRaises(KeyError):
            self.registry.move_course_folders([(self.site, COURSE, "X/SO"), (self.site, 999, "X")])
        self.assertEqual(self.registry.course_folders(self.site)[COURSE], "2026-27/SO")


if __name__ == "__main__":
    unittest.main()
