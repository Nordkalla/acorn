from pathlib import Path
import hashlib
import json
import os
import re
import tempfile

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import (
    QPushButton, QMenu, QFileDialog, QMessageBox
)


def safe_name(value, fallback="Untitled"):
    value = re.sub(
        r'[<>:"/\\|?*\x00-\x1f]',
        "_",
        str(value)
    ).strip(" .")

    value = value[:100].rstrip(" .") or fallback

    reserved = {
        "CON", "PRN", "AUX", "NUL",
        *[f"COM{i}" for i in range(1, 10)],
        *[f"LPT{i}" for i in range(1, 10)]
    }

    if value.split(".")[0].upper() in reserved:
        value = "_" + value

    return value


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)

    fd, temp = tempfile.mkstemp(
        prefix=".acorn-",
        dir=path.parent
    )

    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())

        os.replace(temp, path)

    finally:
        if os.path.exists(temp):
            os.unlink(temp)


class AcornLibrary:

    def __init__(self, owner, database):
        self.owner = owner
        self.db = database
        self.settings = QSettings("Acorn", "Acorn")

        self.button = QPushButton("Library")
        self.button.setToolTip(
            "Manage your Markdown library"
        )

        from PySide6.QtGui import QIcon
        from PySide6.QtCore import QSize

        self.button.setText("Library")
        self.button.setIcon(
            QIcon(
                str(
                    Path(__file__).resolve().parent
                    / "assets"
                    / "library.svg"
                )
            )
        )
        self.button.setIconSize(QSize(19, 19))
        self.button.setMinimumHeight(34)

        self.button.setStyleSheet(
            '''
            QPushButton {
                background: #dce6d5;
                border: 1px solid #c5d2bd;
                border-radius: 8px;
                color: #40583a;
                padding: 7px 12px;
                text-align: center;
            }

            QPushButton:hover {
                background: #cfddc6;
            }

            QPushButton:pressed {
                background: #c3d3b8;
            }
            '''
        )

        self.button.clicked.connect(
            self.show_library_menu
        )

        self.timer = QTimer(owner)
        self.timer.setInterval(1500)
        self.timer.timeout.connect(self.sync)
        self.timer.start()

        self.last_error = None
        self._closed = False
        self._syncing = False

    def shutdown(self):
        self.timer.stop()

        try:
            self.sync()
        finally:
            self._closed = True

    def show_library_menu(self):
        from PySide6.QtCore import Qt, QPoint
        from PySide6.QtWidgets import (
            QFrame, QVBoxLayout, QLabel,
            QGraphicsDropShadowEffect
        )
        from PySide6.QtGui import QColor

        previous = getattr(self, "_library_popup", None)

        if previous is not None:
            previous.close()

        popup = QFrame(
            self.button,
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
        )

        self._library_popup = popup

        popup.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground
        )

        popup.setAttribute(
            Qt.WidgetAttribute.WA_DeleteOnClose
        )

        outer = QVBoxLayout(popup)
        outer.setContentsMargins(8, 6, 8, 12)

        panel = QFrame()
        panel.setObjectName("libraryPopup")

        panel.setStyleSheet("""
            QFrame#libraryPopup {
                background: #faf8ef;
                border: 1px solid #cbd7c3;
                border-radius: 13px;
            }

            QLabel {
                background: transparent;
                border: none;
                color: #52664a;
            }

            QPushButton {
                background: transparent;
                border: none;
                border-radius: 7px;
                color: #40583a;
                padding: 9px 12px;
                text-align: left;
            }

            QPushButton:hover {
                background: #e3ebdc;
            }

            QPushButton:pressed {
                background: #d4e0ca;
            }
        """)

        shadow = QGraphicsDropShadowEffect(panel)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(48, 65, 40, 45))
        panel.setGraphicsEffect(shadow)

        outer.addWidget(panel)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(9, 9, 9, 9)
        layout.setSpacing(3)

        heading = QLabel("Acorn's Library")
        heading.setStyleSheet(
            "font-family: Georgia;"
            "font-size: 15px;"
            "font-weight: bold;"
            "padding: 5px 9px;"
        )

        layout.addWidget(heading)

        root = self.root()

        location = QLabel(
            root.name if root else "No directory selected"
        )

        location.setStyleSheet(
            "font-size: 11px;"
            "color: #87937d;"
            "padding: 0px 9px 7px 9px;"
        )

        if root:
            location.setToolTip(str(root))

        layout.addWidget(location)

        actions = [
            ("Open library", self.open_library),
            ("Choose directory", self.choose_directory),
            ("Synchronize now", self.sync)
        ]

        def activate(callback):
            popup.close()
            callback()

        for label, callback in actions:
            button = QPushButton(label)

            button.clicked.connect(
                lambda checked=False, cb=callback:
                    activate(cb)
            )

            layout.addWidget(button)

        popup.destroyed.connect(
            lambda *_: setattr(
                self, "_library_popup", None
            )
        )

        panel.setMinimumWidth(
            max(210, self.button.width())
        )

        popup.adjustSize()

        position = self.button.mapToGlobal(
            QPoint(0, self.button.height())
        )

        popup.move(
            position.x() - 8,
            position.y() - 2
        )

        popup.show()

    def root(self):
        value = self.settings.value(
            "library/directory", ""
        )

        return Path(value) if value else None

    def choose_directory(self):
        self.owner.save(refresh=False)

        selected = QFileDialog.getExistingDirectory(
            self.owner,
            "Choose Acorn's library",
            str(self.root() or Path.home() / "Documents")
        )

        if not selected:
            return

        root = Path(selected)

        if root.resolve() == Path(__file__).resolve().parent:
            QMessageBox.warning(
                self.owner,
                "Choose another directory",
                "Please keep the library separate "
                "from Acorn's application directory."
            )
            return

        self.settings.setValue(
            "library/directory", str(root)
        )
        self.settings.sync()

        self.sync()

    def open_library(self):
        root = self.root()

        if root is None:
            self.choose_directory()
            root = self.root()

        if root is not None and root.is_dir():
            os.startfile(str(root))

    def safe_path(self, root, relative):
        path = root / relative

        if not path.resolve().is_relative_to(
            root.resolve()
        ):
            raise RuntimeError(
                "Unsafe library path: " + str(relative)
            )

        return path

    def sync(self):
        if self._closed or self._syncing:
            return

        self._syncing = True

        try:
            self._perform_sync()
        finally:
            self._syncing = False

    def _perform_sync(self):
        root = self.root()

        if root is None:
            return

        try:
            self.sync_library(root)
            self.last_error = None

        except Exception as exc:
            message = str(exc)

            if message != self.last_error:
                self.last_error = message

                QMessageBox.warning(
                    self.owner,
                    "Library synchronization",
                    message
                    + "\n\nYour original tickets remain "
                      "in Acorn's database."
                )

    def sync_library(self, root):
        root.mkdir(parents=True, exist_ok=True)

        manifest_path = root / ".acorn-library.json"

        if manifest_path.exists():
            manifest = json.loads(
                manifest_path.read_text(
                    encoding="utf-8"
                )
            )
        else:
            manifest = {"tickets": {}, "folders": []}

        previous = manifest["tickets"]
        current = {}

        folders = self.db.execute(
            "SELECT id, name FROM folders ORDER BY id"
        ).fetchall()

        folder_names = {None: "Unsorted"}
        used_folders = {
            "unsorted", "_trash", "_recovered"
        }

        for folder in folders:
            fid = folder["id"]
            name = safe_name(folder["name"])

            if name.casefold() in used_folders:
                name += f" ({fid})"

            while name.casefold() in used_folders:
                name += "_"

            used_folders.add(name.casefold())
            folder_names[fid] = name

        for name in folder_names.values():
            self.safe_path(root, name).mkdir(
                parents=True, exist_ok=True
            )

        rows = self.db.execute(
            "SELECT * FROM tickets ORDER BY id"
        ).fetchall()

        occupied = set()

        for row in rows:
            tid = str(row["id"])

            folder = folder_names.get(
                row["folder_id"], "Unsorted"
            )

            if row["trashed"]:
                folder = "_Trash/" + folder

            title = safe_name(row["title"])
            relative = f"{folder}/{title}.md"

            old = previous.get(tid)

            def available(candidate):
                if candidate.casefold() in occupied:
                    return False

                target = self.safe_path(
                    root, candidate
                )

                if not target.exists():
                    return True

                return bool(
                    old and
                    old["path"].casefold()
                    == candidate.casefold()
                )

            if not available(relative):
                relative = (
                    f"{folder}/{title} ({tid}).md"
                )

            counter = 2

            while not available(relative):
                relative = (
                    f"{folder}/{title} "
                    f"({tid}-{counter}).md"
                )
                counter += 1

            occupied.add(relative.casefold())

            target = self.safe_path(root, relative)

            data = row["body"].encode("utf-8")
            checksum = digest(data)

            # Preserve external edits before replacing
            # or moving any managed file.

            if old:
                old_path = self.safe_path(
                    root, old["path"]
                )

                if old_path.is_file():
                    old_data = old_path.read_bytes()
                    old_hash = digest(old_data)

                    if old_hash != old["hash"]:
                        recovery = (
                            root / "_Recovered" /
                            f"{tid}-{old_hash[:16]}.md"
                        )

                        if not recovery.exists():
                            atomic_write(
                                recovery, old_data
                            )

            if (
                not target.is_file()
                or digest(target.read_bytes())
                != checksum
            ):
                atomic_write(target, data)

            current[tid] = {
                "path": relative,
                "hash": checksum
            }

        # Remove obsolete managed paths only after
        # every current ticket has been written.

        active_paths = {
            entry["path"].casefold()
            for entry in current.values()
        }

        for tid, old in previous.items():
            if old["path"].casefold() in active_paths:
                continue

            old_path = self.safe_path(
                root, old["path"]
            )

            if not old_path.is_file():
                continue

            data = old_path.read_bytes()

            if digest(data) != old["hash"]:
                recovery = (
                    root / "_Recovered" /
                    f"{tid}-{digest(data)[:16]}.md"
                )

                if not recovery.exists():
                    atomic_write(recovery, data)

            old_path.unlink()

        # Remove obsolete empty project directories.
        # Never recursively delete user files.

        current_folders = list(folder_names.values())

        for name in manifest.get("folders", []):
            if name in current_folders:
                continue

            directory = self.safe_path(root, name)

            if directory.is_dir():
                try:
                    directory.rmdir()
                except OSError:
                    pass

        updated = {
            "version": 1,
            "tickets": current,
            "folders": current_folders
        }

        encoded = json.dumps(
            updated,
            ensure_ascii=False,
            indent=2
        ).encode("utf-8")

        if (
            not manifest_path.exists()
            or manifest_path.read_bytes() != encoded
        ):
            atomic_write(manifest_path, encoded)
