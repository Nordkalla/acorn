"""Pocket Acorn as a macOS login service.

One place that knows how Pocket Acorn runs under launchd, shared by
the menu bar controller, the installer, Acorn and launch-pocket-mac.sh.
It controls the existing Pocket Acorn process; it is not a second
capture service.

Two user-level LaunchAgents (no sudo), in ~/Library/LaunchAgents:

    com.nordkalla.acorn.pocket    Pocket Acorn itself. RunAtLoad
                                  follows "Launch at Login"; KeepAlive
                                  restarts it only after a crash.
    com.nordkalla.acorn.menubar   The menu bar controller. Always
                                  starts at login; quitting it is
                                  respected until the next login.

Stopping always asks Pocket to quit through its control socket, so it
exits gracefully with status 0: pending captures stay in pocket_inbox/
and launchd does not restart it. Only if Pocket does not answer is it
sent SIGTERM (also handled gracefully), and finally SIGKILL. Neither
counts as a crash, so neither triggers a restart.

    python acorn_pocket_service.py status
    python acorn_pocket_service.py start | stop | restart
    python acorn_pocket_service.py login on|off
    python acorn_pocket_service.py install [--no-login]
    python acorn_pocket_service.py uninstall

Uninstall removes the LaunchAgents only. Notes, tasks, captures,
settings and logs are never deleted.
"""

import argparse
import os
import plistlib
import re
import subprocess
import sys
import time
from pathlib import Path

import acorn_pocket_platform as platform_services


ROOT = Path(__file__).resolve().parent
MENUBAR_SCRIPT = ROOT / "acorn_pocket_menubar.py"

RUNNING = "Running"
STOPPED = "Stopped"
STARTING = "Starting"
ERROR = "Error"

# Terminations someone asked for; anything else is a crash.
DELIBERATE_SIGNALS = ("Terminated", "Killed", "Hangup", "Interrupt")


def domain():
    return f"gui/{os.getuid()}"


def target(label):
    return f"{domain()}/{label}"


def launchctl(*args, timeout=15):
    try:
        return subprocess.run(
            ["/bin/launchctl", *args], capture_output=True, text=True,
            timeout=timeout
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(args, 1, "", str(exc))


# ------------------------------------------------------------- launchd


def parse_job(text):
    """The few fields of `launchctl print` that status needs."""

    info = {"state": None, "pid": None, "exit": None, "signal": None}

    # Only the job's own top-level lines, not nested endpoints.
    for line in text.splitlines():
        if not line.startswith("\t") or line.startswith("\t\t"):
            continue

        key, _, value = line.strip().partition(" = ")

        if key == "state":
            info["state"] = value
        elif key == "pid" and value.isdigit():
            info["pid"] = int(value)
        elif key == "last exit code":
            match = re.match(r"-?\d+", value)
            info["exit"] = int(match.group()) if match else None
        elif key == "last terminating signal":
            info["signal"] = value

    return info


def job(label):
    """launchd's view of a job, or None if it is not loaded."""

    result = launchctl("print", target(label))

    if result.returncode != 0:
        return None

    return parse_job(result.stdout)


def agent_path(label):
    return platform_services.launch_agents_dir() / f"{label}.plist"


def bootstrap(label):
    path = agent_path(label)

    if job(label) is not None:
        return True, ""

    if not path.exists():
        return False, f"{path.name} is not installed."

    result = launchctl("bootstrap", domain(), str(path))

    # A concurrent bootstrap may have won; that is fine too.
    if result.returncode != 0 and job(label) is None:
        return False, (result.stderr or result.stdout).strip()

    return True, ""


def bootout(label):
    if job(label) is None:
        return True

    launchctl("bootout", target(label), timeout=30)

    for _ in range(50):
        if job(label) is None:
            return True
        time.sleep(0.1)

    return False


# -------------------------------------------------------------- status


def classify(responsive, info):
    """(status, detail) from Pocket's answer and launchd's view."""

    if responsive:
        return RUNNING, ""

    if info and info.get("pid"):
        return STARTING, ""

    if info:
        signal_name = info.get("signal")

        if signal_name and not signal_name.startswith(DELIBERATE_SIGNALS):
            return ERROR, f"Pocket Acorn stopped unexpectedly ({signal_name})."

        if info.get("exit") not in (None, 0):
            return ERROR, (
                f"Pocket Acorn exited with status {info['exit']}. "
                "See View Logs."
            )

    return STOPPED, ""


def status():
    import acorn_pocket

    responsive = acorn_pocket.is_responsive(300)
    info = None if responsive else job(platform_services.POCKET_LABEL)
    return classify(responsive, info)


def responsive():
    import acorn_pocket

    return acorn_pocket.is_responsive(300)


def reachable():
    """Anything holding Pocket's socket, even if it is busy."""

    import acorn_pocket

    return acorn_pocket.send_command("ping", timeout=250)


def pocket_pid():
    info = job(platform_services.POCKET_LABEL)
    return info["pid"] if info else None


# ------------------------------------------------------------- control


def wait_for(condition, seconds, interval=0.1):
    deadline = time.monotonic() + seconds

    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(interval)

    return condition()


def start(wait=10):
    """Start Pocket Acorn, through launchd when its agent is installed.

    Returns True when running (or already running), None when started
    but not answering yet (wait=0, or still starting), and False on
    failure.
    """

    if responsive():
        return True

    label = platform_services.POCKET_LABEL

    if sys.platform == "darwin" and agent_path(label).exists():
        ok, message = bootstrap(label)

        if not ok:
            print("Pocket Acorn:", message, file=sys.stderr)
            return False

        # Without -k: a running instance is left alone.
        result = launchctl("kickstart", target(label))

        if result.returncode != 0:
            print("Pocket Acorn:", result.stderr.strip(), file=sys.stderr)
            return False
    else:
        start_unmanaged()

    if not wait:
        return None

    return True if wait_for(responsive, wait, 0.2) else None


def start_unmanaged():
    """Fallback without a LaunchAgent: a detached background process."""

    logs = platform_services.log_dir()
    logs.mkdir(parents=True, exist_ok=True)
    command = platform_services.pocket_command()

    with open(logs / "pocket.log", "ab") as log:
        subprocess.Popen(
            command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log,
            stderr=log, start_new_session=True, close_fds=True
        )


def request_stop():
    """Ask Pocket to quit gracefully. Returns at once."""

    import acorn_pocket

    if acorn_pocket.send_command("quit", timeout=500):
        return True

    # No control channel (still starting, or wedged): SIGTERM, which
    # Pocket also handles gracefully, with exit status 0.
    if pocket_pid():
        launchctl("kill", "SIGTERM", target(platform_services.POCKET_LABEL))
        return True

    return False


def stopped():
    return not reachable() and not pocket_pid()


def force_stop():
    """Last resort for a Pocket that ignores quit and SIGTERM.

    SIGKILL is not a crash to launchd, so no restart follows. Queued
    captures are already on disk; only an unsent draft could be lost.
    """

    if pocket_pid():
        launchctl("kill", "SIGKILL", target(platform_services.POCKET_LABEL))


def stop(timeout=8):
    """Stop Pocket Acorn without restarting it. True once stopped."""

    if stopped():
        return True

    request_stop()

    if wait_for(stopped, timeout):
        return True

    if pocket_pid():
        launchctl("kill", "SIGTERM", target(platform_services.POCKET_LABEL))

        if wait_for(stopped, 3):
            return True

    force_stop()
    return wait_for(stopped, 3)


def restart(wait=10):
    if not stop():
        return False

    return start(wait=wait)


# --------------------------------------------------------------- login


def launch_at_login():
    import acorn_pocket

    _shortcut, login = acorn_pocket.read_settings()
    return login


def set_launch_at_login(enabled):
    """Persist the preference Acorn and Pocket share, and apply it."""

    import acorn_pocket

    shortcut, _login = acorn_pocket.read_settings()
    acorn_pocket.write_settings(shortcut, bool(enabled))

    if sys.platform != "darwin":
        return platform_services.current().login_item.ensure(enabled)

    return platform_services.MacLoginItem().set_enabled(enabled)


# ------------------------------------------------------ install/remove


def menubar_definition():
    log = str(platform_services.log_dir() / "menubar.log")

    definition = {
        "Label": platform_services.MENUBAR_LABEL,
        "ProgramArguments": [sys.executable, str(MENUBAR_SCRIPT)],
        "WorkingDirectory": str(ROOT),
        "RunAtLoad": True,
        # Restart after a crash; "Quit Menu Bar Controller" exits 0
        # and is respected until the next login.
        "KeepAlive": {"SuccessfulExit": False},
        "ProcessType": "Interactive",
        "LimitLoadToSessionType": "Aqua",
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }

    environment = platform_services.job_environment()

    if environment:
        definition["EnvironmentVariables"] = environment

    return definition


def read_plist(path):
    try:
        return plistlib.loads(Path(path).read_bytes())
    except Exception:
        return None


def without_login(definition):
    definition = dict(definition or {})
    definition.pop("RunAtLoad", None)
    return definition


def install(login=True, menubar=True, log=print):
    """Install and start everything now. Safe to run again."""

    label = platform_services.POCKET_LABEL
    platform_services.log_dir().mkdir(parents=True, exist_ok=True)

    pocket = platform_services.MacLoginItem()
    before = without_login(read_plist(pocket.path))

    # The preference first: Pocket rewrites its agent from it.
    set_launch_at_login(login)
    log(f"Launch at Login: {'on' if login else 'off'}")

    # launchd keeps the definition it loaded; reload a changed one
    # (RunAtLoad alone only matters at the next login).
    if (
        job(label) is not None
        and before != without_login(pocket.definition(login))
    ):
        log("Updating the Pocket Acorn LaunchAgent...")
        stop()
        bootout(label)

    # A Pocket started outside launchd (by Acorn or Terminal) is
    # handed over gracefully, so that launchd owns the only copy.
    if reachable() and not pocket_pid():
        log("Handing the running Pocket Acorn over to launchd...")
        stop()

    ok, message = bootstrap(label)

    if not ok:
        raise RuntimeError(f"Could not load {label}: {message}")

    log(f"LaunchAgent loaded: {label}")

    if menubar:
        menubar_label = platform_services.MENUBAR_LABEL
        menubar_path = agent_path(menubar_label)
        definition = menubar_definition()

        if read_plist(menubar_path) != definition:
            # Replace an outdated controller; at most one ever runs.
            bootout(menubar_label)
            platform_services.write_plist(menubar_path, definition)

        ok, message = bootstrap(menubar_label)

        if not ok:
            raise RuntimeError(
                f"Could not load {menubar_label}: {message}"
            )

        # Start it now if it was quit earlier in this session.
        launchctl("kickstart", target(menubar_label))
        log(f"LaunchAgent loaded: {menubar_label}")

    state = start(wait=15)

    if state is not True:
        raise RuntimeError(
            "Pocket Acorn did not start; see "
            f"{platform_services.log_dir() / 'pocket.log'}"
        )

    log(f"Pocket Acorn: {RUNNING} (pid {pocket_pid()})")


def uninstall(log=print):
    """Remove the login services. Acorn data is never touched."""

    menubar_label = platform_services.MENUBAR_LABEL
    label = platform_services.POCKET_LABEL

    # The controller first, so it cannot restart anything meanwhile.
    bootout(menubar_label)
    agent_path(menubar_label).unlink(missing_ok=True)
    log(f"Removed {menubar_label}")

    # Stop gracefully (captures stay queued), then unload.
    stop()
    bootout(label)

    # Pocket rewrites its agent from this preference whenever it
    # starts, so turn it off or it would quietly come back.
    import acorn_pocket

    shortcut, _login = acorn_pocket.read_settings()
    acorn_pocket.write_settings(shortcut, False)
    platform_services.MacLoginItem().remove()
    log(f"Removed {label}")


# ----------------------------------------------------------------- CLI


def main(argv=None):
    parser = argparse.ArgumentParser(description="Pocket Acorn service")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("status")
    commands.add_parser("start")
    commands.add_parser("stop")
    commands.add_parser("restart")

    login = commands.add_parser("login")
    login.add_argument("state", choices=("on", "off", "status"))

    install_parser = commands.add_parser("install")
    install_parser.add_argument("--no-login", action="store_true")
    install_parser.add_argument("--no-menubar", action="store_true")

    commands.add_parser("uninstall")

    args = parser.parse_args(argv)

    # QLocalSocket needs a Qt application object.
    from PySide6.QtCore import QCoreApplication

    _app = QCoreApplication.instance() or QCoreApplication(sys.argv[:1])

    if args.command == "status":
        state, detail = status()
        print(state + (f": {detail}" if detail else ""))
        return 0 if state == RUNNING else 3

    if args.command == "start":
        result = start()
        print(
            RUNNING if result else
            STARTING if result is None else
            "Pocket Acorn could not be started."
        )
        return 1 if result is False else 0

    if args.command == "stop":
        ok = stop()
        print(STOPPED if ok else "Pocket Acorn could not be stopped.")
        return 0 if ok else 1

    if args.command == "restart":
        result = restart()
        print(RUNNING if result else "Pocket Acorn did not restart.")
        return 0 if result else 1

    if args.command == "login":
        if args.state != "status":
            ok, message = set_launch_at_login(args.state == "on")

            if not ok:
                print(message, file=sys.stderr)
                return 1

        print("Launch at Login:", "on" if launch_at_login() else "off")
        return 0

    if args.command == "install":
        try:
            install(login=not args.no_login, menubar=not args.no_menubar)
        except RuntimeError as exc:
            print("Error:", exc, file=sys.stderr)
            return 1
        return 0

    if args.command == "uninstall":
        uninstall()
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
