"""Run slow tasks (network, disk) in a thread and hand results back to Qt.

Qt widgets may only be touched from the main thread (CLAUDE.md section 3).
The worker thread emits signals; because the Worker object belongs to the
main thread, Qt queues each emission and runs the connected method there.
The interface is the same as the Tkinter worker (ui/worker.py).
"""

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from aulari.tasks import EXPECTED_ERRORS, UnexpectedError


class Worker(QObject):
    """Runs one task at a time in a background thread."""

    _done = Signal(object)
    _failed = Signal(object)
    _progress = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        """Connect the thread signals to the methods that call the callbacks."""
        super().__init__(parent)
        self._busy = False
        self._on_done = None
        self._on_error = None
        self._on_progress = None
        self._done.connect(self._deliver_done)
        self._failed.connect(self._deliver_error)
        self._progress.connect(self._deliver_progress)

    def is_busy(self) -> bool:
        """Return True from start() until the task's outcome reaches the main thread."""
        result = self._busy
        return result

    def report(self, value: object) -> None:
        """Send a progress value from the task thread to the main thread."""
        self._progress.emit(value)

    def _run_task(self, task: Callable[[], object]) -> None:
        """Body of the worker thread: run the task and emit its outcome.

        An unexpected exception still reaches threading.excepthook, which logs
        it (tasks.log_thread_exceptions); the main thread gets UnexpectedError.
        """
        finished = False
        try:
            value = task()
            finished = True
            self._done.emit(value)
        except EXPECTED_ERRORS as error:
            finished = True
            self._failed.emit(error)
        finally:
            if not finished:
                self._failed.emit(UnexpectedError())

    def start(
        self,
        task: Callable[[], object],
        on_done: Callable[[object], None],
        on_error: Callable[[Exception], None],
        on_progress: Callable[[object], None] | None = None,
    ) -> None:
        """Run task in a thread; the callbacks run later in the main thread.

        Raises: RuntimeError if another task is still running.
        """
        if self.is_busy():
            raise RuntimeError("A task is already running")
        self._on_done = on_done
        self._on_error = on_error
        self._on_progress = on_progress
        self._busy = True
        thread = threading.Thread(target=self._run_task, args=(task,), daemon=True)
        thread.start()

    def _deliver_done(self, value: object) -> None:
        """Main thread: hand the result to the task's callback (it may start another task)."""
        self._busy = False
        self._on_done(value)

    def _deliver_error(self, error: Exception) -> None:
        """Main thread: hand the error to the task's callback (it may start another task)."""
        self._busy = False
        self._on_error(error)

    def _deliver_progress(self, value: object) -> None:
        """Main thread: hand a progress value to the task's callback, if it has one."""
        if self._on_progress is not None:
            self._on_progress(value)
