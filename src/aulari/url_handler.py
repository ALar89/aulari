"""Register this app as the handler of moodlemobile:// links, only while logging in.

e-aules always redirects the browser login to moodlemobile://token=...
(design.md section 10), so the system must know which program opens that
scheme. The registration is written for the current user only (no
administrator rights), any previous handler (for example the official
Moodle app) is backed up and restored, and everything is removed as soon as
the login finishes.

Windows: a key in HKCU\\Software\\Classes. The base key path is a parameter
so tests can use a harmless test key.

Linux (decided on 2026-12-02): a hidden menu entry
~/.local/share/applications/aulari-login.desktop, made the default for
x-scheme-handler/moodlemobile with xdg-mime (part of xdg-utils), and listed
with update-desktop-database: the "Open with" dialog of GNOME, which Chrome
and Firefox use, only offers listed programs (seen on Ubuntu, 2026-12-03).
The command runner is a parameter so tests never change the real default.
"""

import json
import logging
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from aulari import scheduler, xdg

if sys.platform == "win32":
    import winreg

logger = logging.getLogger(__name__)

SCHEME = "moodlemobile"
CLASSES_PATH = r"Software\Classes"
CALLBACK_FLAG = "--login-callback"
BACKUP_NAME = "url_handler_backup.json"
HANDLER_NAME = "URL:Aulari login"
URL_PROTOCOL_VALUE = "URL Protocol"
COMMAND_SUBKEY = r"shell\open\command"
# Linux
DESKTOP_NAME = "aulari-login.desktop"
MIME_TYPE = f"x-scheme-handler/{SCHEME}"
XDG_MIME = "xdg-mime"
UPDATE_DATABASE = "update-desktop-database"
# Characters that would need escaping in the Exec line of a .desktop file.
# A program path with any of them is refused (the manual login still works).
UNSAFE_EXEC_CHARS = frozenset('"`$\\%\n')


@dataclass(frozen=True)
class Handler:
    """What is registered for the scheme: description, URL Protocol flag, command."""

    name: str
    url_protocol: bool
    command: str


def _require_windows() -> None:
    """Raise if not on Windows.

    Raises: OSError on other systems.
    """
    if sys.platform != "win32":
        raise OSError("URL scheme registration is only implemented for Windows")


def handler_command() -> str:
    """Return the command Windows runs for a moodlemobile:// link.

    A packaged executable runs itself; in development pythonw.exe runs the
    package without opening a console window.
    """
    if getattr(sys, "frozen", False):
        result = f'"{sys.executable}" {CALLBACK_FLAG} "%1"'
    else:
        python = Path(sys.executable)
        windowed = python.with_name("pythonw.exe")
        interpreter = windowed if windowed.is_file() else python
        result = f'"{interpreter}" -m aulari {CALLBACK_FLAG} "%1"'
    return result


def is_ours(handler: Handler | None) -> bool:
    """Return True if the registered handler is this app."""
    result = handler is not None and CALLBACK_FLAG in handler.command
    return result


def _scheme_path(base_path: str) -> str:
    """Return the registry path of the scheme key under base_path."""
    result = f"{base_path}\\{SCHEME}"
    return result


def _read_default(key: object) -> str:
    """Return the default value of an open key, or '' if it has none."""
    result = ""
    count = winreg.QueryInfoKey(key)[1]
    index = 0
    while index < count:
        name, value, _ = winreg.EnumValue(key, index)
        if name == "":
            result = str(value)
        index = index + 1
    return result


def _has_value(key: object, value_name: str) -> bool:
    """Return True if an open key has a value with that name."""
    found = False
    count = winreg.QueryInfoKey(key)[1]
    index = 0
    while index < count and not found:
        found = winreg.EnumValue(key, index)[0] == value_name
        index = index + 1
    return found


def _key_exists(path: str) -> bool:
    """Return True if HKCU\\path exists (without raising for a missing key)."""
    parent, _, child = path.rpartition("\\")
    exists = False
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, parent) as parent_key:
        count = winreg.QueryInfoKey(parent_key)[0]
        index = 0
        while index < count and not exists:
            exists = winreg.EnumKey(parent_key, index).lower() == child.lower()
            index = index + 1
    return exists


def read_handler(base_path: str = CLASSES_PATH) -> Handler | None:
    """Return the current handler of moodlemobile://, or None if there is none.

    Raises: OSError (not Windows, or registry errors).
    """
    _require_windows()
    result = None
    path = _scheme_path(base_path)
    if _key_exists(path):
        command = ""
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            name = _read_default(key)
            url_protocol = _has_value(key, URL_PROTOCOL_VALUE)
        command_path = f"{path}\\{COMMAND_SUBKEY}"
        if _key_exists(command_path):
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, command_path) as key:
                command = _read_default(key)
        result = Handler(name, url_protocol, command)
    return result


def _write_handler(path: str, handler: Handler) -> None:
    """Write a handler at HKCU\\path."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, handler.name)
        if handler.url_protocol:
            winreg.SetValueEx(key, URL_PROTOCOL_VALUE, 0, winreg.REG_SZ, "")
    if handler.command:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{path}\\{COMMAND_SUBKEY}") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, handler.command)


def _delete_tree(path: str) -> None:
    """Delete HKCU\\path and all its subkeys (recursive; base case: no subkeys)."""
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
        children = [winreg.EnumKey(key, index) for index in range(winreg.QueryInfoKey(key)[0])]
    for child in children:
        _delete_tree(f"{path}\\{child}")
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)


def register(
    app_dir: Path, base_path: str = CLASSES_PATH, runner: scheduler.Runner = scheduler.run_command
) -> None:
    """Make this app the handler of moodlemobile://, backing up any other handler.

    Raises: OSError (not Windows or Linux, registry, xdg-mime or file errors).
    """
    if sys.platform == "linux":
        _register_linux(app_dir, runner)
    else:
        _require_windows()
        current = read_handler(base_path)
        if current is not None and not is_ours(current):
            app_dir.mkdir(parents=True, exist_ok=True)
            with (app_dir / BACKUP_NAME).open("w", encoding="utf-8") as backup_file:
                json.dump(asdict(current), backup_file)
        if current is not None:
            _delete_tree(_scheme_path(base_path))
        _write_handler(_scheme_path(base_path), Handler(HANDLER_NAME, True, handler_command()))


def unregister(
    app_dir: Path, base_path: str = CLASSES_PATH, runner: scheduler.Runner = scheduler.run_command
) -> None:
    """Remove this app's handler and restore the previous one, if any.

    Does nothing if the current handler belongs to another program.

    Raises: OSError (not Windows or Linux, registry, xdg-mime or file
    errors); json.JSONDecodeError if the backup file is corrupt.
    """
    if sys.platform == "linux":
        _unregister_linux(app_dir, runner)
    else:
        _require_windows()
        backup_path = app_dir / BACKUP_NAME
        if is_ours(read_handler(base_path)):
            _delete_tree(_scheme_path(base_path))
            if backup_path.is_file():
                with backup_path.open(encoding="utf-8") as backup_file:
                    previous = Handler(**json.load(backup_file))
                _write_handler(_scheme_path(base_path), previous)
        backup_path.unlink(missing_ok=True)


# --- Linux -------------------------------------------------------------


def linux_handler_arguments() -> list[str]:
    """Return the program and arguments the browser runs, before the URL."""
    if getattr(sys, "frozen", False):
        result = [sys.executable, CALLBACK_FLAG]
    else:
        result = [sys.executable, "-m", "aulari", CALLBACK_FLAG]
    return result


def desktop_exec(arguments: list[str]) -> str:
    """Return the Exec value of a .desktop file: each argument quoted, then %u (the URL).

    Raises: OSError if an argument has a character that would need escaping.
    """
    for argument in arguments:
        if UNSAFE_EXEC_CHARS & set(argument):
            raise OSError("The program path has characters a .desktop file cannot hold")
    quoted = [f'"{argument}"' for argument in arguments]
    result = " ".join([*quoted, "%u"])
    return result


def desktop_entry(exec_value: str) -> str:
    """Return the hidden menu entry that opens moodlemobile:// links with Aulari."""
    result = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Aulari\n"
        f"Exec={exec_value}\n"
        "Terminal=false\n"
        "NoDisplay=true\n"
        f"MimeType={MIME_TYPE};\n"
    )
    return result


def desktop_path() -> Path:
    """Return where the menu entry is written (~/.local/share/applications)."""
    result = xdg.data_home() / "applications" / DESKTOP_NAME
    return result


def _xdg_mime(arguments: list[str], runner: scheduler.Runner) -> str:
    """Run xdg-mime and return its output.

    Raises: OSError if xdg-mime is missing or fails.
    """
    completed = runner([XDG_MIME, *arguments])
    if completed.returncode != 0:
        message = (completed.stderr or completed.stdout or "").strip()
        raise OSError(message or f"xdg-mime exit code {completed.returncode}")
    result = completed.stdout.strip()
    return result


def _update_database(runner: scheduler.Runner) -> None:
    """List the menu entries of ~/.local/share/applications by link type (mimeinfo.cache).

    A failure is only logged: the default set with xdg-mime still works in
    browsers that do not use the "Open with" dialog.
    """
    try:
        completed = runner([UPDATE_DATABASE, str(desktop_path().parent)])
        if completed.returncode != 0:
            logger.warning("update-desktop-database failed: %s", completed.stderr.strip())
    except OSError as error:
        logger.warning("update-desktop-database not available: %s", error)


def _register_linux(app_dir: Path, runner: scheduler.Runner) -> None:
    """Write the menu entry and make it the default for moodlemobile://.

    Raises: OSError (unsafe program path, xdg-mime or file errors).
    """
    entry = desktop_entry(desktop_exec(linux_handler_arguments()))
    current = _xdg_mime(["query", "default", MIME_TYPE], runner)
    if current and current != DESKTOP_NAME:
        app_dir.mkdir(parents=True, exist_ok=True)
        with (app_dir / BACKUP_NAME).open("w", encoding="utf-8") as backup_file:
            json.dump({"desktop": current}, backup_file)
    path = desktop_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as desktop_file:
        desktop_file.write(entry)
    _update_database(runner)
    _xdg_mime(["default", DESKTOP_NAME, MIME_TYPE], runner)


def _unregister_linux(app_dir: Path, runner: scheduler.Runner) -> None:
    """Delete the menu entry and give moodlemobile:// back to the previous program.

    Without a previous program the default keeps naming the deleted entry,
    which the desktop ignores. If another program took the scheme meanwhile,
    it is left alone.

    Raises: OSError (xdg-mime or file errors); json.JSONDecodeError if the
    backup file is corrupt.
    """
    path = desktop_path()
    backup_path = app_dir / BACKUP_NAME
    if path.is_file():
        ours = _xdg_mime(["query", "default", MIME_TYPE], runner) == DESKTOP_NAME
        if ours and backup_path.is_file():
            with backup_path.open(encoding="utf-8") as backup_file:
                previous = str(json.load(backup_file).get("desktop", ""))
            if previous:
                _xdg_mime(["default", previous, MIME_TYPE], runner)
        path.unlink()
        _update_database(runner)
    backup_path.unlink(missing_ok=True)
