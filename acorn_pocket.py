"""Pocket Acorn: capture a little thought from anywhere.

A small background companion to Acorn. A system-wide shortcut opens a
floating entry; Enter tucks the thought into Acorn's Little List
inbox and returns you to whatever you were doing.

Pocket never edits acorn_tasks.json itself. Captures are written
atomically to pocket_inbox/ (see acorn_pocket_queue.py) and Acorn
merges them, immediately when it is open, otherwise at next launch.

    python acorn_pocket.py              start (or reach) Pocket Acorn
    python acorn_pocket.py --show       open the capture window
    python acorn_pocket.py --settings   open Pocket's settings
    python acorn_pocket.py --quit       stop the running Pocket Acorn

In the capture window: Enter adds, Escape dismisses, Cmd/Ctrl+,
opens settings, Cmd/Ctrl+Q quits Pocket Acorn.

Quitting, by any route (Cmd/Ctrl+Q, --quit, the menu bar controller,
SIGTERM from launchd), is graceful and exits with status 0, so launchd
never restarts a deliberate stop. A half-typed thought is kept as a
draft and returns in the capture window next time.
"""

import argparse
import getpass
import hashlib
import os
import signal
import socket as socketlib
import sys
import time
from pathlib import Path

from PySide6.QtCore import (
    QDir, QLockFile, QObject, QProcess, QSettings, QSocketNotifier, Qt,
    QTimer
)
from PySide6.QtGui import (
    QColor, QCursor, QGuiApplication, QIcon, QKeySequence,
    QPalette, QShortcut
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFrame, QGraphicsDropShadowEffect,
    QHBoxLayout, QKeySequenceEdit, QLabel, QLineEdit, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget
)

import acorn_pocket_platform as platform_services
import acorn_pocket_queue as pocket_queue


ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"

# Test hooks: a separate inbox and instance, and no system changes.
INBOX = Path(
    os.environ.get("ACORN_POCKET_INBOX") or ROOT / "pocket_inbox"
)
DRY_RUN = os.environ.get("ACORN_POCKET_DRY") == "1"

# A thought still being typed when Pocket quits. Inside the private
# inbox, but never a *.json, so Acorn never mistakes it for a capture.
DRAFT = INBOX / ".pocket-draft.txt"

UI_FONT = "Helvetica Neue" if sys.platform == "darwin" else "Segoe UI"

STYLE = """
QFrame#pocketCard {
    background: #f8f6eb;
    border: 1px solid #c6d2bc;
    border-radius: 16px;
}

QLabel {
    background: transparent;
    border: none;
    color: #40583a;
}

QLineEdit#pocketEntry {
    background: transparent;
    border: none;
    color: #354832;
    font-family: '__UI_FONT__';
    font-size: 18px;
    padding: 6px 2px;
    selection-background-color: #c6d8ba;
}

QLabel#pocketError {
    color: #a35b50;
    font-size: 12px;
}

QLabel#pocketHeading {
    font-family: Georgia;
    font-size: 19px;
    color: #40583a;
}

QLabel#pocketCaption {
    font-family: Georgia;
    font-style: italic;
    font-size: 12px;
    color: #87937d;
}

QFrame#pocketRule {
    background: #dfe5d6;
    border: none;
    max-height: 1px;
}

QKeySequenceEdit {
    background: #e1e7d6;
    border: 1px solid #bcc9ad;
    border-radius: 6px;
    min-height: 25px;
}

QKeySequenceEdit QLineEdit {
    background: transparent;
    border: none;
    color: #53664a;
    padding: 3px;
}

QCheckBox {
    color: #40583a;
    spacing: 9px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #a5b69a;
    border-radius: 5px;
    background: #fffdf7;
}

QCheckBox::indicator:checked {
    background: #819b73;
    border: 1px solid #718b65;
    image: url("__CHECK__");
}

QPushButton {
    background: #dfe8d6;
    color: #40583a;
    border: 1px solid #c6d2bc;
    border-radius: 9px;
    padding: 7px 14px;
}

QPushButton:hover {
    background: #cfdec5;
}

QPushButton[primary="true"] {
    background: #526b48;
    color: #fffdf7;
    border: none;
}

QPushButton[primary="true"]:hover {
    background: #627c57;
}
""".replace("__UI_FONT__", UI_FONT).replace(
    "__CHECK__", (ASSETS / "task_check.svg").as_posix()
)


# ------------------------------------------------- instance and control


def instance_key():
    override = os.environ.get("ACORN_POCKET_INSTANCE")

    if override:
        return "acorn-pocket-" + override

    owner = f"{getpass.getuser()}:{ROOT}"
    return "acorn-pocket-" + hashlib.sha256(
        owner.encode("utf-8")
    ).hexdigest()[:12]


def runtime_dir():
    """Where the instance lock and control socket live.

    On macOS, TMPDIR differs between launchd jobs, Terminal and
    sandboxed helpers, so a lock there would not stop a duplicate
    started from somewhere else. A fixed per-user folder does.
    """

    override = os.environ.get("ACORN_RUNTIME_DIR")

    if override:
        folder = Path(override)
    elif sys.platform == "darwin":
        folder = (
            Path.home() / "Library" / "Application Support"
            / "Acorn" / "run"
        )

        # Unix socket paths are limited to 104 bytes.
        if len(str(folder / instance_key())) + 16 > 100:
            folder = Path(f"/tmp/acorn-{os.getuid()}")
    else:
        return Path(QDir.tempPath())

    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder


def server_name():
    if sys.platform == "win32":
        return instance_key()  # A named pipe, not a path.

    return str(runtime_dir() / instance_key())


def lock_path():
    return str(runtime_dir() / f"{instance_key()}.lock")


def query(command, timeout=400):
    """Send a command and return the reply line ("" if none), or None
    if no Pocket Acorn could be reached."""

    socket = QLocalSocket()
    socket.connectToServer(server_name())

    if not socket.waitForConnected(timeout):
        return None

    socket.write((command + "\n").encode("utf-8"))
    socket.flush()
    socket.waitForBytesWritten(timeout)

    reply = ""
    deadline = time.monotonic() + timeout / 1000

    while not socket.canReadLine() and time.monotonic() < deadline:
        if not socket.waitForReadyRead(
            max(1, int((deadline - time.monotonic()) * 1000))
        ):
            break

    if socket.canReadLine():
        reply = bytes(socket.readLine()).decode("utf-8", "replace").strip()

    socket.disconnectFromServer()
    return reply


def send_command(command, timeout=400):
    """Send a command to the running Pocket Acorn. True if reached."""

    socket = QLocalSocket()
    socket.connectToServer(server_name())

    if not socket.waitForConnected(timeout):
        return False

    socket.write((command + "\n").encode("utf-8"))
    socket.flush()
    socket.waitForBytesWritten(timeout)
    socket.disconnectFromServer()
    return True


def is_responsive(timeout=400):
    """True only if Pocket's event loop answers, not merely its socket."""

    return query("ping", timeout) == "pong"


def ensure_running():
    """Start Pocket Acorn in the background unless it already runs.

    Called by Acorn at launch. Returns True if Pocket is (now) running.
    On macOS the LaunchAgent is preferred, so launchd owns the process.
    """

    if send_command("ping", timeout=250):
        return True

    if sys.platform == "darwin":
        import acorn_pocket_service as service

        return service.start(wait=0) is not False

    command = platform_services.pocket_command()

    started, _pid = QProcess.startDetached(
        command[0], command[1:], str(ROOT)
    )
    return bool(started)


def load_draft():
    try:
        return DRAFT.read_text(encoding="utf-8")[:pocket_queue.MAX_TEXT]
    except (FileNotFoundError, OSError, UnicodeDecodeError):
        return ""


def save_draft(text):
    """Keep (or forget) the unsent thought. Never raises."""

    try:
        if not (text or "").strip():
            DRAFT.unlink(missing_ok=True)
            return

        pocket_queue.ensure_inbox(INBOX)
        temporary = DRAFT.with_name(DRAFT.name + ".tmp")
        fd = os.open(
            temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600
        )

        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())

        os.replace(temporary, DRAFT)

    except OSError as exc:
        print("Pocket Acorn: draft not kept:", exc, file=sys.stderr)


def notify(command):
    """Tell a running Pocket Acorn something; silently ignore absence."""

    try:
        return send_command(command, timeout=250)
    except Exception:
        return False


def read_settings():
    settings = QSettings(
        platform_services.SETTINGS_ORG, platform_services.SETTINGS_APP
    )
    settings.sync()

    shortcut = str(settings.value(
        platform_services.SHORTCUT_KEY,
        platform_services.DEFAULT_SHORTCUT
    ) or "")

    login = settings.value(platform_services.LOGIN_KEY, True)

    if isinstance(login, str):
        login = login.strip().lower() not in ("false", "0", "no")

    return shortcut, bool(login)


def write_settings(shortcut, login):
    settings = QSettings(
        platform_services.SETTINGS_ORG, platform_services.SETTINGS_APP
    )
    settings.setValue(platform_services.SHORTCUT_KEY, shortcut)
    settings.setValue(platform_services.LOGIN_KEY, bool(login))
    settings.sync()


# -------------------------------------------------------------- window


class PocketWindow(QWidget):

    WIDTH = 560

    def __init__(self, controller):
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )

        self.controller = controller
        self.services = controller.services
        self.submitting = False
        self.shown_at = 0.0

        self.setWindowTitle("Pocket Acorn")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)
        self.setFixedWidth(self.WIDTH)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 22)

        card = QFrame()
        card.setObjectName("pocketCard")

        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(64, 88, 58, 60))
        card.setGraphicsEffect(shadow)

        outer.addWidget(card)

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: transparent;")

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 10, 18, 10)
        card_layout.addWidget(self.stack)

        self.stack.addWidget(self.build_capture())
        self.stack.addWidget(self.build_settings())
        self.show_page(0)

        # A thought left unsent when Pocket last stopped.
        self.entry.setText(load_draft())

        QShortcut(
            QKeySequence("Ctrl+,"), self, activated=self.open_settings
        )
        QShortcut(
            QKeySequence("Ctrl+Q"), self, activated=controller.quit
        )

        QApplication.instance().applicationStateChanged.connect(
            self.application_state_changed
        )

    # Capture page ------------------------------------------------

    def build_capture(self):
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)

        row = QHBoxLayout()
        row.setSpacing(10)

        sprig = QLabel()
        sprig.setPixmap(
            QIcon(str(ASSETS / "herbarium_sprig.svg")).pixmap(24, 28)
        )
        sprig.setFixedSize(26, 30)
        row.addWidget(sprig, 0, Qt.AlignmentFlag.AlignVCenter)

        self.entry = QLineEdit()
        self.entry.setObjectName("pocketEntry")
        self.entry.setPlaceholderText("A little thought...")
        self.entry.setMaxLength(pocket_queue.MAX_TEXT)
        self.entry.setAccessibleName("A little thought")

        palette = self.entry.palette()
        palette.setColor(
            QPalette.ColorRole.PlaceholderText, QColor("#a0aa95")
        )
        self.entry.setPalette(palette)

        self.entry.returnPressed.connect(self.submit)
        self.entry.textEdited.connect(lambda *_: self.error.hide())

        row.addWidget(self.entry, 1)
        column.addLayout(row)

        self.error = QLabel()
        self.error.setObjectName("pocketError")
        self.error.setWordWrap(True)
        self.error.hide()
        column.addWidget(self.error)

        return page

    # Settings page -----------------------------------------------

    def build_settings(self):
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(4, 8, 4, 6)
        column.setSpacing(10)

        heading_row = QHBoxLayout()
        heading_row.setSpacing(10)

        emblem = QLabel()
        emblem.setPixmap(QIcon(str(ASSETS / "acorn.svg")).pixmap(30, 30))
        heading_row.addWidget(emblem)

        headings = QVBoxLayout()
        headings.setSpacing(0)
        heading = QLabel("Pocket Acorn")
        heading.setObjectName("pocketHeading")
        caption = QLabel("A little stash, always within reach.")
        caption.setObjectName("pocketCaption")
        headings.addWidget(heading)
        headings.addWidget(caption)
        heading_row.addLayout(headings, 1)
        column.addLayout(heading_row)

        rule = QFrame()
        rule.setObjectName("pocketRule")
        column.addWidget(rule)

        shortcut_row = QHBoxLayout()
        shortcut_row.addWidget(QLabel("Shortcut, from anywhere"), 1)

        self.shortcut_edit = QKeySequenceEdit()
        self.shortcut_edit.setMaximumSequenceLength(1)
        self.shortcut_edit.setClearButtonEnabled(True)
        self.shortcut_edit.setFixedWidth(170)
        self.shortcut_edit.keySequenceChanged.connect(
            lambda *_: self.validate_settings()
        )
        shortcut_row.addWidget(self.shortcut_edit)
        column.addLayout(shortcut_row)

        self.login_box = QCheckBox("Start Pocket Acorn when I log in")
        column.addWidget(self.login_box)

        self.settings_message = QLabel()
        self.settings_message.setObjectName("pocketCaption")
        self.settings_message.setWordWrap(True)
        column.addWidget(self.settings_message)

        buttons = QHBoxLayout()

        restore = QPushButton("Default")
        restore.clicked.connect(lambda: self.shortcut_edit.setKeySequence(
            QKeySequence.fromString(
                platform_services.DEFAULT_SHORTCUT,
                platform_services.PORTABLE
            )
        ))

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.close_settings)

        self.save_button = QPushButton("Save")
        self.save_button.setProperty("primary", True)
        self.save_button.clicked.connect(self.save_settings)

        for button in (restore, cancel, self.save_button):
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)

        buttons.addWidget(restore)
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(self.save_button)
        column.addLayout(buttons)

        return page

    def show_page(self, index):
        # Size the card to the visible page only.
        from PySide6.QtWidgets import QSizePolicy

        for position in range(self.stack.count()):
            policy = (
                QSizePolicy.Policy.Preferred if position == index
                else QSizePolicy.Policy.Ignored
            )
            self.stack.widget(position).setSizePolicy(policy, policy)

        self.stack.setCurrentIndex(index)
        self.stack.adjustSize()
        self.adjustSize()

    def in_settings(self):
        return self.stack.currentIndex() == 1

    def open_settings(self, message=""):
        shortcut, login = read_settings()

        # Free the current shortcut so it can be recorded again.
        self.controller.hotkey_paused = True
        self.services.hotkey.unregister()

        self.shortcut_edit.setKeySequence(
            QKeySequence.fromString(shortcut, platform_services.PORTABLE)
        )
        self.login_box.setChecked(login)

        self.show_page(1)
        self.validate_settings()

        if message:
            self.settings_message.setText(message)
            self.settings_message.setStyleSheet("color: #a35b50;")

        if not self.isVisible():
            self.present()

        self.shortcut_edit.setFocus()

    def validate_settings(self):
        text = self.shortcut_edit.keySequence().toString(
            platform_services.PORTABLE
        )
        problem = platform_services.shortcut_problem(
            text, self.services.hotkey
        )

        if problem:
            self.settings_message.setText(problem)
            self.settings_message.setStyleSheet("color: #a35b50;")
        elif not text:
            self.settings_message.setText(
                "With no shortcut, Pocket Acorn stays quietly asleep."
            )
            self.settings_message.setStyleSheet("")
        else:
            self.settings_message.setText(
                "Press "
                + platform_services.display_shortcut(text)
                + " anywhere to tuck away a little thought."
            )
            self.settings_message.setStyleSheet("")

        self.save_button.setEnabled(not problem)
        return not problem

    def save_settings(self):
        if not self.validate_settings():
            return

        shortcut = self.shortcut_edit.keySequence().toString(
            platform_services.PORTABLE
        )

        # Try the new shortcut before saving it. On failure, stay in
        # settings; Cancel restores the previous shortcut.
        ok, message = self.controller.register(shortcut)

        if not ok:
            self.settings_message.setText(message)
            self.settings_message.setStyleSheet("color: #a35b50;")
            return

        write_settings(shortcut, self.login_box.isChecked())
        self.controller.apply_login_item(self.login_box.isChecked())
        self.controller.hotkey_paused = False
        self.close_settings(reregister=False)

    def close_settings(self, reregister=True):
        if reregister:
            self.controller.hotkey_paused = False
            self.controller.apply_settings()

        self.show_page(0)

        if self.isVisible():
            self.entry.setFocus()

    # Showing and dismissing --------------------------------------

    def place(self):
        screen = (
            QGuiApplication.screenAt(QCursor.pos())
            or QGuiApplication.primaryScreen()
        )
        area = screen.availableGeometry()

        self.adjustSize()
        self.move(
            area.x() + (area.width() - self.width()) // 2,
            area.y() + int(area.height() * 0.24)
        )

    def present(self):
        self.services.focus.remember()
        self.place()
        self.show()
        self.services.configure_window(self)
        self.services.activate(self)
        self.shown_at = time.monotonic()

    def toggle(self):
        if self.isVisible():
            self.dismiss(clear=False)
            return

        self.error.hide()
        self.show_page(0)
        self.present()
        self.entry.setFocus()
        self.entry.end(False)

    def dismiss(self, clear=False, restore=True):
        if self.in_settings():
            self.close_settings()

        if clear:
            self.entry.clear()

        self.error.hide()

        if restore:
            self.services.focus.restore()

        self.hide()

    def application_state_changed(self, state):
        # Clicking elsewhere tucks Pocket away but keeps the draft.
        if (
            state != Qt.ApplicationState.ApplicationActive
            and self.isVisible()
            and time.monotonic() - self.shown_at > 0.4
        ):
            self.dismiss(clear=False, restore=False)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self.in_settings():
                self.close_settings()
            else:
                self.dismiss(clear=True)
            return

        super().keyPressEvent(event)

    # Capturing ---------------------------------------------------

    def show_error(self, message):
        self.error.setText(message)
        self.error.show()
        self.adjustSize()

    def submit(self):
        if self.submitting:
            return

        try:
            text = pocket_queue.clean_text(self.entry.text())
        except pocket_queue.CaptureError as exc:
            if self.entry.text().strip():
                self.show_error(str(exc))
            return

        self.submitting = True

        try:
            pocket_queue.enqueue(INBOX, text)
        except (OSError, pocket_queue.CaptureError) as exc:
            # Keep the thought on screen: nothing is lost.
            self.show_error(f"Could not tuck that away: {exc}")
            return
        finally:
            self.submitting = False

        self.entry.clear()
        self.dismiss(clear=True)


# ---------------------------------------------------------- controller


class PocketAcorn(QObject):

    def __init__(self, app, services):
        super().__init__()

        self.app = app
        self.services = services
        self.hotkey_paused = False

        self.window = PocketWindow(self)

        services.hotkey.activated.connect(self.hotkey_pressed)

        self.server = QLocalServer(self)
        self.server.setSocketOptions(
            QLocalServer.SocketOption.UserAccessOption
        )

        # We hold the lock, so any existing socket is stale.
        QLocalServer.removeServer(server_name())

        if not self.server.listen(server_name()):
            print(
                "Pocket Acorn: control channel unavailable:",
                self.server.errorString(), file=sys.stderr
            )

        self.server.newConnection.connect(self.accept_connection)

        self.apply_settings(startup=True)

    def register(self, shortcut):
        if DRY_RUN:
            return True, ""

        return self.services.hotkey.register(shortcut)

    def apply_login_item(self, enabled):
        if DRY_RUN:
            return

        ok, message = self.services.login_item.ensure(enabled)

        if not ok:
            print("Pocket Acorn:", message, file=sys.stderr)

    def apply_settings(self, startup=False):
        shortcut, login = read_settings()

        self.apply_login_item(login)

        if self.hotkey_paused:
            return

        ok, message = self.register(shortcut)

        if not ok:
            print("Pocket Acorn:", message, file=sys.stderr)

            # Say so once, rather than failing silently.
            self.window.open_settings(message)

    def hotkey_pressed(self):
        if not self.hotkey_paused:
            self.window.toggle()

    def accept_connection(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            socket.readyRead.connect(
                lambda s=socket: self.read_commands(s)
            )
            socket.disconnected.connect(socket.deleteLater)

            if socket.bytesAvailable():
                self.read_commands(socket)

    def read_commands(self, socket):
        while socket.canReadLine():
            command = bytes(socket.readLine()).decode(
                "utf-8", "replace"
            ).strip()

            if command == "ping":
                socket.write(b"pong\n")
                socket.flush()
            elif command == "show":
                if not self.window.isVisible():
                    self.window.toggle()
            elif command == "settings":
                self.window.open_settings()
            elif command == "reload":
                if not self.window.in_settings():
                    self.apply_settings()
            elif command == "quit":
                QTimer.singleShot(0, self.quit)

    def quit(self):
        save_draft(self.window.entry.text())
        self.services.hotkey.unregister()
        self.server.close()
        self.app.quit()


def install_signal_handlers(controller):
    """Quit gracefully on SIGTERM/SIGINT/SIGHUP (launchctl, Ctrl+C).

    Python handlers only run when the interpreter has control, so the
    signal is relayed through a socket that Qt's event loop watches:
    no polling timer, no idle wake-ups.
    """

    reader, writer = socketlib.socketpair()
    reader.setblocking(False)
    writer.setblocking(False)
    signal.set_wakeup_fd(writer.fileno())

    def handle(*_):
        pass  # The wake-up byte does the work.

    for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(number, handle)

    notifier = QSocketNotifier(
        reader.fileno(), QSocketNotifier.Type.Read, controller
    )

    def woke():
        try:
            reader.recv(64)
        except OSError:
            pass
        controller.quit()

    notifier.activated.connect(woke)

    # Keep the sockets alive as long as the controller.
    controller._signal_sockets = (reader, writer, notifier)


# ---------------------------------------------------------------- main


def main(argv=None):
    parser = argparse.ArgumentParser(description="Pocket Acorn")
    parser.add_argument("--background", action="store_true")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--settings", action="store_true")
    parser.add_argument("--quit", action="store_true")
    args = parser.parse_args(argv)

    services = platform_services.current()
    services.before_app()

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Pocket Acorn")
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(ASSETS / "acorn.svg")))

    lock = QLockFile(lock_path())
    lock.setStaleLockTime(0)  # Stale only when its process is gone.

    if not lock.tryLock(200):
        command = (
            "quit" if args.quit
            else "settings" if args.settings
            else "show" if args.show
            else "ping"
        )

        # The running instance may still be starting its channel.
        for _ in range(15):
            if send_command(command):
                return 0
            time.sleep(0.2)

        print("Pocket Acorn is already running.", file=sys.stderr)
        return 0

    if args.quit:
        return 0

    services.after_app()
    pocket_queue.ensure_inbox(INBOX)

    controller = PocketAcorn(app, services)

    if os.name != "nt":
        install_signal_handlers(controller)

    if args.settings:
        controller.window.open_settings()
    elif args.show:
        controller.window.toggle()

    try:
        return app.exec()
    finally:
        lock.unlock()


if __name__ == "__main__":
    sys.exit(main())
