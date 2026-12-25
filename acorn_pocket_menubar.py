"""Pocket Acorn menu bar controller (macOS).

A small acorn in the menu bar that shows whether Pocket Acorn is
Running, Stopped, Starting or in Error, and starts, stops and restarts
it. It is a separate, lightweight process: stopping Pocket Acorn keeps
the controller, and quitting the controller leaves Pocket Acorn
running. No Dock icon and no Terminal window.

Started at login by the com.nordkalla.acorn.menubar LaunchAgent (see
install-mac.sh). Only one controller runs at a time.

    .venv-mac/bin/python acorn_pocket_menubar.py
"""

import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

import acorn_pocket
import acorn_pocket_platform as platform_services
import acorn_pocket_service as service


ROOT = Path(__file__).resolve().parent
ICON = ROOT / "assets" / "acorn_menubar.svg"
ACORN_SCRIPT = ROOT / "acorn.pyw"
ACORN_LAUNCHER = ROOT / "launch-mac.sh"

IDLE_REFRESH_MS = 5000      # Status while nothing is happening.
BUSY_REFRESH_MS = 250       # While starting, stopping or restarting.
START_TIMEOUT = 20          # Seconds before "Starting" becomes Error.
STOP_TIMEOUT = 8            # Seconds before a stop is forced.


def menubar_icon(dimmed=False):
    """The mascot as a template image: macOS tints it for light and
    dark menu bars. White in the artwork becomes transparent."""

    renderer = QSvgRenderer(str(ICON))
    icon = QIcon()

    for size in (18, 36):  # 1x and 2x (Retina).
        image = QImage(size, size, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)

        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter)
        painter.end()

        strength = 0.45 if dimmed else 1.0

        for y in range(size):
            for x in range(size):
                colour = image.pixelColor(x, y)
                ink = colour.alphaF() * (1.0 - colour.lightnessF())
                image.setPixelColor(
                    x, y, QColor(0, 0, 0, round(255 * ink * strength))
                )

        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(size / 18)
        icon.addPixmap(pixmap)

    icon.setIsMask(True)
    return icon


class MenuBarController(QObject):

    def __init__(self, app, services):
        super().__init__()

        self.app = app
        self.services = services

        self.state = None
        self.detail = ""
        self.action = None          # "start", "stop" or "restart"
        self.action_started = 0.0
        self.starting_since = None

        self.icons = {
            True: menubar_icon(dimmed=False),
            False: menubar_icon(dimmed=True),
        }

        self.tray = QSystemTrayIcon(self.icons[False], self)
        self.tray.setToolTip("Pocket Acorn")

        self.menu = QMenu()
        self.status_item = self.add("Pocket Acorn: ...", enabled=False)
        self.detail_item = self.add("", enabled=False)
        self.menu.addSeparator()

        self.start_item = self.add("Start Pocket Acorn", self.start)
        self.stop_item = self.add("Stop Pocket Acorn", self.stop)
        self.restart_item = self.add("Restart Pocket Acorn", self.restart)
        self.menu.addSeparator()

        self.login_item = self.add("Launch at Login", self.toggle_login)
        self.login_item.setCheckable(True)
        self.menu.addSeparator()

        self.add("Open Acorn", self.open_acorn)
        self.add("View Logs", self.view_logs)
        self.menu.addSeparator()

        self.add("Quit Menu Bar Controller", self.quit)

        self.menu.aboutToShow.connect(self.menu_opening)
        self.tray.setContextMenu(self.menu)
        self.tray.show()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)

        self.sync_login_agent()
        self.refresh()

    def add(self, text, callback=None, enabled=True):
        action = QAction(text, self.menu)
        action.setEnabled(enabled)

        if callback:
            action.triggered.connect(callback)

        self.menu.addAction(action)
        return action

    # Status ------------------------------------------------------

    def refresh(self):
        state, detail = service.status()

        # Settle a requested action, or give up on it.
        elapsed = time.monotonic() - self.action_started

        if self.action == "start":
            if state == RUNNING_STATE:
                self.action = None
            elif elapsed > START_TIMEOUT:
                self.action = None
                state, detail = ERROR_STATE, (
                    "Pocket Acorn did not start. See View Logs."
                )
            else:
                state, detail = STARTING_STATE, ""

        elif self.action in ("stop", "restart"):
            if service.stopped():
                if self.action == "restart":
                    self.begin("start")
                    service.start(wait=0)
                    state, detail = STARTING_STATE, ""
                else:
                    self.action = None
                    state, detail = STOPPED_STATE, ""
            elif elapsed > STOP_TIMEOUT:
                service.force_stop()
                self.action_started = time.monotonic() - STOP_TIMEOUT + 3
            else:
                state = "Restarting" if self.action == "restart" else "Stopping"
                detail = ""

        # A process that never answers is not "starting" forever.
        if state == STARTING_STATE and self.action is None:
            self.starting_since = self.starting_since or time.monotonic()

            if time.monotonic() - self.starting_since > START_TIMEOUT:
                state, detail = ERROR_STATE, (
                    "Pocket Acorn is not responding. Try Restart."
                )
        else:
            self.starting_since = None

        self.show_state(state, detail)

        interval = BUSY_REFRESH_MS if (
            self.action or state == STARTING_STATE
        ) else IDLE_REFRESH_MS

        if self.timer.interval() != interval or not self.timer.isActive():
            self.timer.start(interval)

    def show_state(self, state, detail):
        if (state, detail) == (self.state, self.detail):
            return

        self.state, self.detail = state, detail

        self.status_item.setText(f"Pocket Acorn: {state}")
        self.detail_item.setText(detail)
        self.detail_item.setVisible(bool(detail))
        self.tray.setToolTip(
            f"Pocket Acorn: {state}" + (f"\n{detail}" if detail else "")
        )
        self.tray.setIcon(self.icons[state == RUNNING_STATE])

        busy = self.action is not None
        self.start_item.setEnabled(
            not busy and state in (STOPPED_STATE, ERROR_STATE)
        )
        self.stop_item.setEnabled(
            not busy and state in (RUNNING_STATE, STARTING_STATE, ERROR_STATE)
        )
        self.restart_item.setEnabled(
            not busy and state in (RUNNING_STATE, ERROR_STATE)
        )

    def menu_opening(self):
        self.login_item.setChecked(service.launch_at_login())
        self.refresh()

    def sync_login_agent(self):
        # Acorn's Field Manual may have changed the preference while
        # Pocket was stopped; keep the LaunchAgent in step with it.
        if os.environ.get("ACORN_POCKET_DRY") != "1":
            platform_services.MacLoginItem().ensure(service.launch_at_login())

    # Actions -----------------------------------------------------

    def begin(self, action):
        self.action = action
        self.action_started = time.monotonic()
        self.state = None  # Force the menu to redraw.

    def start(self):
        self.begin("start")

        if service.start(wait=0) is False:
            self.action = None
            self.show_state(ERROR_STATE, "Pocket Acorn could not be started.")
            return

        self.refresh()

    def stop(self):
        self.begin("stop")
        service.request_stop()
        self.refresh()

    def restart(self):
        self.begin("restart")
        service.request_stop()
        self.refresh()

    def toggle_login(self, checked):
        ok, message = service.set_launch_at_login(checked)

        if not ok:
            self.login_item.setChecked(not checked)
            self.tray.showMessage("Pocket Acorn", message)

    def open_acorn(self):
        pid = running_acorn()

        if pid and self.activate_pid(pid):
            return

        if not pid:
            subprocess.Popen(
                ["/bin/zsh", str(ACORN_LAUNCHER)], cwd=ROOT,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, start_new_session=True
            )

    def activate_pid(self, pid):
        objc = getattr(self.services, "objc", None)

        if objc is None:
            return False

        import ctypes

        running = objc.send(
            objc.cls("NSRunningApplication"),
            "runningApplicationWithProcessIdentifier:", pid,
            argtypes=(ctypes.c_int,)
        )

        if not running:
            return False

        return bool(objc.send(
            running, "activateWithOptions:", 1 << 1,  # All windows.
            restype=ctypes.c_bool, argtypes=(ctypes.c_ulong,)
        ))

    def view_logs(self):
        log = platform_services.log_dir() / "pocket.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.touch(exist_ok=True)

        subprocess.Popen(
            ["/usr/bin/open", "-a", "Console", str(log)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True
        )

    def quit(self):
        # Pocket Acorn is its own launchd job: it keeps running.
        self.tray.hide()
        self.app.quit()


RUNNING_STATE = service.RUNNING
STOPPED_STATE = service.STOPPED
STARTING_STATE = service.STARTING
ERROR_STATE = service.ERROR


def running_acorn():
    """The pid of an open Acorn window from this checkout, or None."""

    try:
        result = subprocess.run(
            ["/usr/bin/pgrep", "-f", str(ACORN_SCRIPT)],
            capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    for line in result.stdout.split():
        if line.isdigit() and int(line) != os.getpid():
            return int(line)

    return None


def lock_path():
    return str(
        acorn_pocket.runtime_dir()
        / f"{acorn_pocket.instance_key()}-menubar.lock"
    )


def main():
    services = platform_services.current()
    services.before_app()

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Pocket Acorn Menu")
    app.setQuitOnLastWindowClosed(False)

    lock = QLockFile(lock_path())
    lock.setStaleLockTime(0)  # Stale only when its process is gone.

    if not lock.tryLock(200):
        print("The Pocket Acorn menu bar controller is already running.")
        return 0  # Exit 0: launchd does not restart a duplicate.

    if not QSystemTrayIcon.isSystemTrayAvailable():
        print("No menu bar is available.", file=sys.stderr)
        return 1

    services.after_app()  # No Dock icon: an accessory application.

    controller = MenuBarController(app, services)

    if os.name != "nt":
        acorn_pocket.install_signal_handlers(controller)

    try:
        return app.exec()
    finally:
        lock.unlock()


if __name__ == "__main__":
    sys.exit(main())
