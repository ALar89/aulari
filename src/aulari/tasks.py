"""What both interfaces need to run tasks in a worker thread (no interface code).

The Tkinter worker (ui/worker.py) and the Qt worker (qt/worker.py) catch the
same errors and log unexpected ones the same way.
"""

import json
import logging
import threading

import keyring.errors
import requests

from aulari.app import AppError
from aulari.moodle_client import MoodleError
from aulari.registry import RegistryError
from aulari.sync import NotOwnerError, SyncLockedError

# Errors a task may raise on purpose; anything else is a bug and is logged.
EXPECTED_ERRORS = (
    AppError,
    MoodleError,
    NotOwnerError,
    SyncLockedError,
    RegistryError,
    requests.RequestException,
    keyring.errors.KeyringError,
    json.JSONDecodeError,
    OSError,
    ValueError,
)

logger = logging.getLogger(__name__)


class UnexpectedError(Exception):
    """The task stopped with an error nobody expected (details are in the log)."""


def log_thread_exceptions() -> None:
    """Send uncaught exceptions of worker threads to the (redacted) log."""

    def hook(args: threading.ExceptHookArgs) -> None:
        """Log the exception with its traceback through the logging filters."""
        logger.error(
            "Unexpected error in a background task",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )

    threading.excepthook = hook
