"""Tests for the texts built from sync results (summary.py) and for scheduler support."""

import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from aulari import scheduler, summary
from aulari.app import AppError, Deadline, SiteSyncResult, SyncResult
from aulari.extras import Announcement, GradeItem, SubmissionRow
from aulari.sync import Progress, SyncSummary
from aulari.texts import text

TOKEN = "0123456789abcdef0123456789abcdef"
DUE = int(datetime(2026, 11, 9, 22, 59, tzinfo=UTC).timestamp())  # Monday 23:59 in Madrid
WHEN = DUE


class SummaryTextTests(unittest.TestCase):
    """Tests for progress_text(), summary_text() and deadline_line()."""

    def test_progress_line(self) -> None:
        """The line shows the alias, a 1-based counter and the file name."""
        line = summary.progress_text(Progress("2026-27/SO", 2, 34, "Tema 1.pdf"))
        self.assertEqual(
            line, text("sync_progress", course="SO", done=3, total=34, filename="Tema 1.pdf")
        )

    def test_summary_with_calendar(self) -> None:
        """Counts and the calendar line appear; zero optional counts are hidden."""
        result = SyncResult(
            SyncSummary(new=2, unchanged=31), Path("C:/Campus/2026-27/calendari.ics"), 6
        )
        lines = summary.summary_text(result).splitlines()
        self.assertIn(text("summary_new", count=2), lines)
        self.assertIn(text("summary_errors", count=0), lines)
        self.assertNotIn(text("summary_adopted", count=0), lines)
        self.assertTrue(lines[-1].startswith(text("calendar_done", count=6, path="")[:20]))

    def test_errors_are_limited_and_redacted(self) -> None:
        """At most five errors are listed, and secrets never reach the screen."""
        errors = [f"file{index}.pdf: bad token={TOKEN}" for index in range(8)]
        text_shown = summary.summary_text(SyncResult(SyncSummary(errors=errors)))
        self.assertEqual(text_shown.count("•"), summary.MAX_ERRORS_SHOWN)
        self.assertIn(text("summary_more_errors", count=3), text_shown)
        self.assertNotIn(TOKEN, text_shown)

    def test_expired_and_cancelled(self) -> None:
        """An expired token and a cancel are reported first."""
        lines = summary.summary_text(
            SyncResult(SyncSummary(invalid_token=True, cancelled=True))
        ).splitlines()
        self.assertEqual(lines[:2], [text("error_invalid_token"), text("summary_cancelled")])

    def test_deadline_line(self) -> None:
        """Weekday and time are shown in Madrid time, with the course alias."""
        self.assertEqual(
            summary.deadline_line(Deadline(DUE, "SO", "Entrega P1")),
            text(
                "deadline_line", weekday="lun", date="09/11 23:59", course="SO", name="Entrega P1"
            ),
        )

    def test_news_line_in_summary(self) -> None:
        """When Novedades.txt was written, the summary says where."""
        result = SyncResult(SyncSummary(new=1), news_path=Path("C:/Campus/2026-27/Novedades.txt"))
        self.assertIn(text("summary_news", path=result.news_path), summary.summary_text(result))


class RowTextTests(unittest.TestCase):
    """Formatting of table rows and the announcements summary line."""

    def test_submission_rows(self) -> None:
        """Statuses are translated, missing dates become a dash."""
        rows = summary.submission_rows(
            [
                SubmissionRow("SO", "P1", WHEN, "submitted", "8,50", True),
                SubmissionRow("EC", "P2", 0, "new", "—", False),
            ]
        )
        self.assertEqual(
            rows[0], ("SO", "P1", "09/11/2026 23:59", text("status_submitted"), "8,50", text("yes"))
        )
        self.assertEqual(rows[1], ("EC", "P2", "—", text("status_new"), "—", ""))

    def test_item_rows(self) -> None:
        """Grade items keep their order and values; the course total gets its name."""
        items = [GradeItem("P1", "8,50", "0–10", "85,00 %")]
        self.assertEqual(summary.item_rows(items), [("P1", "8,50", "0–10", "85,00 %")])
        total = GradeItem("", "7,25", "0–10", "72,50 %", is_course_total=True)
        self.assertEqual(summary.item_rows([total])[0][0], text("grade_course_total"))

    def test_summary_mentions_announcements(self) -> None:
        """New announcements, or a check error, appear in the sync summary."""
        found = SyncResult(SyncSummary(), announcements=[Announcement("SO", "A", "", WHEN)])
        self.assertIn(text("summary_announcements", count=1), summary.summary_text(found))
        failed = SyncResult(SyncSummary(), announcements_error="accessexception")
        self.assertIn(
            text("announcements_error", error="accessexception"), summary.summary_text(failed)
        )


class SyncAllTextTests(unittest.TestCase):
    """sync_all_text(): one block per academic year."""

    def test_blocks(self) -> None:
        """Synced, skipped and failed years each get a header and their text."""
        results = [
            SiteSyncResult("https://x.test/2026-27", SyncResult(SyncSummary(new=2))),
            SiteSyncResult("https://x.test/2025-26", skipped_key="site_skipped_no_courses"),
            SiteSyncResult("https://x.test/2024-25", error=AppError("error_invalid_token")),
        ]
        shown = summary.sync_all_text(results)
        first = text("site_header", site="2026-27") + "\n" + text("summary_new", count=2)
        last = text("site_header", site="2024-25") + "\n" + text("error_invalid_token")
        self.assertIn(first, shown)
        self.assertIn(text("site_skipped_no_courses"), shown)
        self.assertIn(last, shown)


class AutoSyncSupportTests(unittest.TestCase):
    """Automatic sync exists on Windows, Linux and macOS (D7, D14), nowhere else."""

    def test_supported_systems(self) -> None:
        """Windows, Linux and macOS have automatic sync; another system does not."""
        expected = {"win32": True, "linux": True, "darwin": True, "freebsd14": False}
        for platform, supported in expected.items():
            with mock.patch("aulari.scheduler.sys.platform", platform):
                self.assertEqual(scheduler.auto_sync_supported(), supported, platform)


if __name__ == "__main__":
    unittest.main()
