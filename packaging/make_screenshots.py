"""Take the screenshots of the README from the real window, with an invented campus.

The window is Aulari's own, but it is given a stand-in for CampusApp
(DemoApp) whose courses, deadlines, grades and announcements are made up
here, so the pictures hold no real data and nothing goes to any server.
The part each picture explains is framed in the gold of the interface.
The moodlemobile:// handler is replaced, so the system is not touched.

Run it from the project folder with the dev environment active:

    python packaging/make_screenshots.py

It writes docs/screenshots/en/*.png and docs/screenshots/es/*.png.
"""

import time
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from aulari import calendar_export
from aulari.app import (
    STATE_DONE,
    STATE_LATE,
    CalendarData,
    CalendarEntry,
    CourseChoice,
    Deadline,
    NewsItem,
    SyncResult,
)
from aulari.config import Settings
from aulari.extras import (
    STATUS_QUIZ,
    AnnouncementRow,
    CourseGrade,
    GradeItem,
    SubmissionRow,
    row_due,
)
from aulari.qt import run, theme
from aulari.qt.dialogs import SyncSummaryDialog
from aulari.qt.main_window import MainWindow
from aulari.qt.organize_dialog import OrganizeCoursesDialog
from aulari.qt.pages.grades_page import GradeItemsDialog
from aulari.qt.sidebar import SECTION_KEYS
from aulari.sync import ChangedFile, SyncSummary
from aulari.texts import set_language

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "screenshots"
LANGUAGES = ("en", "es")
WINDOW_WIDTH = 1100
WINDOW_HEIGHT = 760
SETTLE_SECONDS = 1.0  # time for the worker thread to load a page
GOLD = "#C9A227"
FRAME_WIDTH = 4
FRAME_MARGIN = 6
FRAME_RADIUS = 8
DIM_ALPHA = 70  # how much the window behind a dialog is darkened (0-255)
DIALOG_BORDER = "#8A8A8A"
DEMO_SITE = "https://campus.example.edu/2026-27"
DEMO_DESTINATION = r"C:\Users\Student\Documents\Campus"
LEGEND_TOP_MARGIN = 4  # pixels above the legend's first swatch
OTHER_SPACE_ID = 5  # 'Coordinació del Grau', proposed as another space

# The moodlemobile:// handler lives in the user's registry or desktop files.
URL_HANDLER_PATCHES = [
    mock.patch("aulari.qt.main_window.url_handler"),
    mock.patch("aulari.qt.login.login_screen.url_handler"),
]


def at(base: datetime, days: int, hour: int) -> int:
    """Return the Unix time of base plus days, at hour o'clock."""
    moment = (base + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
    result = int(moment.timestamp())
    return result


class DemoApp:
    """Stand-in for CampusApp with an invented campus (what the window reads)."""

    def __init__(self) -> None:
        """Fill the made-up courses, files, events, assignments and grades."""
        now = datetime.now().astimezone()
        self.now = now
        self.logged_in = False
        self.app_dir = ROOT / "build" / "screenshots-app"
        self.settings = Settings()
        self.settings.site_url = DEMO_SITE
        self.settings.destination = DEMO_DESTINATION
        self.settings.selected_courses = [1, 2, 3]
        self.settings.known_courses = [1, 2, 3, 4, 5]
        self.settings.classified_courses = [1, 2, 3, 4, 5]
        self.settings.other_spaces = [5]
        self.settings.auto_sync_hours = 0
        self.courses = [
            CourseChoice(1, "Àlgebra Lineal [MO10001]", False, True, "AL", "MO10001"),
            CourseChoice(2, "Càlcul [MO10002]", False, True, "Càlcul", "MO10002"),
            CourseChoice(3, "Fonaments d'Informàtica [MO10003]", False, True, "FI", "MO10003"),
            CourseChoice(4, "Física [MO10004]", False, False, "", "MO10004"),
            CourseChoice(5, "Coordinació del Grau", False, False, "", "", other_space=True),
        ]
        self.news = [
            NewsItem(
                "AL", "03 - Matrius", "Tema 3.pdf", False, now - timedelta(hours=2), None, False
            ),
            NewsItem(
                "AL",
                "03 - Matrius",
                "Problemes 3.pdf",
                False,
                now - timedelta(hours=2),
                None,
                False,
            ),
            NewsItem(
                "FI",
                "02 - Pràctiques",
                "Enunciat P2.pdf",
                False,
                now - timedelta(hours=2),
                None,
                False,
            ),
            NewsItem(
                "Càlcul",
                "01 - Límits",
                "Apunts (2026-11-02).pdf",
                True,
                now - timedelta(days=1),
                None,
                True,
            ),
            NewsItem(
                "FI",
                "01 - Introducció",
                "Guia docent.pdf",
                False,
                now - timedelta(days=9),
                None,
                True,
            ),
        ]
        self.rows = [
            AnnouncementRow(1, "FI", "Canvi d'aula de la pràctica 2", at(now, -1, 9), DEMO_SITE),
            AnnouncementRow(2, "AL", "Data del primer parcial", at(now, -3, 12), DEMO_SITE),
            AnnouncementRow(
                3, "Càlcul", "Benvinguts a l'assignatura", at(now, -20, 10), DEMO_SITE, read=True
            ),
        ]
        self.entries = [
            CalendarEntry(
                at(now, 2, 23), "FI", "Lliurament P2", calendar_export.KIND_SUBMISSION, DEMO_SITE
            ),
            CalendarEntry(
                at(now, 2, 10), "AL", "Qüestionari 3", calendar_export.KIND_QUIZ, DEMO_SITE
            ),
            CalendarEntry(
                at(now, 6, 23),
                "Càlcul",
                "Entrega problemes 2",
                calendar_export.KIND_SUBMISSION,
                DEMO_SITE,
            ),
            CalendarEntry(
                at(now, 9, 9), "AL", "Primer parcial", calendar_export.KIND_OTHER, DEMO_SITE
            ),
            CalendarEntry(
                at(now, -5, 23),
                "FI",
                "Lliurament P1",
                calendar_export.KIND_SUBMISSION,
                DEMO_SITE,
                state=STATE_DONE,
            ),
            CalendarEntry(
                at(now, -3, 20),
                "AL",
                "Qüestionari 2",
                calendar_export.KIND_QUIZ,
                DEMO_SITE,
                state=STATE_LATE,
            ),
        ]
        self.tasks = [
            SubmissionRow("FI", "Lliurament P2", at(now, 2, 23), "new", "—", False, 12),
            SubmissionRow("Càlcul", "Entrega problemes 2", at(now, 6, 23), "new", "—", False, 22),
            SubmissionRow("AL", "Exercicis tema 3", at(now, 13, 23), "draft", "—", False, 13),
            SubmissionRow(
                "AL", "Qüestionari 2", at(now, -3, 20), STATUS_QUIZ, "—", False, quiz_id=32
            ),
            SubmissionRow(
                "AL", "Qüestionari 3", at(now, 2, 10), STATUS_QUIZ, "—", False, quiz_id=33
            ),
            SubmissionRow("FI", "Lliurament P1", at(now, -5, 23), "submitted", "8,50", True, 11),
            SubmissionRow(
                "Càlcul", "Entrega problemes 1", at(now, -12, 23), "submitted", "7,00", False, 21
            ),
        ]
        self.grades = [
            CourseGrade(1, "Àlgebra Lineal", "7,80"),
            CourseGrade(2, "Càlcul", "7,00"),
            CourseGrade(3, "Fonaments d'Informàtica", "8,50"),
        ]
        self.items = [
            GradeItem("Lliurament P1", "8,50", "0–10", "85,00 %"),
            GradeItem("Qüestionari 1", "9,00", "0–10", "90,00 %"),
            GradeItem("Lliurament P2", "-", "0–10", "-"),
            GradeItem("", "8,70", "0–10", "87,00 %", is_course_total=True),
        ]

    # Session and campuses.
    def is_logged_in(self) -> bool:
        """Return whether the demo shows the main area."""
        return self.logged_in

    def site_has_session(self, _site_url: str) -> bool:
        """There is one campus, with a session once logged in."""
        return self.logged_in

    def previous_site(self) -> None:
        """There is no other campus to go back to."""
        return None

    def sites(self) -> list[str]:
        """Return the one campus of the demo."""
        return [DEMO_SITE]

    def calendar_sites(self) -> list[str]:
        """No other campus is shown in the calendar."""
        return []

    def year_folder(self) -> str:
        """Return the folder of the academic year."""
        return "2026-27"

    def course_folder(self, _choice: object) -> None:
        """Folders are never opened in the demo."""
        return None

    # Data of the pages.
    def list_courses(self) -> list[CourseChoice]:
        """Return the courses."""
        return list(self.courses)

    def upcoming_deadlines(self, _courses: list) -> list[Deadline]:
        """Return the events of the coming days."""
        upcoming = [entry for entry in self.entries if entry.timestart > self.now.timestamp()]
        deadlines = [
            Deadline(entry.timestart, entry.course_alias, entry.name) for entry in upcoming
        ]
        result = sorted(deadlines, key=deadline_time)
        return result

    def recent_news(self) -> list[NewsItem]:
        """Return the downloaded files."""
        return list(self.news)

    def news_file(self) -> None:
        """There is no Novedades.txt."""
        return None

    def announcements(self, _courses: list) -> list[AnnouncementRow]:
        """Return the announcements."""
        return list(self.rows)

    def submissions(self, _courses: list) -> list[SubmissionRow]:
        """Return the assignments and quizzes by due date, as the app does."""
        return sorted(self.tasks, key=row_due)

    def calendar_of_sites(self, _courses: list) -> CalendarData:
        """Return the calendar events."""
        return CalendarData(list(self.entries), [])

    def course_grades(self, _courses: list) -> list[CourseGrade]:
        """Return the overall grades."""
        return list(self.grades)

    def grade_items(self, _course_id: int) -> list[GradeItem]:
        """Return the grade report of a course."""
        return list(self.items)


def deadline_time(deadline: Deadline) -> int:
    """Return the sort key of a deadline: its time."""
    return deadline.timestart


def settle(seconds: float = SETTLE_SECONDS) -> None:
    """Let Qt deliver the results of the worker thread for a while."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.02)


def frame_of(widget: QWidget, top: QWidget) -> QRect:
    """Return the rectangle of widget in the coordinates of top."""
    origin = widget.mapTo(top, QPoint(0, 0))
    result = QRect(origin, widget.size())
    return result


def layout_frame(layout: object, top: QWidget) -> QRect:
    """Return the rectangle around the widgets of a layout (not its stretch)."""
    result = QRect()
    for index in range(layout.count()):
        widget = layout.itemAt(index).widget()
        if widget is not None:
            result = result.united(frame_of(widget, top))
    return result


def table_rows_frame(table: object, top: QWidget) -> QRect:
    """Return the rectangle of a table's header and filled rows, not its empty part."""
    height = table.horizontalHeader().height() + 2 * table.frameWidth()
    for row in range(table.rowCount()):
        height = height + table.rowHeight(row)
    result = QRect(table.mapTo(top, QPoint(0, 0)), QSize(table.width(), height))
    return result


def list_rows_frame(list_widget: object, top: QWidget) -> QRect:
    """Return the rectangle of a list widget's filled rows, as wide as the list."""
    rows = QRect()
    for row in range(list_widget.count()):
        rows = rows.united(list_widget.visualItemRect(list_widget.item(row)))
    origin = list_widget.viewport().mapTo(top, QPoint(0, rows.top()))
    result = QRect(origin, QSize(list_widget.viewport().width(), rows.height()))
    return result


def draw_frames(pixmap: QPixmap, frames: list[QRect]) -> None:
    """Frame each rectangle of pixmap in the gold of the interface."""
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(GOLD))
    pen.setWidth(FRAME_WIDTH)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for frame in frames:
        grown = frame.adjusted(-FRAME_MARGIN, -FRAME_MARGIN, FRAME_MARGIN, FRAME_MARGIN)
        painter.drawRoundedRect(grown, FRAME_RADIUS, FRAME_RADIUS)
    painter.end()


def save(pixmap: QPixmap, path: Path) -> None:
    """Save a screenshot as a PNG."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pixmap.save(str(path), "PNG")
    print(f"Wrote {path.relative_to(ROOT)}")


def save_with_frames(top: QWidget, frames: list[QRect], path: Path) -> None:
    """Grab top, frame each rectangle in gold and save it."""
    pixmap = top.grab()
    draw_frames(pixmap, frames)
    save(pixmap, path)


def save_dialog_over(
    window: QWidget, dialog: QWidget, frames: list[QRect], path: Path, window_frames: list[QRect]
) -> None:
    """Save the window, dimmed, with the dialog in its middle.

    frames are in dialog coordinates; window_frames, in window coordinates,
    show what opened the dialog.
    """
    background = window.grab()
    draw_frames(background, window_frames)
    picture = dialog.grab()
    draw_frames(picture, frames)
    corner = QPoint(
        (window.width() - dialog.width()) // 2, (window.height() - dialog.height()) // 2
    )
    painter = QPainter(background)
    painter.fillRect(QRect(QPoint(0, 0), window.size()), QColor(0, 0, 0, DIM_ALPHA))
    painter.drawPixmap(corner, picture)
    painter.setPen(QPen(QColor(DIALOG_BORDER)))
    painter.drawRect(QRect(corner, dialog.size()).adjusted(-1, -1, 0, 0))
    painter.end()
    save(background, path)


def show_section(window: MainWindow, key: str) -> None:
    """Select a section of the sidebar and wait for its page to load."""
    window.sidebar.sections.setCurrentRow(SECTION_KEYS.index(key))
    settle()


def take_login(window: MainWindow, folder: Path) -> None:
    """Step 1 of the login: the campus address and 'Continue'."""
    window.show_login()
    window.login.address.setText("campus.example.edu/2026-27")
    settle(0.3)
    frames = [
        frame_of(window.login.address, window),
        frame_of(window.login.continue_button, window),
    ]
    save_with_frames(window, frames, folder / "login.png")


def take_courses(window: MainWindow, folder: Path) -> None:
    """Courses: the checkboxes of the subjects and 'Sync'."""
    window.show_main()
    settle()
    page = window.courses_page
    frames = [layout_frame(page.rows_layout, window), frame_of(page.sync_button, window)]
    save_with_frames(window, frames, folder / "courses.png")


def take_calendar(window: MainWindow, app: DemoApp, folder: Path) -> None:
    """Calendar: a chosen day and its events in full."""
    show_section(window, "nav_calendar")
    page = window.calendar_page
    chosen = (app.now + timedelta(days=2)).date()
    page._choose_day(chosen)  # noqa: SLF001 - the demo clicks a day
    settle(0.3)
    # The done and missed labels, and the legend that explains them.
    colors = theme.colors_for(dark=False)
    coloured = [
        frame_of(chip, window)
        for chip in page.chips
        if colors["done"] in chip.styleSheet() or colors["late"] in chip.styleSheet()
    ]
    legend = frame_of(page.state_swatches["done"], window).united(
        frame_of(page.state_swatches["late"], window)
    )
    legend.setLeft(frame_of(page.filter_boxes[calendar_export.KIND_OTHER], window).left())
    legend.setTop(legend.top() - LEGEND_TOP_MARGIN)
    save_with_frames(window, [*coloured, legend], folder / "calendar.png")


def take_submissions(window: MainWindow, folder: Path) -> None:
    """Submissions: the pending ones with their deadline."""
    show_section(window, "nav_submissions")
    page = window.submissions_page
    frames = [table_rows_frame(page.table, window)]
    save_with_frames(window, frames, folder / "submissions.png")


def take_grades(window: MainWindow, app: DemoApp, folder: Path) -> None:
    """Grades: the report of one course, opened with 'See detail'."""
    show_section(window, "nav_grades")
    dialog = GradeItemsDialog(app.grades[2].course_name, app.items, DEMO_SITE, window)
    dialog.show()
    settle(0.3)
    page = window.grades_page
    button = page.table.cellWidget(2, page.table.columnCount() - 1)
    frames = [table_rows_frame(dialog.table, dialog)]
    save_dialog_over(window, dialog, frames, folder / "grades.png", [frame_of(button, window)])
    dialog.close()


def take_summary(window: MainWindow, folder: Path) -> None:
    """The summary after a sync, over the Courses page where it starts."""
    show_section(window, "nav_courses")
    summary = SyncSummary(new=3, new_versions=1, unchanged=86)
    summary.changes = [
        ChangedFile("2026-27/AL/03 - Matrius/Tema 3.pdf", False),
        ChangedFile("2026-27/AL/03 - Matrius/Problemes 3.pdf", False),
        ChangedFile("2026-27/FI/02 - Pràctiques/Enunciat P2.pdf", False),
        ChangedFile("2026-27/Càlcul/01 - Límits/Apunts (2026-11-02).pdf", True),
    ]
    dialog = SyncSummaryDialog(SyncResult(summary), window)
    dialog.show()
    settle(0.3)
    frames = [list_rows_frame(dialog.changes, dialog)]
    save_dialog_over(window, dialog, frames, folder / "summary.png", [])
    dialog.close()


def take_login_browser(window: MainWindow, folder: Path) -> None:
    """Step 2 of the login: 'Log in with the browser'."""
    window.login._show_step2(needs_password=False)  # noqa: SLF001 - the demo skips step 1
    settle(0.3)
    save_with_frames(
        window, [frame_of(window.login.browser_button, window)], folder / "login-browser.png"
    )


def take_organize(window: MainWindow, app: DemoApp, folder: Path) -> None:
    """The first connection: which courses are other spaces."""
    dialog = OrganizeCoursesDialog(
        list(app.courses),
        accept_key="organize_continue",
        reject_key="organize_later",
        title_key="organize_first_title",
        parent=window,
    )
    dialog.show()
    settle(0.3)
    frames = [frame_of(dialog.other_buttons[OTHER_SPACE_ID], dialog)]
    save_dialog_over(window, dialog, frames, folder / "organize.png", [])
    dialog.close()


def take_news(window: MainWindow, folder: Path) -> None:
    """News: what the last syncs downloaded, with the new files marked."""
    show_section(window, "nav_news")
    page = window.news_page
    frames = [frame_of(page.tree, window), frame_of(page.mark_seen_button, window)]
    save_with_frames(window, frames, folder / "news.png")


def take_announcements(window: MainWindow, folder: Path) -> None:
    """Announcements: the unread ones in bold."""
    show_section(window, "nav_announcements")
    page = window.announcements_page
    save_with_frames(window, [table_rows_frame(page.table, window)], folder / "announcements.png")


def take_settings(window: MainWindow, folder: Path) -> None:
    """Settings: the folders card (destination, year folder, subfolder, spaces)."""
    window.sidebar.bottom.setCurrentRow(0)
    settle()
    folders_card = window.settings_page.destination_value.parentWidget()
    save_with_frames(window, [frame_of(folders_card, window)], folder / "settings.png")


def take_dark(qt_app: QApplication, window: MainWindow, folder: Path) -> None:
    """The Courses page in the dark theme."""
    theme.apply_theme(qt_app, "dark")
    show_section(window, "nav_courses")
    settle()
    save_with_frames(window, [], folder / "dark.png")
    theme.apply_theme(qt_app, "light")
    settle(0.3)


def take_language(qt_app: QApplication, language: str, translators: list) -> None:
    """Take every screenshot in one language."""
    set_language(language)
    run.install_qt_translation(qt_app, translators)
    folder = OUTPUT / language
    app = DemoApp()
    window = MainWindow(app)
    window.resize(WINDOW_WIDTH, WINDOW_HEIGHT)
    window.show()
    settle()
    take_login(window, folder)
    take_login_browser(window, folder)
    app.logged_in = True
    take_courses(window, folder)
    take_organize(window, app, folder)
    take_news(window, folder)
    take_submissions(window, folder)
    take_grades(window, app, folder)
    take_announcements(window, folder)
    take_calendar(window, app, folder)
    take_settings(window, folder)
    take_summary(window, folder)
    take_dark(qt_app, window, folder)
    window.close()
    window.deleteLater()
    settle(0.2)


def main() -> None:
    """Take the screenshots in English and Spanish, light theme."""
    qt_app = QApplication([])
    theme.apply_theme(qt_app, "light")
    translators = []
    for patcher in URL_HANDLER_PATCHES:
        patcher.start()
    for language in LANGUAGES:
        take_language(qt_app, language, translators)
    for patcher in URL_HANDLER_PATCHES:
        patcher.stop()


if __name__ == "__main__":
    main()
