"""Tests for the macOS automatic sync (launchd user agent) with a fake launchctl.

Ported from pull request #10 by wilantr0.

sys.platform is faked, the agents folder is a temporary one and the session
domain is fixed, so these tests never touch the real launchd and also run on
Windows and Linux.
"""

import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aulari import scheduler
from aulari.app import CampusApp
from aulari.messages import error_message
from aulari.texts import text

PROGRAM = "/Applications/Aulari.app/Contents/MacOS/Aulari"
DOMAIN = "gui/501"
TARGET = f"{DOMAIN}/{scheduler.LAUNCH_AGENT_LABEL}"
NOT_LOADED = 113  # what 'launchctl print' returns for an unknown service


class FakeLaunchctl:
    """Records launchctl calls; the agent is loaded between bootstrap and bootout."""

    def __init__(self, fail: bool = False) -> None:
        """Start with no agent loaded."""
        self.calls = []
        self.loaded = False
        self.fail = fail

    def __call__(self, arguments: list[str]) -> subprocess.CompletedProcess:
        """Pretend to run launchctl."""
        self.calls.append(arguments[1:])
        code = 5 if self.fail else 0
        if arguments[1] == "bootstrap":
            self.loaded = not self.fail
        elif arguments[1] == "bootout":
            self.loaded = False
        elif arguments[1] == "print":
            code = 0 if self.loaded else NOT_LOADED
        return subprocess.CompletedProcess(arguments, code, "", "Bootstrap failed" if code else "")


class MacSchedulerTestCase(unittest.TestCase):
    """Fake macOS, a packaged app in /Applications and a temporary agents folder."""

    def setUp(self) -> None:
        """Start the patches and create the temporary folder."""
        self.folder = tempfile.TemporaryDirectory()
        self.agents = Path(self.folder.name) / "LaunchAgents"
        self.agent_file = self.agents / f"{scheduler.LAUNCH_AGENT_LABEL}.plist"
        patches = [
            mock.patch("sys.platform", "darwin"),
            mock.patch("sys.executable", PROGRAM),
            mock.patch.object(sys, "frozen", True, create=True),
            mock.patch.object(scheduler, "launch_agent_dir", return_value=self.agents),
            mock.patch.object(scheduler, "launch_domain", return_value=DOMAIN),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def tearDown(self) -> None:
        """Delete the temporary folder."""
        self.folder.cleanup()

    def agent(self) -> dict:
        """Return the agent file written by enable()."""
        with self.agent_file.open("rb") as agent_file:
            result = plistlib.load(agent_file)
        return result


class LaunchAgentTests(MacSchedulerTestCase):
    """The agent that replaces the Windows task on macOS (D7)."""

    def test_agent_runs_at_login_and_fixed_hours(self) -> None:
        """Every 6 hours means 00:00, 06:00, 12:00 and 18:00, plus once at login."""
        agent = plistlib.loads(scheduler.launch_agent_plist(6, [PROGRAM, "--background"]))
        self.assertEqual(agent["Label"], scheduler.LAUNCH_AGENT_LABEL)
        self.assertEqual(agent["ProgramArguments"], [PROGRAM, "--background"])
        self.assertTrue(agent["RunAtLoad"])
        self.assertEqual(
            agent["StartCalendarInterval"],
            [{"Hour": hour, "Minute": 0} for hour in (0, 6, 12, 18)],
        )
        self.assertEqual(agent["LimitLoadToSessionType"], "Aqua")
        daily = plistlib.loads(scheduler.launch_agent_plist(24, [PROGRAM]))
        self.assertEqual(daily["StartCalendarInterval"], [{"Hour": 0, "Minute": 0}])
        with self.assertRaises(ValueError):
            scheduler.launch_agent_plist(1, [PROGRAM])

    def test_enable_change_and_disable(self) -> None:
        """enable() writes and loads the agent, replaces it on a change; disable() removes it."""
        runner = FakeLaunchctl()
        scheduler.enable(12, runner)
        self.assertEqual(self.agent()["ProgramArguments"], [PROGRAM, "--background"])
        self.assertEqual(
            runner.calls, [["print", TARGET], ["bootstrap", DOMAIN, str(self.agent_file)]]
        )
        self.assertTrue(scheduler.is_enabled(runner))
        runner.calls.clear()
        scheduler.enable(6, runner)  # another interval: the loaded agent is replaced
        self.assertEqual(len(self.agent()["StartCalendarInterval"]), 4)
        self.assertEqual(
            runner.calls,
            [["print", TARGET], ["bootout", TARGET], ["bootstrap", DOMAIN, str(self.agent_file)]],
        )
        runner.calls.clear()
        scheduler.disable(runner)
        self.assertEqual(runner.calls, [["print", TARGET], ["bootout", TARGET]])
        self.assertFalse(self.agent_file.exists())
        self.assertFalse(scheduler.is_enabled(runner))
        runner.calls.clear()
        scheduler.disable(runner)  # nothing left: only the check runs
        self.assertEqual(runner.calls, [["print", TARGET]])

    def test_temporary_places_are_refused(self) -> None:
        """From the disk image or App Translocation nothing is written or loaded."""
        places = [
            "/Volumes/Aulari/Aulari.app/Contents/MacOS/Aulari",
            "/private/var/folders/ab/T/AppTranslocation/0A1B/d/Aulari.app/Contents/MacOS/Aulari",
        ]
        for place in places:
            runner = FakeLaunchctl()
            with mock.patch("sys.executable", place), self.assertRaises(scheduler.AppLocationError):
                scheduler.enable(24, runner)
            self.assertEqual(runner.calls, [])
            self.assertFalse(self.agent_file.exists())

    def test_failure_is_reported(self) -> None:
        """A failing launchctl raises SchedulerError with its message."""
        with self.assertRaises(scheduler.SchedulerError) as context:
            scheduler.enable(24, FakeLaunchctl(fail=True))
        self.assertIn("Bootstrap failed", str(context.exception))

    def test_location_error_has_its_own_text(self) -> None:
        """The user is told to move the app to Applications, not just that it failed."""
        error = scheduler.AppLocationError("temporary place")
        self.assertEqual(error_message(error), text("error_app_location"))
        self.assertEqual(error_message(scheduler.SchedulerError("x")), text("error_scheduler"))


class AgentFollowsTheAppTests(MacSchedulerTestCase):
    """CampusApp.refresh_auto_sync() on macOS, as on Windows and Linux."""

    def test_agent_follows_the_program(self) -> None:
        """A moved app or a missing agent creates the agent again; otherwise nothing runs."""
        runner = FakeLaunchctl()
        app = CampusApp(Path(self.folder.name) / "app")
        app.set_auto_sync(24, runner)
        app.settings.auto_sync_program = "/Users/student/Desktop/Aulari.app/Contents/MacOS/Aulari"
        self.assertTrue(app.refresh_auto_sync(runner))  # moved to Applications
        self.assertEqual(self.agent()["ProgramArguments"][0], PROGRAM)
        self.assertFalse(app.refresh_auto_sync(runner))  # up to date
        runner.loaded = False  # turned off in System Settings, or the file deleted
        self.assertTrue(app.refresh_auto_sync(runner))
        self.assertTrue(runner.loaded)


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("plutil"), "plutil is macOS only")
class PlistValidityTests(unittest.TestCase):
    """The real plutil accepts the agent file (read only, nothing is loaded)."""

    def test_plutil_accepts_the_agent(self) -> None:
        """plutil -lint says the generated file is a valid property list."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "agent.plist"
            path.write_bytes(scheduler.launch_agent_plist(12, [PROGRAM, "--background"]))
            result = subprocess.run(
                ["plutil", "-lint", str(path)], capture_output=True, text=True, check=False
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
