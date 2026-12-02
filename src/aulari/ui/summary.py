"""Build the user-facing texts of a sync result (no tkinter, so it is testable)."""

from collections.abc import Callable

from aulari.app import CourseChoice, Deadline, SiteRows, SiteSyncResult, SyncResult
from aulari.background import BackgroundOutcome
from aulari.extras import Announcement, CourseGrade, GradeItem, SubmissionRow
from aulari.log_filter import redact
from aulari.organizer import site_label, to_local_time
from aulari.sync import Progress
from aulari.texts import text
from aulari.ui.messages import error_message

MAX_ERRORS_SHOWN = 5
NEWLINE = "\n"


def course_label(choice: CourseChoice) -> str:
    """Return the text next to a course checkbox, marking new courses (RF3)."""
    result = choice.fullname
    if choice.is_new:
        result = f"{result}  {text('course_new_tag')}"
    return result


def progress_text(report: Progress) -> str:
    """Return the progress line: 'SO: 3 de 34 — Tema 1.pdf'."""
    course = report.course_folder.rsplit("/", 1)[-1]
    result = text(
        "sync_progress",
        course=course,
        done=report.done + 1,
        total=report.total,
        filename=report.filename,
    )
    return result


def deadline_rows(deadlines: list[Deadline]) -> list[tuple[str, ...]]:
    """Return the upcoming dates table rows: course, event, 'lun 09/11 23:59' (RF15)."""
    weekdays = text("weekdays").split(",")
    result = []
    for deadline in deadlines:
        moment = to_local_time(deadline.timestart)
        when = f"{weekdays[moment.weekday()]} {moment.strftime('%d/%m %H:%M')}"
        result.append((deadline.course_alias or "—", deadline.name, when))
    return result


def deadline_order(deadline: Deadline) -> tuple[int, str]:
    """Sort key of an upcoming date: when, then name."""
    result = (deadline.timestart, deadline.name)
    return result


def submission_order(row: SubmissionRow) -> tuple[int, str]:
    """Sort key of a submission: due date (no date last), then name."""
    result = (row.duedate or 2**62, row.name)
    return result


def summary_text(result: SyncResult) -> str:
    """Return the multi-line summary shown after a sync (RF10)."""
    summary = result.summary
    lines = []
    if summary.invalid_token:
        lines.append(text("error_invalid_token"))
    if summary.cancelled:
        lines.append(text("summary_cancelled"))
    lines.append(text("summary_new", count=summary.new))
    lines.append(text("summary_new_versions", count=summary.new_versions))
    if summary.adopted:
        lines.append(text("summary_adopted", count=summary.adopted))
    lines.append(text("summary_unchanged", count=summary.unchanged))
    if summary.restored:
        lines.append(text("summary_restored", count=summary.restored))
    if summary.missing_locally:
        lines.append(text("summary_missing", count=summary.missing_locally))
    if summary.removed_in_moodle:
        lines.append(text("summary_removed", count=summary.removed_in_moodle))
    lines.append(text("summary_errors", count=len(summary.errors)))
    for message in summary.errors[:MAX_ERRORS_SHOWN]:
        lines.append(f"  • {message}")
    if len(summary.errors) > MAX_ERRORS_SHOWN:
        lines.append(text("summary_more_errors", count=len(summary.errors) - MAX_ERRORS_SHOWN))
    lines.extend(_after_sync_lines(result))
    result_text = redact("\n".join(lines))
    return result_text


def sync_all_text(results: list[SiteSyncResult]) -> str:
    """Return the summary of 'sync all': one block per academic year."""
    blocks = []
    for item in results:
        label = site_label(item.site_url)
        if item.result is not None:
            body = summary_text(item.result)
        elif item.skipped_key:
            body = text(item.skipped_key)
        else:
            body = error_message(item.error)
        blocks.append(f"{text('site_header', site=label)}\n{body}")
    result = redact("\n\n".join(blocks))
    return result


def _after_sync_lines(result: SyncResult) -> list[str]:
    """Return the lines about announcements, Novedades.txt and the calendar."""
    lines = []
    if result.announcements:
        lines.append(text("summary_announcements", count=len(result.announcements)))
    elif result.announcements_error:
        lines.append(text("announcements_error", error=result.announcements_error))
    if result.news_path is not None:
        lines.append(text("summary_news", path=result.news_path))
    if result.calendar_path is not None:
        lines.append(text("calendar_done", count=result.calendar_events, path=result.calendar_path))
    elif result.calendar_error:
        lines.append(text("calendar_error", error=result.calendar_error))
    return lines


def _date(timestamp: int) -> str:
    """Return 'dd/mm/yyyy hh:mm' in Madrid time, or a dash for no date."""
    result = "—"
    if timestamp:
        result = to_local_time(timestamp).strftime("%d/%m/%Y %H:%M")
    return result


def announcement_rows(announcements: list[Announcement]) -> tuple[list[tuple[str, ...]], list[str]]:
    """Return (table rows, messages) for the announcements window (RF16)."""
    rows = [(_date(item.time), item.course_alias, item.subject) for item in announcements]
    messages = [item.message for item in announcements]
    result = (rows, messages)
    return result


def site_rows(
    items: list[SiteRows],
    to_rows: Callable[[list], list[tuple[str, ...]]],
    order: Callable[[object], tuple] | None = None,
) -> tuple[list[tuple[str, ...]], list[tuple[str, object]], str]:
    """Merge what by_site() returned into one table.

    Returns (rows with the site label first, the (site URL, item) of each
    row in the same order, notes on skipped or failed sites). order, if
    given, sorts the items of every site together (by date).
    """
    sources = []
    notes = []
    for item in items:
        sources.extend([(item.site_url, row) for row in item.rows])
        label = site_label(item.site_url)
        if item.skipped_key:
            notes.append(f"{label}: {text(item.skipped_key)}")
        elif item.error is not None:
            notes.append(f"{label}: {error_message(item.error)}")
    if order is not None:
        sources.sort(key=lambda source: order(source[1]))
    rows = [(site_label(url), *to_rows([row])[0]) for url, row in sources]
    result = (rows, sources, redact(NEWLINE.join(notes)))
    return result


def submission_rows(rows: list[SubmissionRow]) -> list[tuple[str, ...]]:
    """Return the submissions table rows (RF17)."""
    statuses = {
        "submitted": text("status_submitted"),
        "new": text("status_new"),
        "draft": text("status_draft"),
        "error": text("status_error"),
    }
    result = [
        (
            row.course_alias,
            row.name,
            _date(row.duedate),
            statuses.get(row.status, row.status),
            row.grade,
            text("yes") if row.has_comments else "",
        )
        for row in rows
    ]
    return result


def grade_rows(grades: list[CourseGrade]) -> list[tuple[str, ...]]:
    """Return the course grades table rows (RF18)."""
    result = [(grade.course_name, grade.grade) for grade in grades]
    return result


def item_rows(items: list[GradeItem]) -> list[tuple[str, ...]]:
    """Return the grade items table rows (RF18)."""
    result = [(item.name, item.grade, item.grade_range, item.percentage) for item in items]
    return result


def notice_text(outcome: BackgroundOutcome) -> str:
    """Return the message of the background notice (D7)."""
    parts = []
    if outcome.new_files:
        parts.append(text("notice_new_files", count=outcome.new_files))
    if outcome.new_versions:
        parts.append(text("notice_new_versions", count=outcome.new_versions))
    if outcome.announcements:
        parts.append(text("notice_announcements", count=outcome.announcements))
    lines = [text("notice_title")]
    if parts:
        lines.append(", ".join(parts) + ".")
    for site_url in outcome.expired_sites:
        label = site_label(site_url)
        lines.append(text("notice_session_expired", site=label))
    result = redact(NEWLINE.join(lines))
    return result
