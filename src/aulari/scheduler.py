"""Automatic sync with the system scheduler (decision D7).

Windows: a per-user task runs 'Aulari.exe --background' when the user logs
on to Windows and then every N hours. It is created with schtasks.exe (part
of Windows, no administrator rights) from an XML definition, and deleted
when the user turns automatic sync off.

Linux (decided on 2026-12-02): a systemd user timer and service in
~/.config/systemd/user, managed with 'systemctl --user' (no administrator
rights). The timer fires 2 minutes after logging in and at fixed hours of
the day (Persistent=true runs a time missed while the computer was off or
asleep). background.py skips a run if the last one is too recent.

macOS (D14, ported from pull request #10 by wilantr0): a per-user launchd
agent in ~/Library/LaunchAgents, loaded with 'launchctl bootstrap gui/<uid>'
(no administrator rights). It runs when the user logs in (RunAtLoad) and at
the same fixed hours as on Linux (StartCalendarInterval: a time missed while
the Mac was asleep runs when it wakes up). The program must stay where it
is, so a copy run from the disk image or from a temporary App Translocation
folder is refused.

The command runner is a parameter so tests never touch the real scheduler.
"""

import getpass
import os
import plistlib
import secrets
import subprocess
import sys
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from aulari import xdg

TASK_NAME = r"Aulari\Sync"
BACKGROUND_FLAG = "--background"
ALLOWED_HOURS = (24, 12, 6)  # never more often than every 6 hours (be nice to the server)
LOGON_DELAY = "PT2M"  # wait 2 minutes after logon: network and desktop are ready
TIME_LIMIT = "PT1H"
TIME_LIMIT_SECONDS = 3600  # the same limit for systemd
SCHTASKS = "schtasks"
# Linux
SYSTEMCTL = "systemctl"
UNIT_NAME = "aulari-sync"
TIMER_NAME = f"{UNIT_NAME}.timer"
SERVICE_NAME = f"{UNIT_NAME}.service"
# systemd would read these characters in a command as quotes, escapes,
# %-specifiers or variables; a program path with any of them is refused.
UNSAFE_UNIT_CHARS = frozenset('"\\%$\n')
# macOS
LAUNCHCTL = "launchctl"
# The app's bundle id (aulari.spec, D8) plus ".sync"; also the .plist file name.
LAUNCH_AGENT_LABEL = "io.github.alar89.aulari.sync"
# A program here disappears: the mounted disk image, or the read-only copy
# macOS runs when a downloaded app was not moved (App Translocation).
TEMPORARY_APP_PREFIX = "/Volumes/"
TRANSLOCATION_MARK = "/AppTranslocation/"

Runner = Callable[[list[str]], subprocess.CompletedProcess]


class SchedulerError(Exception):
    """The system scheduler failed; the message has its output (no secrets in it)."""


class AppLocationError(SchedulerError):
    """macOS: the app runs from a place that disappears, so it cannot be scheduled."""


def auto_sync_supported() -> bool:
    """Return True if this system has automatic sync (D7): Windows, Linux and macOS."""
    result = sys.platform in ("win32", "linux", "darwin")
    return result


def run_command(arguments: list[str]) -> subprocess.CompletedProcess:
    """Run a command without a shell and capture its text output."""
    result = subprocess.run(
        arguments, capture_output=True, text=True, check=False, creationflags=_no_window()
    )
    return result


def _no_window() -> int:
    """Return the flag that hides the console window of child processes on Windows."""
    result = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    return result


def background_command() -> tuple[str, str]:
    """Return (program, arguments) that the task runs.

    A packaged executable runs itself; in development pythonw.exe runs the
    package without opening a console window.
    """
    if getattr(sys, "frozen", False):
        result = (sys.executable, BACKGROUND_FLAG)
    else:
        python = Path(sys.executable)
        windowed = python.with_name("pythonw.exe")
        interpreter = windowed if windowed.is_file() else python
        result = (str(interpreter), f"-m aulari {BACKGROUND_FLAG}")
    return result


def app_command() -> list[str]:
    """Return the command that opens the full Aulari window."""
    program, arguments = background_command()
    parts = arguments.split()
    result = [program, *parts[: len(parts) - 1]]
    return result


def current_user() -> str:
    """Return DOMAIN\\user for the task principal (the user running the app)."""
    domain = os.environ.get("USERDOMAIN", "")
    user = getpass.getuser()
    result = f"{domain}\\{user}" if domain else user
    return result


def task_xml(hours: int, program: str, arguments: str, user: str, start: datetime) -> str:
    """Return the Task Scheduler XML: logon trigger plus a repetition every 'hours'.

    Raises: ValueError if hours is not one of ALLOWED_HOURS.
    """
    if hours not in ALLOWED_HOURS:
        raise ValueError(f"Unsupported interval: {hours} hours")
    result = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Aulari: sync course material in the background.</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <UserId>{escape(user)}</UserId>
      <Delay>{LOGON_DELAY}</Delay>
    </LogonTrigger>
    <TimeTrigger>
      <Enabled>true</Enabled>
      <StartBoundary>{start.strftime("%Y-%m-%dT%H:%M:%S")}</StartBoundary>
      <Repetition>
        <Interval>PT{hours}H</Interval>
        <StopAtDurationEnd>false</StopAtDurationEnd>
      </Repetition>
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{escape(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <ExecutionTimeLimit>{TIME_LIMIT}</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(program)}</Command>
      <Arguments>{escape(arguments)}</Arguments>
    </Exec>
  </Actions>
</Task>
"""
    return result


def _check(result: subprocess.CompletedProcess) -> None:
    """Raise if schtasks.exe or systemctl failed.

    Raises: SchedulerError with the program's own message.
    """
    if result.returncode != 0:
        message = (result.stderr or result.stdout or "").strip()
        raise SchedulerError(message or f"{result.args[0]} exit code {result.returncode}")


def enable(hours: int, runner: Runner = run_command, start: datetime | None = None) -> None:
    """Create (or replace) the automatic sync task.

    Raises: ValueError for an unsupported interval; SchedulerError if
    schtasks or systemctl fails (or the program path is unsafe for systemd);
    OSError if a file cannot be written or the command is missing.
    """
    if sys.platform == "linux":
        _enable_systemd(hours, runner)
    elif sys.platform == "darwin":
        _enable_launchd(hours, runner)
    else:
        program, arguments = background_command()
        xml = task_xml(hours, program, arguments, current_user(), start or datetime.now())
        path = Path(tempfile.gettempdir()) / f"aulari-task-{secrets.token_hex(4)}.xml"
        try:
            # schtasks.exe expects the XML file in UTF-16.
            with path.open("w", encoding="utf-16") as xml_file:
                xml_file.write(xml)
            _check(runner([SCHTASKS, "/Create", "/TN", TASK_NAME, "/XML", str(path), "/F"]))
        finally:
            path.unlink(missing_ok=True)


def is_enabled(runner: Runner = run_command) -> bool:
    """Return True if the automatic sync task exists.

    On Linux the timer must be enabled; on macOS the agent must be loaded.

    Raises: OSError if systemctl or launchctl is missing.
    """
    if sys.platform == "linux":
        arguments = [SYSTEMCTL, "--user", "is-enabled", TIMER_NAME]
    elif sys.platform == "darwin":
        arguments = [LAUNCHCTL, "print", launch_agent_target()]
    else:
        arguments = [SCHTASKS, "/Query", "/TN", TASK_NAME]
    result = runner(arguments).returncode == 0
    return result


def disable(runner: Runner = run_command) -> None:
    """Delete the automatic sync task if it exists.

    Raises: SchedulerError if schtasks, systemctl or launchctl fails to
    delete an existing task; OSError if a unit or agent file cannot be deleted.
    """
    if sys.platform == "linux":
        _disable_systemd(runner)
    elif sys.platform == "darwin":
        _disable_launchd(runner)
    elif is_enabled(runner):
        _check(runner([SCHTASKS, "/Delete", "/TN", TASK_NAME, "/F"]))


# --- Linux: systemd user timer -----------------------------------------


def unit_dir() -> Path:
    """Return the folder of the user's own systemd units (~/.config/systemd/user)."""
    result = xdg.config_home() / "systemd" / "user"
    return result


def service_unit(program: str, arguments: str) -> str:
    """Return the service that runs one background sync.

    Raises: SchedulerError if the program path has characters systemd would
    interpret.
    """
    if UNSAFE_UNIT_CHARS & set(program):
        raise SchedulerError("The program path has characters systemd cannot hold")
    result = f"""[Unit]
Description=Aulari: sync course material in the background

[Service]
Type=oneshot
ExecStart="{program}" {arguments}
TimeoutStartSec={TIME_LIMIT_SECONDS}
"""
    return result


def timer_unit(hours: int) -> str:
    """Return the timer: 2 minutes after logging in and every 'hours' hours of the day.

    The hours are fixed (00:00, 06:00, ...) so that Persistent=true can run a
    time missed while the computer was off or asleep. A random delay of up to
    15 minutes spreads the requests to the server.

    Raises: ValueError if hours is not one of ALLOWED_HOURS.
    """
    if hours not in ALLOWED_HOURS:
        raise ValueError(f"Unsupported interval: {hours} hours")
    times = ",".join(f"{hour:02d}" for hour in range(0, 24, hours))
    result = f"""[Unit]
Description=Aulari: automatic sync every {hours} hours

[Timer]
OnStartupSec=2min
OnCalendar=*-*-* {times}:00:00
Persistent=true
RandomizedDelaySec=15min

[Install]
WantedBy=timers.target
"""
    return result


def _systemctl(arguments: list[str], runner: Runner) -> None:
    """Run 'systemctl --user' with arguments.

    Raises: SchedulerError if it fails; OSError if systemctl is missing.
    """
    _check(runner([SYSTEMCTL, "--user", *arguments]))


def _enable_systemd(hours: int, runner: Runner) -> None:
    """Write the service and timer, then enable and (re)start the timer.

    Raises: ValueError, SchedulerError or OSError (see enable()).
    """
    program, arguments = background_command()
    timer = timer_unit(hours)
    service = service_unit(program, arguments)
    folder = unit_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / SERVICE_NAME).open("w", encoding="utf-8") as service_file:
        service_file.write(service)
    with (folder / TIMER_NAME).open("w", encoding="utf-8") as timer_file:
        timer_file.write(timer)
    _systemctl(["daemon-reload"], runner)
    _systemctl(["enable", TIMER_NAME], runner)
    _systemctl(["restart", TIMER_NAME], runner)


def _disable_systemd(runner: Runner) -> None:
    """Stop and disable the timer, then delete both units (if they exist).

    Raises: SchedulerError if systemctl fails; OSError if a file cannot be deleted.
    """
    folder = unit_dir()
    if (folder / TIMER_NAME).is_file():
        _systemctl(["disable", "--now", TIMER_NAME], runner)
        (folder / TIMER_NAME).unlink()
        (folder / SERVICE_NAME).unlink(missing_ok=True)
        _systemctl(["daemon-reload"], runner)


# --- macOS: launchd user agent -----------------------------------------


def launch_agent_dir() -> Path:
    """Return the folder of the user's own launchd agents (~/Library/LaunchAgents)."""
    result = Path.home() / "Library" / "LaunchAgents"
    return result


def launch_agent_path() -> Path:
    """Return the agent file (its name is the label, as launchd expects)."""
    result = launch_agent_dir() / f"{LAUNCH_AGENT_LABEL}.plist"
    return result


def launch_domain() -> str:
    """Return the launchd domain of the logged-in user's session (gui/<uid>)."""
    result = f"gui/{os.getuid()}"
    return result


def launch_agent_target() -> str:
    """Return the service target of the agent (gui/<uid>/<label>)."""
    result = f"{launch_domain()}/{LAUNCH_AGENT_LABEL}"
    return result


def check_app_location(program: str) -> None:
    """Refuse a program that runs from the disk image or an App Translocation folder.

    Raises: AppLocationError if the program would disappear after this run.
    """
    if program.startswith(TEMPORARY_APP_PREFIX) or TRANSLOCATION_MARK in program:
        raise AppLocationError(f"The app runs from a temporary place: {program}")


def launch_agent_plist(hours: int, program_arguments: list[str]) -> bytes:
    """Return the agent: when the user logs in and every 'hours' hours of the day.

    The hours are fixed (00:00, 06:00, ...), as on Linux; launchd runs a time
    missed while the Mac was asleep when it wakes up. RunAtLoad covers the
    times missed while it was off. The arguments are a list, so the program
    path needs no quoting.

    Raises: ValueError if hours is not one of ALLOWED_HOURS.
    """
    if hours not in ALLOWED_HOURS:
        raise ValueError(f"Unsupported interval: {hours} hours")
    times = [{"Hour": hour, "Minute": 0} for hour in range(0, 24, hours)]
    agent = {
        "Label": LAUNCH_AGENT_LABEL,
        "ProgramArguments": program_arguments,
        "RunAtLoad": True,
        "StartCalendarInterval": times,
        # Only in the desktop session, where the notice window can be shown.
        "LimitLoadToSessionType": "Aqua",
        # Lower priority: the sync never competes with what the user is doing.
        "ProcessType": "Background",
    }
    result = plistlib.dumps(agent)
    return result


def _launchctl(arguments: list[str], runner: Runner) -> None:
    """Run launchctl with arguments.

    Raises: SchedulerError if it fails; OSError if launchctl is missing.
    """
    _check(runner([LAUNCHCTL, *arguments]))


def _enable_launchd(hours: int, runner: Runner) -> None:
    """Write the agent and load it, replacing a loaded older one.

    Raises: ValueError, SchedulerError (AppLocationError for a temporary
    place) or OSError (see enable()).
    """
    program, arguments = background_command()
    check_app_location(program)
    content = launch_agent_plist(hours, [program, *arguments.split()])
    if is_enabled(runner):
        _launchctl(["bootout", launch_agent_target()], runner)
    folder = launch_agent_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with launch_agent_path().open("wb") as agent_file:
        agent_file.write(content)
    _launchctl(["bootstrap", launch_domain(), str(launch_agent_path())], runner)


def _disable_launchd(runner: Runner) -> None:
    """Unload the agent if it is loaded, then delete its file (if it exists).

    Raises: SchedulerError if launchctl fails; OSError if the file cannot be deleted.
    """
    if is_enabled(runner):
        _launchctl(["bootout", launch_agent_target()], runner)
    launch_agent_path().unlink(missing_ok=True)
