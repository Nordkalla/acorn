"""Tests for Pocket Acorn's launchd service and menu bar controller.

Runs a real, isolated Pocket Acorn under launchd: its own label
(com.nordkalla.acorn.test<pid>.pocket), LaunchAgents folder, inbox,
runtime folder and logs, all temporary, with shortcuts and login
items dry. The real agents, inbox, task list and preferences are
fingerprinted (size and modification time only) before and after.

    .venv-mac/bin/python acorn_pocket_service_test.py
"""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOME = Path.home()

# Short paths: Unix socket names are limited to 104 bytes.
TMP = Path(tempfile.mkdtemp(prefix="acorn-svc-", dir="/tmp")).resolve()

os.environ.update({
    "QT_QPA_PLATFORM": "offscreen",
    "ACORN_LAUNCHD_PREFIX": f"com.nordkalla.acorn.test{os.getpid()}",
    "ACORN_LAUNCH_AGENTS": str(TMP / "agents"),
    "ACORN_LOG_DIR": str(TMP / "logs"),
    "ACORN_RUNTIME_DIR": str(TMP / "run"),
    "ACORN_POCKET_INSTANCE": f"svc{os.getpid()}",
    "ACORN_POCKET_INBOX": str(TMP / "pocket_inbox"),
    "ACORN_POCKET_DRY": "1",
})

REAL_PATHS = [
    ROOT / "acorn_tasks.json",
    ROOT / "pocket_inbox",
    HOME / "Library/LaunchAgents/com.nordkalla.acorn.pocket.plist",
    HOME / "Library/LaunchAgents/com.nordkalla.acorn.menubar.plist",
    HOME / "Library/Preferences/com.acorn.DevelopmentNotebook.plist",
]

sys.path.insert(0, str(ROOT))

import acorn_pocket  # noqa: E402
import acorn_pocket_platform as platform_services  # noqa: E402
import acorn_pocket_queue as pocket_queue  # noqa: E402
import acorn_pocket_service as service  # noqa: E402

LABEL = platform_services.POCKET_LABEL

# Never touch the real shared preference: keep it in memory.
FAKE_SETTINGS = {"shortcut": "", "login": True}
acorn_pocket.read_settings = lambda: (
    FAKE_SETTINGS["shortcut"], FAKE_SETTINGS["login"]
)
acorn_pocket.write_settings = lambda shortcut, login: FAKE_SETTINGS.update(
    shortcut=shortcut, login=bool(login)
)


def fingerprint():
    result = {}

    for path in REAL_PATHS:
        try:
            info = path.stat()
            result[str(path)] = (info.st_size, info.st_mtime_ns)
        except FileNotFoundError:
            result[str(path)] = None

    return result


def passed(message):
    print("PASS:", message)


def wait(condition, seconds=10, app=None):
    deadline = time.monotonic() + seconds

    while time.monotonic() < deadline:
        if app:
            app.processEvents()
        if condition():
            return True
        time.sleep(0.05)

    return condition()


# ------------------------------------------------------------ units


def test_parsing():
    sample = (
        f"gui/501/{LABEL} = {{\n"
        "\tactive count = 1\n"
        "\tstate = running\n"
        "\tpid = 4242\n"
        "\tlast exit code = (never exited)\n"
        "\tendpoints = {\n"
        "\t\tpid = 1\n"
        "\t}\n"
        "}\n"
    )
    assert service.parse_job(sample) == {
        "state": "running", "pid": 4242, "exit": None, "signal": None
    }

    crashed = service.parse_job(
        "x = {\n\tstate = not running\n"
        "\tlast terminating signal = Abort trap: 6\n}\n"
    )
    assert crashed["pid"] is None and crashed["signal"].startswith("Abort")

    c = service.classify
    assert c(True, None)[0] == service.RUNNING
    assert c(False, {"pid": 9})[0] == service.STARTING
    assert c(False, crashed)[0] == service.ERROR
    assert c(False, {"pid": None, "exit": 1, "signal": None})[0] == service.ERROR
    assert c(False, {"pid": None, "exit": 0, "signal": None})[0] == service.STOPPED
    assert c(False, {"pid": None, "exit": None,
                     "signal": "Terminated: 15"})[0] == service.STOPPED
    assert c(False, {"pid": None, "exit": None,
                     "signal": "Killed: 9"})[0] == service.STOPPED
    assert c(False, None)[0] == service.STOPPED
    passed("Status: Running, Starting, Stopped and Error from launchd")


def test_login_item():
    item = platform_services.MacLoginItem()
    assert TMP in item.path.parents

    assert item.ensure(False) == (True, "")
    assert not item.path.exists()
    passed("Turning login off never creates an agent (no reinstall)")

    item.ensure(True)
    plist = item.current()
    assert plist["RunAtLoad"] is True and item.enabled()
    assert plist["KeepAlive"] == {"Crashed": True}
    assert plist["ProgramArguments"][1:] == [
        str(ROOT / "acorn_pocket.py"), "--background"
    ]
    assert plist["EnvironmentVariables"]["ACORN_POCKET_DRY"] == "1"
    passed("Agent starts at login and restarts only after a crash")

    item.ensure(False)
    assert item.path.exists() and not item.enabled()
    assert item.current()["RunAtLoad"] is False
    passed("Launch at Login off keeps the agent, with RunAtLoad false")

    menubar = service.menubar_definition()
    assert menubar["RunAtLoad"] is True
    assert menubar["KeepAlive"] == {"SuccessfulExit": False}
    assert menubar["ProgramArguments"][1] == str(
        ROOT / "acorn_pocket_menubar.py"
    )
    passed("Menu bar agent: always at login, Quit respected")

    item.remove()


def test_runtime_dir():
    script = (
        "import os; os.environ.pop('ACORN_RUNTIME_DIR', None);"
        "import acorn_pocket; print(acorn_pocket.server_name())"
    )
    names = set()

    for tmpdir in (str(TMP / "a"), str(TMP / "b")):
        Path(tmpdir).mkdir()
        env = dict(os.environ, TMPDIR=tmpdir)
        env.pop("ACORN_RUNTIME_DIR")
        names.add(subprocess.run(
            [sys.executable, "-c", script], env=env, cwd=ROOT,
            capture_output=True, text=True, check=True
        ).stdout.strip())

    assert len(names) == 1, names
    assert len(names.pop()) < 104
    passed("Lock and socket ignore TMPDIR: Terminal and launchd agree")


def test_draft(app):
    from types import SimpleNamespace

    acorn_pocket.save_draft("Half a synthetic thought")
    assert acorn_pocket.DRAFT.exists()
    assert oct(acorn_pocket.DRAFT.stat().st_mode & 0o777) == "0o600"
    assert pocket_queue.pending_ids(acorn_pocket.INBOX) == set()

    class Controller:
        services = platform_services.Services()
        hotkey_paused = False

        def register(self, shortcut):
            return True, ""

        def apply_settings(self, startup=False):
            pass

        def apply_login_item(self, enabled):
            pass

        def quit(self):
            pass

    window = acorn_pocket.PocketWindow(Controller())
    assert window.entry.text() == "Half a synthetic thought"
    passed("An unsent thought returns after a restart, never as a capture")

    window.entry.clear()
    fake = SimpleNamespace(
        window=window, services=Controller.services,
        server=SimpleNamespace(close=lambda: None),
        app=SimpleNamespace(quit=lambda: None),
    )
    acorn_pocket.PocketAcorn.quit(fake)
    assert not acorn_pocket.DRAFT.exists()

    window.entry.setText("Kept on quit")
    acorn_pocket.PocketAcorn.quit(fake)
    assert acorn_pocket.load_draft() == "Kept on quit"
    acorn_pocket.save_draft("")
    window.deleteLater()
    passed("Quitting keeps a draft, and forgets it once sent or cleared")


# ------------------------------------------------------ real launchd


def job():
    return service.job(LABEL)


def capture_files():
    return sorted(p.name for p in (TMP / "pocket_inbox").glob("*.json"))


def test_launchd():
    assert service.job(LABEL) is None
    service.install(login=True, menubar=False, log=lambda *_: None)

    info = job()
    assert info and info["pid"], info
    assert service.status() == (service.RUNNING, "")
    assert platform_services.MacLoginItem().enabled()
    passed("Install loads the agent and Pocket Acorn runs at once")

    pid = info["pid"]
    pocket_queue.enqueue(TMP / "pocket_inbox", "Synthetic pending capture")
    pending = capture_files()
    assert len(pending) == 1

    second = subprocess.run(
        [sys.executable, str(ROOT / "acorn_pocket.py"), "--background"],
        cwd=ROOT, capture_output=True, timeout=20
    )
    assert second.returncode == 0
    service.launchctl("kickstart", service.target(LABEL))
    assert service.start() is True
    time.sleep(0.5)
    assert job()["pid"] == pid and service.responsive()
    passed("Starting again (script, kickstart, start) keeps one process")

    assert service.stop() is True
    time.sleep(3)
    info = job()
    assert info is not None and info["pid"] is None, info
    assert info["exit"] == 0
    assert service.status()[0] == service.STOPPED
    assert capture_files() == pending
    passed("Stop exits cleanly (0), launchd does not restart it, captures kept")

    assert service.start() is True
    assert job()["pid"] not in (None, pid)
    pid = job()["pid"]
    passed("Start brings Pocket Acorn back under launchd")

    assert service.restart() is True
    assert job()["pid"] not in (None, pid)
    assert capture_files() == pending
    pid = job()["pid"]
    passed("Restart replaces the process; pending captures kept")

    service.launchctl("kill", "SIGTERM", service.target(LABEL))
    assert wait(lambda: job()["pid"] is None, 10)
    time.sleep(3)
    assert job()["pid"] is None and job()["exit"] == 0
    passed("SIGTERM is handled gracefully and never restarted")

    assert service.start() is True
    pid = job()["pid"]
    time.sleep(1)
    service.launchctl("kill", "SIGABRT", service.target(LABEL))
    assert wait(lambda: not service.responsive(), 5)
    assert wait(
        lambda: service.responsive() and job()["pid"] not in (None, pid),
        25
    ), job()
    passed("A crash (SIGABRT) is restarted automatically")

    service.set_launch_at_login(False)
    assert not platform_services.MacLoginItem().enabled()
    assert job() is not None and service.responsive()
    passed("Launch at Login off leaves the running service alone")

    service.set_launch_at_login(True)

    # Reinstalling is idempotent: still one process, still loaded.
    pid = job()["pid"]
    service.install(login=True, menubar=False, log=lambda *_: None)
    assert job()["pid"] == pid and service.responsive()
    passed("Running install again changes nothing that is running")


def test_controller(app):
    import acorn_pocket_menubar as menubar

    icon = menubar.menubar_icon()
    assert icon.isMask() and not icon.isNull()
    image = icon.pixmap(18, 18).toImage()
    alphas = {image.pixelColor(x, y).alpha()
              for x in range(image.width()) for y in range(image.height())}
    assert 0 in alphas and max(alphas) > 200
    passed("Menu bar icon: a monochrome template acorn")

    controller = menubar.MenuBarController(app, platform_services.Services())
    assert wait(lambda: controller.state == service.RUNNING, 10, app)
    assert controller.stop_item.isEnabled()
    assert not controller.start_item.isEnabled()
    texts = [a.text() for a in controller.menu.actions() if a.text()]
    for expected in (
        "Start Pocket Acorn", "Stop Pocket Acorn", "Restart Pocket Acorn",
        "Launch at Login", "Open Acorn", "View Logs",
        "Quit Menu Bar Controller",
    ):
        assert expected in texts, expected
    passed("Controller shows Running and every menu action")

    controller.stop()
    assert wait(lambda: controller.state == service.STOPPED, 15, app)
    assert job()["pid"] is None and controller.tray is not None
    assert controller.start_item.isEnabled()
    passed("Stop from the menu: Pocket stops, the controller stays")

    controller.start()
    assert controller.state == service.STARTING or service.responsive()
    assert wait(lambda: controller.state == service.RUNNING, 20, app)
    pid = job()["pid"]
    controller.restart()
    assert wait(
        lambda: controller.state == service.RUNNING
        and controller.action is None, 25, app
    )
    assert job()["pid"] != pid
    passed("Start and Restart from the menu report Starting, then Running")

    controller.timer.stop()
    controller.quit()
    app.processEvents()
    time.sleep(1)
    assert service.responsive() and job()["pid"]
    passed("Quitting the controller leaves Pocket Acorn running")


def test_uninstall():
    pending = capture_files()
    service.uninstall(log=lambda *_: None)

    assert service.job(LABEL) is None
    assert not platform_services.MacLoginItem().path.exists()
    assert not service.agent_path(platform_services.MENUBAR_LABEL).exists()
    assert not service.reachable()
    assert capture_files() == pending
    assert FAKE_SETTINGS["login"] is False
    passed("Uninstall removes the services and keeps every capture")


def main():
    from PySide6.QtWidgets import QApplication

    before = fingerprint()
    app = QApplication([])

    try:
        test_parsing()
        test_login_item()
        test_runtime_dir()
        test_draft(app)
        test_launchd()
        test_controller(app)
        test_uninstall()
    finally:
        # Never leave a test job behind, even after a failure.
        for label in (LABEL, platform_services.MENUBAR_LABEL):
            service.bootout(label)
        shutil.rmtree(TMP, ignore_errors=True)

    assert fingerprint() == before, "Real Acorn files changed!"
    passed("Real agents, inbox, task list and preferences untouched")

    print("\nPocket Acorn service tests finished.")


if __name__ == "__main__":
    main()
