"""Tests for the Linux parts (decided on 2026-12-02), runnable on any system.

sys.platform is faked as 'linux' and the XDG folders point to a temporary
folder. xdg-mime and systemctl are replaced by fake runners that only record
the commands, so no test changes the real default browser handler or the
user's systemd units.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aulari import scheduler, xdg
from aulari.__main__ import restore_library_path
from aulari.ui import url_handler
from aulari.ui.main import default_app_dir, private_app_dir

PROGRAM = "/opt/Aulari/Aulari"
OTHER_DESKTOP = "moodle-desktop.desktop"


class LinuxTestCase(unittest.TestCase):
    """Fake Linux, a packaged program at PROGRAM and XDG folders in a temp folder."""

    def setUp(self) -> None:
        """Start the patches and create the temporary folders."""
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.app_dir = self.root / "app"
        environment = {
            "XDG_DATA_HOME": str(self.root / "data"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
        }
        patches = [
            mock.patch("sys.platform", "linux"),
            mock.patch("sys.executable", PROGRAM),
            mock.patch.object(sys, "frozen", True, create=True),
            mock.patch.dict(os.environ, environment),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def tearDown(self) -> None:
        """Delete the temporary folders."""
        self.folder.cleanup()


class XdgTests(LinuxTestCase):
    """xdg_home() and the folders built on it."""

    def test_variables_and_defaults(self) -> None:
        """An absolute value is used; an unset or relative one falls back to the home folder."""
        self.assertEqual(xdg.data_home(), self.root / "data")
        self.assertEqual(xdg.config_home(), self.root / "config")
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": "relative/path"}):
            self.assertEqual(xdg.data_home(), Path.home() / ".local/share")
        os.environ.pop("XDG_CONFIG_HOME")
        self.assertEqual(xdg.config_home(), Path.home() / ".config")

    def test_app_dir(self) -> None:
        """The data folder is $XDG_DATA_HOME/aulari, created private (0700) if new."""
        self.assertEqual(default_app_dir(), self.root / "data" / "aulari")
        folder = private_app_dir()
        self.assertTrue(folder.is_dir())
        if os.name == "posix":  # Windows has no Unix permissions
            self.assertEqual(folder.stat().st_mode & 0o777, 0o700)


class FakeXdgMime:
    """Records xdg-mime calls and keeps the default handler of moodlemobile://."""

    def __init__(self, default: str = "", fail: bool = False) -> None:
        """Start with that default handler ('' for none)."""
        self.default = default
        self.fail = fail
        self.calls = []

    def __call__(self, arguments: list[str]) -> subprocess.CompletedProcess:
        """Pretend to run xdg-mime query default / xdg-mime default."""
        self.calls.append(arguments)
        output = ""
        code = 1 if self.fail else 0
        if not self.fail and arguments[1] == "query":
            output = self.default + "\n" if self.default else ""
        elif not self.fail and arguments[1] == "default":
            self.default = arguments[2]
        return subprocess.CompletedProcess(arguments, code, output, "denied" if code else "")


class UrlHandlerLinuxTests(LinuxTestCase):
    """register()/unregister() with a .desktop file and a fake xdg-mime."""

    def test_register_and_restore(self) -> None:
        """The previous handler is backed up, replaced and given back afterwards."""
        runner = FakeXdgMime(OTHER_DESKTOP)
        url_handler.register(self.app_dir, runner=runner)
        desktop = url_handler.desktop_path()
        self.assertEqual(desktop, self.root / "data" / "applications" / "aulari-login.desktop")
        content = desktop.read_text(encoding="utf-8")
        self.assertIn(f'Exec="{PROGRAM}" "--login-callback" %u\n', content)
        self.assertIn("MimeType=x-scheme-handler/moodlemobile;\n", content)
        self.assertIn("NoDisplay=true\n", content)
        self.assertEqual(runner.default, url_handler.DESKTOP_NAME)
        # The "Open with" dialog of GNOME only offers programs in mimeinfo.cache.
        update = [url_handler.UPDATE_DATABASE, str(desktop.parent)]
        self.assertEqual(runner.calls.count(update), 1)
        url_handler.unregister(self.app_dir, runner=runner)
        self.assertEqual(runner.default, OTHER_DESKTOP)
        self.assertFalse(desktop.exists())
        self.assertEqual(runner.calls.count(update), 2)
        self.assertFalse((self.app_dir / url_handler.BACKUP_NAME).exists())

    def test_without_previous_handler(self) -> None:
        """With no previous handler nothing is backed up and the default is left as is."""
        runner = FakeXdgMime()
        url_handler.register(self.app_dir, runner=runner)
        self.assertFalse((self.app_dir / url_handler.BACKUP_NAME).exists())
        url_handler.unregister(self.app_dir, runner=runner)
        self.assertFalse(url_handler.desktop_path().exists())
        self.assertEqual(sum(1 for call in runner.calls if call[1] == "default"), 1)

    def test_other_program_took_the_scheme(self) -> None:
        """If another program became the handler meanwhile, it is not touched."""
        runner = FakeXdgMime(OTHER_DESKTOP)
        url_handler.register(self.app_dir, runner=runner)
        runner.default = "newer-app.desktop"
        url_handler.unregister(self.app_dir, runner=runner)
        self.assertEqual(runner.default, "newer-app.desktop")
        self.assertFalse(url_handler.desktop_path().exists())

    def test_nothing_to_clean(self) -> None:
        """Without our .desktop file, unregister() (run at every start) calls nothing."""
        runner = FakeXdgMime(OTHER_DESKTOP)
        url_handler.unregister(self.app_dir, runner=runner)
        self.assertEqual(runner.calls, [])

    def test_unsafe_path_and_failure(self) -> None:
        """A path that needs escaping, or a failing xdg-mime, raises OSError."""
        with mock.patch("sys.executable", "/home/a$b/Aulari"), self.assertRaises(OSError):
            url_handler.register(self.app_dir, runner=FakeXdgMime())
        self.assertFalse(url_handler.desktop_path().exists())
        with self.assertRaises(OSError):
            url_handler.register(self.app_dir, runner=FakeXdgMime(fail=True))

    def test_exec_quoting(self) -> None:
        """Spaces are fine inside the quotes; the development command runs the package."""
        self.assertEqual(
            url_handler.desktop_exec(["/home/a b/python", "-m"]), '"/home/a b/python" "-m" %u'
        )
        with mock.patch.object(sys, "frozen", False):
            self.assertEqual(
                url_handler.linux_handler_arguments(),
                [PROGRAM, "-m", "aulari", url_handler.CALLBACK_FLAG],
            )


class FakeSystemctl:
    """Records 'systemctl --user' calls; the timer is enabled between enable and disable."""

    def __init__(self, fail: bool = False) -> None:
        """Start with no timer."""
        self.calls = []
        self.enabled = False
        self.fail = fail

    def __call__(self, arguments: list[str]) -> subprocess.CompletedProcess:
        """Pretend to run systemctl."""
        self.calls.append(arguments[2:])
        code = 1 if self.fail else 0
        if arguments[2] == "enable":
            self.enabled = not self.fail
        elif arguments[2] == "disable":
            self.enabled = False
        elif arguments[2] == "is-enabled":
            code = 0 if self.enabled else 1
        return subprocess.CompletedProcess(arguments, code, "", "Failed" if code else "")


class SystemdTimerTests(LinuxTestCase):
    """The systemd user timer that replaces the Windows task on Linux (D7)."""

    def test_timer_hours(self) -> None:
        """The timer fires after logging in and at fixed hours; other intervals are refused."""
        self.assertIn("OnCalendar=*-*-* 00,06,12,18:00:00\n", scheduler.timer_unit(6))
        self.assertIn("OnCalendar=*-*-* 00,12:00:00\n", scheduler.timer_unit(12))
        timer = scheduler.timer_unit(24)
        self.assertIn("OnCalendar=*-*-* 00:00:00\n", timer)
        self.assertIn("OnStartupSec=2min\n", timer)
        self.assertIn("Persistent=true\n", timer)
        with self.assertRaises(ValueError):
            scheduler.timer_unit(1)

    def test_service(self) -> None:
        """The service runs the background mode; a path systemd would interpret is refused."""
        service = scheduler.service_unit(PROGRAM, scheduler.BACKGROUND_FLAG)
        self.assertIn(f'ExecStart="{PROGRAM}" --background\n', service)
        self.assertIn("Type=oneshot\n", service)
        with self.assertRaises(scheduler.SchedulerError):
            scheduler.service_unit("/home/100%/Aulari", scheduler.BACKGROUND_FLAG)

    def test_enable_and_disable(self) -> None:
        """enable() writes both units and starts the timer; disable() removes everything."""
        runner = FakeSystemctl()
        scheduler.enable(12, runner)
        folder = self.root / "config" / "systemd" / "user"
        self.assertIn("00,12:00:00", (folder / "aulari-sync.timer").read_text(encoding="utf-8"))
        self.assertTrue((folder / "aulari-sync.service").is_file())
        self.assertEqual(
            runner.calls,
            [["daemon-reload"], ["enable", "aulari-sync.timer"], ["restart", "aulari-sync.timer"]],
        )
        self.assertTrue(scheduler.is_enabled(runner))
        runner.calls.clear()
        scheduler.disable(runner)
        self.assertEqual(
            runner.calls, [["disable", "--now", "aulari-sync.timer"], ["daemon-reload"]]
        )
        self.assertFalse((folder / "aulari-sync.timer").exists())
        self.assertFalse((folder / "aulari-sync.service").exists())
        self.assertFalse(scheduler.is_enabled(runner))
        runner.calls.clear()
        scheduler.disable(runner)  # nothing left: nothing to run
        self.assertEqual(runner.calls, [])

    def test_failure_is_reported(self) -> None:
        """A failing systemctl raises SchedulerError with its message."""
        with self.assertRaises(scheduler.SchedulerError) as context:
            scheduler.enable(24, FakeSystemctl(fail=True))
        self.assertIn("Failed", str(context.exception))


class LibraryPathTests(unittest.TestCase):
    """restore_library_path() in the packaged Linux app."""

    def test_restore(self) -> None:
        """The original LD_LIBRARY_PATH comes back, or none if there was none."""
        bundled = {"LD_LIBRARY_PATH": "/opt/Aulari/_internal", "LD_LIBRARY_PATH_ORIG": "/usr/lib/x"}
        with (
            mock.patch("sys.platform", "linux"),
            mock.patch.object(sys, "frozen", True, create=True),
            mock.patch.dict(os.environ, bundled),
        ):
            restore_library_path()
            self.assertEqual(os.environ["LD_LIBRARY_PATH"], "/usr/lib/x")
            self.assertNotIn("LD_LIBRARY_PATH_ORIG", os.environ)
            os.environ["LD_LIBRARY_PATH"] = "/opt/Aulari/_internal"
            restore_library_path()
            self.assertNotIn("LD_LIBRARY_PATH", os.environ)

    def test_development_run_untouched(self) -> None:
        """Run from source, the environment is left alone."""
        with (
            mock.patch("sys.platform", "linux"),
            mock.patch.object(sys, "frozen", False, create=True),
            mock.patch.dict(os.environ, {"LD_LIBRARY_PATH": "/custom"}),
        ):
            restore_library_path()
            self.assertEqual(os.environ["LD_LIBRARY_PATH"], "/custom")


if __name__ == "__main__":
    unittest.main()
