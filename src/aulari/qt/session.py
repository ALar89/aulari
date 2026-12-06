"""What the pages of the main window share: the course list, the sync and the errors.

Every network or disk task goes through the worker's queue, so the pages
can ask for their data on their own. The results come back as signals in
the main thread. An expired session is reported once, for the window to
show the login.
"""

import dataclasses
import functools
import threading

from PySide6.QtCore import QObject, Signal

from aulari.app import AppError, CampusApp, CourseChoice
from aulari.messages import error_message
from aulari.moodle_client import InvalidTokenError
from aulari.qt.worker import Worker


def is_expired(error: Exception) -> bool:
    """Return True if the error means that the stored session no longer works."""
    result = isinstance(error, InvalidTokenError) or (
        isinstance(error, AppError) and error.key == "error_invalid_token"
    )
    return result


class Session(QObject):
    """The active campus as the pages see it."""

    courses_changed = Signal(object)  # list[CourseChoice]
    message = Signal(str)  # text for the status bar
    expired = Signal()
    sync_started = Signal()
    sync_progress = Signal(object)  # sync.Progress
    sync_finished = Signal(object)  # SyncResult, or list[SiteSyncResult] for every year
    sync_failed = Signal(object)  # the exception
    sync_ended = Signal()  # after any of the two above
    marks_changed = Signal(object)  # submissions or quizzes marked or unmarked as done

    def __init__(self, app: CampusApp, worker: Worker, parent: QObject | None = None) -> None:
        """Start with no courses loaded."""
        super().__init__(parent)
        self.app = app
        self.worker = worker
        self.choices: list[CourseChoice] = []
        self.syncing = False
        self._cancel = threading.Event()

    # --- tasks ---------------------------------------------------------

    def run(
        self,
        task: object,
        on_done: object,
        on_error: object = None,
        on_progress: object = None,
    ) -> None:
        """Queue a task; errors go to on_error, or to the status bar by default."""
        handler = on_error if on_error is not None else self.fail
        self.worker.enqueue(task, on_done, handler, on_progress)

    def fail(self, error: Exception) -> None:
        """Main thread: show an error; an expired session asks for the login again."""
        self.message.emit(error_message(error))
        if is_expired(error):
            self.expired.emit()

    # --- courses -------------------------------------------------------

    def load_courses(self) -> None:
        """Fetch the course list of the active campus."""
        self.run(self.app.list_courses, self._courses_loaded)

    def _courses_loaded(self, choices: object) -> None:
        """Main thread: keep the courses and tell the pages."""
        self.choices = list(choices)
        self.courses_changed.emit(self.choices)

    def classify(self, other_spaces: list[int], subjects: list[int]) -> None:
        """Save which courses are other spaces and which are subjects (D13), then tell the pages."""
        task = functools.partial(self.app.classify_courses, other_spaces, subjects)
        done = functools.partial(self._classified, set(other_spaces), set(subjects))
        self.run(task, done)

    def _classified(self, other_spaces: set[int], subjects: set[int], _value: object) -> None:
        """Main thread: change the kind of the courses without asking Moodle again."""
        updated = []
        for choice in self.choices:
            kept = choice
            if choice.course_id in other_spaces:
                kept = dataclasses.replace(choice, other_space=True)
            elif choice.course_id in subjects:
                kept = dataclasses.replace(choice, other_space=False)
            updated.append(kept)
        self.choices = updated
        self.courses_changed.emit(self.choices)

    def selected(self) -> list[CourseChoice]:
        """Return the courses ticked for syncing."""
        chosen = set(self.app.settings.selected_courses)
        result = [choice for choice in self.choices if choice.course_id in chosen]
        return result

    # --- sync ----------------------------------------------------------

    def start_sync(self, restore_missing: bool = False) -> None:
        """Sync the selected courses; restore_missing downloads deleted files again (RF8)."""
        task = functools.partial(
            self.app.run_sync,
            self.choices,
            self.worker.report,
            self._new_cancel(),
            restore_missing,
        )
        self._start(task)

    def start_sync_all(self) -> None:
        """Sync every saved academic year, one after another."""
        task = functools.partial(self.app.run_sync_all, self.worker.report, self._new_cancel())
        self._start(task)

    def cancel_sync(self) -> None:
        """Ask the sync to stop after the current file."""
        self._cancel.set()

    def _new_cancel(self) -> threading.Event:
        """Return a fresh cancel flag for a new sync."""
        self._cancel = threading.Event()
        return self._cancel

    def _start(self, task: object) -> None:
        """Queue a sync task and tell the pages it has started."""
        self.syncing = True
        self.sync_started.emit()
        self.run(task, self._sync_done, self._sync_error, self.sync_progress.emit)

    def _sync_done(self, result: object) -> None:
        """Main thread: the sync ended; reload the courses (new folders appear)."""
        self.syncing = False
        self.sync_finished.emit(result)
        self.sync_ended.emit()
        self.load_courses()

    def _sync_error(self, error: Exception) -> None:
        """Main thread: the sync stopped with an error."""
        self.syncing = False
        self.sync_failed.emit(error)
        self.sync_ended.emit()
