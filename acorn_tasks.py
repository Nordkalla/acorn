from pathlib import Path
import json
import os
import tempfile
import uuid

from PySide6.QtCore import (
    Qt, QObject, QEvent, QTimer, QSize, QSettings, Signal,
    QFileSystemWatcher
)
from PySide6.QtGui import QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QLabel,
    QPushButton, QLineEdit, QCheckBox,
    QVBoxLayout, QHBoxLayout, QScrollArea,
    QWidget, QTextEdit, QPlainTextEdit,
    QAbstractSpinBox, QComboBox,
    QKeySequenceEdit, QMessageBox, QSizeGrip, QMenu
)


import acorn_pocket_queue as pocket_queue


ROOT = Path(__file__).resolve().parent
TASK_FILE = ROOT / "acorn_tasks.json"

# Pocket Acorn's capture queue; Acorn is its only consumer.
POCKET_INBOX = ROOT / "pocket_inbox"

STYLE = """
QFrame#taskPanel {
    background: #f8f6eb;
    border: 1px solid #c6d2bc;
    border-radius: 18px;
}

QLabel {
    background: transparent;
    border: none;
    color: #40583a;
}

QLabel#taskHeading {
    font-family: Georgia;
    font-size: 24px;
    color: #40583a;
}

QLabel#taskCaption {
    font-size: 12px;
    color: #87937d;
}

QPushButton {
    background: #dfe8d6;
    color: #40583a;
    border: 1px solid #c6d2bc;
    border-radius: 9px;
    padding: 8px 14px;
}

QPushButton:hover {
    background: #cfdec5;
}

QPushButton:pressed {
    background: #bdcfae;
}

QPushButton#primary {
    background: #526b48;
    color: #ffffff;
    border: none;
}

QPushButton#primary:hover {
    background: #627c57;
}

QLineEdit {
    background: #fffdf7;
    color: #354832;
    border: 1px solid #c5d2bc;
    border-radius: 10px;
    padding: 10px 12px;
    selection-background-color: #c6d8ba;
}

QLineEdit:focus {
    border: 1px solid #819b73;
}

QScrollArea {
    background: transparent;
    border: none;
}

QWidget#taskContents {
    background: transparent;
}

QCheckBox {
    color: #40583a;
    spacing: 10px;
}

QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border: 1px solid #a5b69a;
    border-radius: 5px;
    background: #fffdf7;
}

QCheckBox::indicator:checked {
    background: #819b73;
    border: 1px solid #718b65;
    image: url("{check_icon}");
}

QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 0;
}

QScrollBar::handle:vertical {
    background: #b8c9ad;
    border-radius: 3px;
    min-height: 25px;
}

QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {
    height: 0;
}
""".replace(
    "{check_icon}",
    (ROOT / "assets" / "task_check.svg").as_posix()
)


def atomic_json(path, data):
    fd, temporary = tempfile.mkstemp(
        prefix=".acorn-tasks-",
        dir=path.parent
    )

    try:
        with os.fdopen(
            fd, "w", encoding="utf-8"
        ) as stream:
            json.dump(
                data,
                stream,
                ensure_ascii=False,
                indent=2
            )
            stream.flush()
            os.fsync(stream.fileno())

        os.replace(temporary, path)

    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class DragHeader(QWidget):
    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.drag_offset = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_offset = (
                event.globalPosition().toPoint()
                - self.dialog.frameGeometry().topLeft()
            )
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            self.drag_offset is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            self.dialog.move(
                event.globalPosition().toPoint()
                - self.drag_offset
            )
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.drag_offset = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)


class TaskDialog(QDialog):

    def __init__(self, manager):
        super().__init__(manager.owner)

        self.manager = manager

        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
        )

        self.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground
        )

        self.setStyleSheet(STYLE)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.panel = QFrame()
        self.panel.setObjectName("taskPanel")

        outer.addWidget(self.panel)

        self.layout = QVBoxLayout(self.panel)
        self.layout.setContentsMargins(22, 20, 22, 20)
        self.layout.setSpacing(14)

    def center(self):
        rect = self.manager.owner.frameGeometry()
        self.move(
            rect.center() - self.rect().center()
        )

    def heading(self, title, subtitle):
        header = DragHeader(self)
        row = QHBoxLayout(header)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)

        emblem = QLabel()
        emblem.setPixmap(
            QIcon(
                str(ROOT / "assets" / "acorn.svg")
            ).pixmap(40, 40)
        )

        row.addWidget(emblem)

        text = QVBoxLayout()
        text.setSpacing(2)

        heading = QLabel(title)
        heading.setObjectName("taskHeading")

        caption = QLabel(subtitle)
        caption.setObjectName("taskCaption")

        text.addWidget(heading)
        text.addWidget(caption)

        row.addLayout(text, 1)

        close = QPushButton()
        close.setIcon(
            QIcon(str(ROOT / "assets" / "task_close.svg"))
        )
        close.setIconSize(QSize(14, 14))
        close.setFixedSize(30, 30)
        close.setAccessibleName("Close")
        close.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        close.setStyleSheet("""
            QPushButton {
                background: #dfe8d6;
                border: 1px solid #c6d2bc;
                border-radius: 9px;
                padding: 0;
            }
            QPushButton:hover {
                background: #cfdec5;
            }
            QPushButton:pressed {
                background: #bdcfae;
            }
        """)
        close.setToolTip("Close")
        close.clicked.connect(self.reject)

        row.addWidget(
            close, 0,
            Qt.AlignmentFlag.AlignTop
        )

        for label in (emblem, heading, caption):
            label.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents
            )

        self.layout.addWidget(header)



from acorn_task_drag import (
    TaskDragHandle,
    TaskDropMixin,
    CategoryDropButton
)


class ClickableTaskRow(TaskDropMixin, QWidget):

    def __init__(self):
        super().__init__()

        self.checkbox = None

        self.setObjectName("clickableTaskRow")

        self.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground
        )

        self.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        self.setStyleSheet("""
            QWidget#clickableTaskRow {
                background: transparent;
                border-radius: 8px;
            }

            QWidget#clickableTaskRow:hover {
                background: #e8eddf;
            }

            QWidget#clickableTaskRow QCheckBox,
            QWidget#clickableTaskRow QCheckBox:hover,
            QWidget#clickableTaskRow QLabel,
            QWidget#clickableTaskRow QLabel:hover {
                background: transparent;
                border: none;
            }
        """)

    def mouseReleaseEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(
                event.position().toPoint()
            )
            and self.checkbox is not None
        ):
            self.checkbox.click()
            event.accept()
            return

        super().mouseReleaseEvent(event)


class LittleList(TaskDialog):

    def __init__(self, manager):
        super().__init__(manager)

        self.collapsed_categories = set()

        self.settings = QSettings(
            "Acorn", "DevelopmentNotebook"
        )

        self.setMinimumSize(420, 320)
        self.resize(720, 560)
        self.setWindowTitle("The little list")

        self.heading(
            "The little list",
            "Things to do, one acorn at a time."
        )

        folder_toolbar = QHBoxLayout()

        folder_caption = QLabel("Your folders")
        folder_caption.setObjectName("taskCaption")

        folder_toolbar.addWidget(folder_caption, 1)

        new_folder = QPushButton("+ Folder")
        new_folder.setToolTip(
            "Create an independent or linked folder"
        )
        new_folder.clicked.connect(self.create_folder)

        folder_toolbar.addWidget(new_folder)
        self.layout.addLayout(folder_toolbar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.contents = QWidget()
        self.contents.setObjectName("taskContents")

        self.rows = QVBoxLayout(self.contents)
        self.rows.setContentsMargins(2, 4, 6, 4)
        self.rows.setSpacing(8)

        self.scroll.setWidget(self.contents)
        self.layout.addWidget(self.scroll, 1)

        entry_row = QHBoxLayout()

        self.entry = QLineEdit()
        self.entry.setPlaceholderText(
            "Something to do..."
        )
        self.entry.returnPressed.connect(self.add_task)

        add = QPushButton("+")
        add.setFixedWidth(40)
        add.clicked.connect(self.add_task)

        self.category_entry = QComboBox()
        self.category_entry.setEditable(True)
        self.category_entry.setMinimumWidth(130)
        self.category_entry.setMaximumWidth(260)

        self.category_entry.addItem("")
        self.category_entry.lineEdit().setPlaceholderText(
            "Project / category"
        )

        self.category_entry.setToolTip(
            "Choose an existing category or type a new one"
        )

        entry_row.addWidget(self.entry, 1)
        entry_row.addWidget(self.category_entry)
        entry_row.addWidget(add)

        self.layout.addLayout(entry_row)

        footer = QHBoxLayout()

        self.count = QLabel()
        self.count.setObjectName("taskCaption")

        footer.addWidget(self.count, 1)

        copy_button = QPushButton("Copy list")
        copy_button.setToolTip(
            "Copy tasks as Markdown or plain text"
        )

        copy_menu = QMenu(copy_button)

        for label, markdown, incomplete in (
            ("Markdown checklist", True, False),
            ("Plain text", False, False),
            ("Incomplete tasks as Markdown", True, True),
            ("Incomplete tasks as plain text", False, True),
        ):
            copy_menu.addAction(
                label,
                lambda checked=False, m=markdown, i=incomplete:
                    self.copy_list(m, i)
            )

        copy_button.setMenu(copy_menu)
        footer.addWidget(copy_button)

        done = QPushButton("Done")
        done.setObjectName("primary")
        done.clicked.connect(self.accept)

        footer.addWidget(done)

        grip = QSizeGrip(self)
        grip.setToolTip("Drag to resize the Little List")
        footer.addWidget(
            grip, 0, Qt.AlignmentFlag.AlignBottom
        )

        self.layout.addLayout(footer)

        self.refresh()
        self.disable_default_buttons()

    def disable_default_buttons(self):
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
            button.setDefault(False)

    def keyPressEvent(self, event):
        if event.key() in (
            Qt.Key.Key_Return, Qt.Key.Key_Enter
        ):
            if self.entry.hasFocus():
                self.add_task()
            event.accept()
            return

        super().keyPressEvent(event)

    def copy_list(self, markdown=True, incomplete=False):
        groups = {}

        for task in self.manager.tasks:
            if incomplete and task["done"]:
                continue

            category = str(
                task.get("category") or ""
            ).strip()

            groups.setdefault(category, []).append(task)

        lines = []

        if markdown:
            lines.extend(["# The Little List", ""])
        else:
            lines.extend(["The Little List", ""])

        for category in sorted(
            groups, key=lambda c: (bool(c), c.casefold())
        ):
            name = category or "Inbox"

            lines.append(
                "## " + name if markdown else name
            )
            lines.append("")

            for task in groups[category]:
                if markdown:
                    prefix = (
                        "- [x] " if task["done"]
                        else "- [ ] "
                    )
                else:
                    prefix = (
                        "✓ " if task["done"]
                        else "• "
                    )

                text = task["text"].replace(
                    chr(10), chr(10) + "  "
                )

                lines.append(prefix + text)

            lines.append("")

        QApplication.clipboard().setText(
            chr(10).join(lines).rstrip()
        )

    def restore_window_geometry(self):
        geometry = self.settings.value(
            "little_list_geometry"
        )

        if geometry is None:
            self.center()
            return

        if not self.restoreGeometry(geometry):
            self.center()
            return

        screens = QApplication.screens()
        frame = self.frameGeometry()

        visible = any(
            screen.availableGeometry()
            .intersected(frame).width() >= 100
            and screen.availableGeometry()
            .intersected(frame).height() >= 80
            for screen in screens
        )

        if not visible:
            self.center()

    def save_window_geometry(self):
        self.settings.setValue(
            "little_list_geometry",
            self.saveGeometry()
        )
        self.settings.sync()

    def refresh(self):
        scroll_position = (
            self.scroll.verticalScrollBar().value()
        )

        while self.rows.count():
            item = self.rows.takeAt(0)

            if item.widget():
                item.widget().deleteLater()

        if not self.manager.tasks:
            empty = QLabel(
                "Nothing left to do.\n"
                "The squirrel may nap."
            )

            empty.setAlignment(
                Qt.AlignmentFlag.AlignCenter
            )

            empty.setStyleSheet(
                "color: #87937d;"
                "font-family: Georgia;"
                "font-style: italic;"
                "padding: 30px;"
            )

            self.rows.addWidget(empty)

        categories = {}

        for task in self.manager.tasks:
            category = str(task.get("category") or "").strip()
            categories.setdefault(category, []).append(task)

        categories.setdefault("", [])

        for name in self.manager.category_names():
            categories.setdefault(name, [])

        selected_category = self.category_entry.currentText()

        self.category_entry.blockSignals(True)
        self.category_entry.clear()
        self.category_entry.addItem("")
        self.category_entry.addItems(
            self.manager.category_names()
        )
        self.category_entry.setEditText(selected_category)
        self.category_entry.blockSignals(False)

        grouped = []

        for category in sorted(
            categories,
            key=lambda c: (bool(c), c.casefold())
        ):
            members = categories[category]

            collapsed = (
                category in self.collapsed_categories
            )

            remaining = sum(
                not task["done"] for task in members
            )

            heading = CategoryDropButton(
                ("▸ " if collapsed else "▾ ")
                + (category or "Inbox")
                + f"  ({remaining}/{len(members)})",
                category,
                self.move_task_by_drag
            )

            heading.setStyleSheet(
                "QPushButton {"
                "text-align: left;"
                "font-weight: bold;"
                "background: #e4eadf;"
                "border: none;"
                "border-radius: 7px;"
                "padding: 8px 10px;"
                "color: #526d4c;"
                "}"
                "QPushButton:hover {"
                "background: #d3dfca;"
                "}"
            )

            heading.clicked.connect(
                lambda checked=False, c=category:
                    self.toggle_category(c)
            )

            if category:
                linked = (
                    self.manager.project_for_category(
                        category
                    ) is not None
                )

                wrapper = QWidget()
                header_row = QHBoxLayout(wrapper)
                header_row.setContentsMargins(0, 0, 0, 0)
                header_row.setSpacing(4)

                header_row.addWidget(heading, 1)

                indicator = QLabel(
                    "↔" if linked else "○"
                )
                indicator.setToolTip(
                    "Linked to notebook"
                    if linked else "Little List only"
                )

                indicator.setStyleSheet(
                    "color: #71896a; font-size: 17px;"
                )

                header_row.addWidget(indicator)

                options = QPushButton("⋯")
                options.setFixedSize(30, 30)
                options.setToolTip("Folder options")

                options.clicked.connect(
                    lambda checked=False, c=category, b=options:
                        self.folder_menu(c, b)
                )

                header_row.addWidget(options)
                grouped.append(("heading", wrapper))

            else:
                grouped.append(("heading", heading))

            if not collapsed:
                grouped.extend(
                    ("task", task) for task in members
                )

        for kind, value in grouped:
            if kind == "heading":
                self.rows.addWidget(value)
                continue

            task = value
            row = ClickableTaskRow()

            row.configure_drop(
                self.move_task_by_drag,
                str(task.get("category") or "").strip(),
                task["id"]
            )

            row.setContextMenuPolicy(
                Qt.ContextMenuPolicy.CustomContextMenu
            )

            row.customContextMenuRequested.connect(
                lambda pos, r=row, t=task:
                    self.task_menu(r, pos, t)
            )

            layout = QHBoxLayout(row)
            layout.setContentsMargins(4, 5, 4, 5)
            layout.setSpacing(10)

            check = QCheckBox()
            check.setAutoFillBackground(False)
            check.setStyleSheet(
                "QCheckBox { background: transparent; }"
                "QCheckBox:hover { background: transparent; }"
            )
            row.checkbox = check

            check.setCursor(
                Qt.CursorShape.PointingHandCursor
            )

            check.setChecked(task["done"])
            check.setAccessibleName(task["text"])

            label = QLabel(task["text"])
            label.setTextFormat(
                Qt.TextFormat.PlainText
            )
            label.setWordWrap(True)

            label.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents
            )

            self.style_task(label, task["done"])

            check.toggled.connect(
                lambda checked,
                ident=task["id"],
                target=label,
                control=check:
                    self.toggle(
                        ident, checked, target, control
                    )
            )

            handle = TaskDragHandle(task["id"])

            layout.addWidget(
                handle, 0,
                Qt.AlignmentFlag.AlignTop
            )

            layout.addWidget(
                check, 0,
                Qt.AlignmentFlag.AlignTop
            )

            layout.addWidget(label, 1)

            more = QPushButton("⋯")
            more.setFixedSize(30, 26)
            more.setToolTip("Task actions")

            more.setCursor(
                Qt.CursorShape.PointingHandCursor
            )

            more.setStyleSheet(
                "QPushButton {"
                "background: transparent;"
                "border: none;"
                "color: #71836a;"
                "font-size: 20px;"
                "padding: 0;"
                "}"
                "QPushButton:hover {"
                "background: #e4eadf;"
                "border-radius: 5px;"
                "}"
            )

            more.clicked.connect(
                lambda checked=False, r=row, t=task:
                    self.task_menu(
                        r, r.rect().bottomRight(), t
                    )
            )

            layout.addWidget(more)

            self.rows.addWidget(row)

        self.rows.addStretch(1)
        self.update_count()
        self.disable_default_buttons()

        QTimer.singleShot(
            0,
            lambda: self.scroll.verticalScrollBar().setValue(
                scroll_position
            )
        )

    def create_folder(self):
        from acorn_folders import FolderDialog

        if self.manager.storage_error:
            self.manager.warn(self.manager.storage_error)
            return

        dialog = FolderDialog(self)

        if not dialog.exec():
            return

        name = dialog.name.text().strip()
        store = self.manager.folders

        if store.find(name) is not None:
            QMessageBox.warning(
                self, "Folder exists",
                "A folder with that name already exists."
            )
            return

        try:
            ident = None

            if dialog.linked.isChecked():
                ident = self.manager.owner.ensure_task_project(
                    name
                )

                if store.name_for_project(ident):
                    QMessageBox.warning(
                        self, "Already linked",
                        "That notebook project already has "
                        "a linked Little List folder."
                    )
                    return

            store.records[name] = {
                "project_id": ident
            }

            store.save()

        except Exception as exc:
            store.records.pop(name, None)
            self.manager.warn(str(exc))
            return

        self.manager.sync_projects()
        self.manager.owner.refresh()
        self.refresh()
        self.category_entry.setEditText(name)
        self.entry.setFocus()

    def folder_menu(self, category, button):
        if self.manager.storage_error:
            self.manager.warn(self.manager.storage_error)
            return

        menu = QMenu(self)

        linked = (
            self.manager.project_for_category(category)
            is not None
        )

        menu.addAction(
            "Rename folder...",
            lambda: self.rename_ll_folder(category)
        )

        menu.addAction(
            "Unlink from notebook"
            if linked else "Link to notebook...",
            lambda: self.toggle_folder_link(category)
        )

        menu.addSeparator()

        menu.addAction(
            "Delete Little List folder...",
            lambda: self.delete_ll_folder(category)
        )

        menu.exec(
            button.mapToGlobal(
                button.rect().bottomLeft()
            )
        )

    def apply_folder_change(self, records, updated):
        store = self.manager.folders

        previous = {
            name: dict(record)
            for name, record in store.records.items()
        }

        try:
            store.records = records
            store.save()

            if not self.manager.commit(updated):
                raise RuntimeError(
                    "Task changes could not be saved."
                )

        except Exception as exc:
            store.records = previous

            try:
                store.save()
            except Exception as rollback_error:
                self.manager.storage_error = str(
                    rollback_error
                )

            self.manager.warn(str(exc))
            return False

        self.manager.owner.refresh()
        self.refresh()

        return True

    def rename_ll_folder(self, category):
        from PySide6.QtWidgets import QInputDialog

        name, accepted = QInputDialog.getText(
            self,
            "Rename Little List folder",
            "Folder name:",
            text=category
        )

        name = name.strip()

        if not accepted or not name or name == category:
            return

        store = self.manager.folders
        existing = store.find(name)

        if existing is not None and existing != category:
            QMessageBox.warning(
                self, "Folder exists",
                "Choose a different folder name."
            )
            return

        records = {
            key: dict(record)
            for key, record in store.records.items()
        }

        records[name] = records.pop(
            category, {"project_id": None}
        )

        updated = [
            dict(task, category=name)
            if task.get("category") == category
            else dict(task)
            for task in self.manager.tasks
        ]

        if self.apply_folder_change(records, updated):
            if category in self.collapsed_categories:
                self.collapsed_categories.discard(category)
                self.collapsed_categories.add(name)

            self.category_entry.setEditText(name)
            self.refresh()

    def toggle_folder_link(self, category):
        from PySide6.QtWidgets import QInputDialog

        store = self.manager.folders

        records = {
            key: dict(record)
            for key, record in store.records.items()
        }

        ident = store.project_id(category)

        if ident is not None:
            records[category]["project_id"] = None

        else:
            projects = self.manager.projects()

            choices = [
                (fid, name)
                for fid, name in projects.items()
                if not store.name_for_project(fid)
            ]

            labels = [
                "Create or use project: " + category
            ] + [
                name for fid, name in choices
            ]

            selected, accepted = QInputDialog.getItem(
                self,
                "Link folder",
                "Notebook project:",
                labels,
                0,
                False
            )

            if not accepted:
                return

            try:
                index = labels.index(selected)

                if index == 0:
                    ident = (
                        self.manager.owner.ensure_task_project(
                            category
                        )
                    )
                else:
                    ident = choices[index - 1][0]

            except Exception as exc:
                self.manager.warn(str(exc))
                return

            existing = store.name_for_project(ident)

            if existing and existing != category:
                QMessageBox.warning(
                    self, "Already linked",
                    "This project already has a linked folder."
                )
                return

            records[category]["project_id"] = ident

        self.apply_folder_change(
            records,
            [dict(task) for task in self.manager.tasks]
        )

    def delete_ll_folder(self, category):
        answer = QMessageBox.question(
            self,
            "Remove Little List folder?",
            f"Remove {category}?" + chr(10) * 2 +
            "Its tasks will move to Inbox. "
            "Notebook tickets will not be deleted.",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        store = self.manager.folders

        records = {
            key: dict(record)
            for key, record in store.records.items()
        }

        records.pop(category, None)

        updated = [
            dict(task, category="", project_id=None)
            if task.get("category") == category
            else dict(task)
            for task in self.manager.tasks
        ]

        if self.apply_folder_change(records, updated):
            self.collapsed_categories.discard(category)
            self.category_entry.setEditText("")

    def move_task_by_drag(
        self, ident, category, target=None, before=False
    ):
        category = str(category or "").strip()

        original = next(
            (
                task for task in self.manager.tasks
                if task["id"] == ident
            ),
            None
        )

        if original is None or ident == target:
            return

        tasks = [
            dict(task)
            for task in self.manager.tasks
            if task["id"] != ident
        ]

        moved = dict(original)

        if target is not None:
            target_index = next(
                (
                    index
                    for index, task in enumerate(tasks)
                    if task["id"] == target
                ),
                None
            )

            if target_index is None:
                return

            # Use the destination's current category,
            # rather than a potentially stale UI value.
            category = str(
                tasks[target_index].get("category") or ""
            ).strip()

            insertion = (
                target_index
                if before else target_index + 1
            )

        else:
            # Category heading: append after its last task.
            indices = [
                index
                for index, task in enumerate(tasks)
                if str(
                    task.get("category") or ""
                ).strip() == category
            ]

            insertion = (
                indices[-1] + 1
                if indices else len(tasks)
            )

        moved["category"] = category
        moved["project_id"] = (
            self.manager.project_for_category(category)
        )

        tasks.insert(insertion, moved)

        if tasks == self.manager.tasks:
            return

        if self.manager.commit(tasks):
            self.update_count()

    def toggle_category(self, category):
        if category in self.collapsed_categories:
            self.collapsed_categories.remove(category)
        else:
            self.collapsed_categories.add(category)

        self.refresh()

    def update_task(self, ident, **changes):
        if "category" in changes:
            changes["project_id"] = (
                self.manager.project_for_category(
                    changes["category"]
                )
            )

        updated = [
            dict(task, **changes)
            if task["id"] == ident else dict(task)
            for task in self.manager.tasks
        ]

        if self.manager.commit(updated):
            self.refresh()

    def task_menu(self, row, position, task):
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self)

        menu.addAction(
            "Copy task",
            lambda: QApplication.clipboard().setText(
                task["text"]
            )
        )

        menu.addAction(
            "Draft ticket prompt...",
            lambda: self.draft_task(task)
        )

        menu.addSeparator()

        menu.addAction(
            "Edit task...",
            lambda: self.edit_task(task)
        )

        categories = menu.addMenu("Move to category")

        categories.addAction(
            "Inbox (uncategorized)",
            lambda: self.update_task(
                task["id"], category=""
            )
        )

        names = self.manager.category_names()

        for name in names:
            categories.addAction(
                name,
                lambda checked=False, c=name:
                    self.update_task(
                        task["id"], category=c
                    )
            )

        categories.addSeparator()

        categories.addAction(
            "New category...",
            lambda: self.categorize_task(task)
        )

        menu.exec(row.mapToGlobal(position))

    def edit_task(self, task):
        from PySide6.QtWidgets import QInputDialog

        text, accepted = QInputDialog.getMultiLineText(
            self,
            "Edit task",
            "Task:",
            task["text"]
        )

        if accepted and text.strip():
            self.update_task(
                task["id"],
                text=text.strip()
            )

    def categorize_task(self, task):
        from PySide6.QtWidgets import QInputDialog

        category, accepted = QInputDialog.getText(
            self,
            "Task category",
            "Category:",
            text=str(task.get("category") or "")
        )

        if accepted:
            category = category.strip()
            self.collapsed_categories.discard(category)

            self.update_task(
                task["id"],
                category=category
            )

    def draft_task(self, task):
        from acorn_draft import DraftTicket

        dialog = DraftTicket(self.manager.owner)

        # Parent the draft to the Little List so that
        # the modal dialog appears above it.
        dialog.setParent(
            self,
            Qt.WindowType.Dialog
        )

        dialog.setModal(True)

        dialog.project.setText(
            str(task.get("category") or "")
        )

        dialog.idea.setPlainText(task["text"])
        dialog.exec()

    def style_task(self, label, checked):
        font = label.font()
        font.setStrikeOut(checked)
        label.setFont(font)

        label.setStyleSheet(
            "background: transparent; color: #929c88;"
            if checked else
            "background: transparent; color: #40583a;"
        )

    def toggle(self, ident, checked, label, control):
        if self.manager.set_checked(ident, checked):
            self.style_task(label, checked)
            self.update_count()
            QTimer.singleShot(0, self.refresh)
        else:
            previous = control.blockSignals(True)
            control.setChecked(not checked)
            control.blockSignals(previous)

    def update_count(self):
        completed = sum(
            task["done"]
            for task in self.manager.tasks
        )

        remaining = len(
            self.manager.tasks
        ) - completed

        self.count.setText(
            f"{remaining} remaining"
            f"  ·  {completed} completed"
        )

    def add_task(self):
        category = self.category_entry.currentText().strip()

        self.collapsed_categories.discard(category)

        if self.manager.add(
            self.entry.text(),
            category=category
        ):
            self.entry.clear()
            self.entry.setFocus()

    def done(self, result):
        self.save_window_geometry()

        if self.manager.clear_completed():
            super().done(result)


class QuickCapture(TaskDialog):

    def __init__(self, manager):
        super().__init__(manager)

        self.setFixedWidth(510)
        self.capture_category = (
            manager.current_project_category()
        )

        self.heading(
            "Quick capture",
            "A little thought before it gets away."
        )

        self.entry = QLineEdit()
        self.entry.setPlaceholderText(
            "What needs doing?"
        )

        self.entry.returnPressed.connect(
            self.submit
        )

        self.layout.addWidget(self.entry)

        destination = (
            self.capture_category or "Inbox"
        )

        hint = QLabel(
            f"Adding to: {destination} · Enter to add · Esc to dismiss"
        )
        hint.setObjectName("taskCaption")

        self.layout.addWidget(hint)

        self.adjustSize()

    def submit(self):
        if self.manager.add(
            self.entry.text(),
            category=self.capture_category
        ):
            self.accept()


class AcornTasks(QObject):
    tasks_changed = Signal()

    def projects(self):
        return self.owner.task_projects()

    def category_names(self):
        names = {
            str(task.get("category") or "").strip()
            for task in self.tasks
        }

        if self.folders is not None:
            names.update(self.folders.names())

        names.discard("")
        return sorted(names, key=str.casefold)

    def project_for_category(self, category):
        if self.folders is None:
            return None

        return self.folders.project_id(category)

    def normalize_task(self, task):
        result = dict(task)

        category = str(
            result.get("category") or ""
        ).strip()

        if self.folders is not None and category:
            category = (
                self.folders.find(category) or category
            )

        result["category"] = category
        result["project_id"] = (
            self.project_for_category(category)
        )

        return result

    def sync_projects(self):
        if self.storage_error:
            return False

        try:
            self.folders.reconcile()
        except Exception as exc:
            self.warn(str(exc))
            return False

        updated = [
            self.normalize_task(task)
            for task in self.tasks
        ]

        if updated != self.tasks:
            if not self.commit(updated):
                return False
        else:
            self.tasks_changed.emit()

        if self.list_dialog is not None:
            self.list_dialog.refresh()

        return True

    def current_project_category(self):
        if (
            getattr(self.owner, "trash", False)
            or self.folders is None
        ):
            return ""

        ident = getattr(
            self.owner, "current_folder", None
        )

        return self.folders.name_for_project(ident)

    def project_tasks(self, project_id):
        if project_id is None:
            return [
                task for task in self.tasks
                if not task.get("category")
                and task.get("project_id") is None
            ]

        return [
            task for task in self.tasks
            if task.get("project_id") == project_id
        ]

    def remaining_count(self):
        return sum(
            not task["done"] for task in self.tasks
        )

    def __init__(self, owner):
        super().__init__(owner)

        self.owner = owner
        self.tasks = []
        self.list_dialog = None
        self.capture_dialog = None
        self.storage_error = None

        self.load()

        from acorn_folders import FolderStore

        self.folders = None

        if not self.storage_error:
            try:
                self.folders = FolderStore(
                    self,
                    ROOT / "acorn_folders.json",
                    atomic_json
                )
            except Exception as exc:
                self.storage_error = (
                    "Folder metadata could not be loaded: "
                    + str(exc)
                )

        self.sync_projects()

        self.setup_pocket_sync()

        QApplication.instance().installEventFilter(
            self
        )

    # Pocket Acorn ----------------------------------------------------

    def setup_pocket_sync(self):
        """Merge Pocket Acorn captures now, and whenever more arrive."""

        self.pocket_merging = False
        self.pocket_failed = False
        self.pocket_failed_ids = set()

        self.pocket_debounce = QTimer(self)
        self.pocket_debounce.setSingleShot(True)
        self.pocket_debounce.setInterval(150)
        self.pocket_debounce.timeout.connect(
            self.merge_pocket_captures
        )

        self.pocket_watcher = QFileSystemWatcher(self)

        try:
            pocket_queue.ensure_inbox(POCKET_INBOX)
            self.pocket_watcher.addPath(str(POCKET_INBOX))
        except OSError:
            pass  # The poll below still notices captures.

        self.pocket_watcher.directoryChanged.connect(
            self.pocket_inbox_changed
        )

        # A safety net in case a file system event goes missing.
        self.pocket_poll = QTimer(self)
        self.pocket_poll.setInterval(4000)
        self.pocket_poll.timeout.connect(self.poll_pocket_inbox)
        self.pocket_poll.start()

        QTimer.singleShot(0, self.merge_pocket_captures)

    def pocket_inbox_changed(self, *_):
        if self.pocket_failed:
            # Only a genuinely new capture is a reason to retry; the
            # captures released by the failed attempt are not.
            try:
                fresh = (
                    pocket_queue.pending_ids(POCKET_INBOX)
                    - self.pocket_failed_ids
                )
            except OSError:
                return

            if not fresh:
                return

            self.pocket_failed = False

        self.pocket_debounce.start()

    def poll_pocket_inbox(self):
        if self.pocket_failed or self.pocket_merging:
            return

        if not self.pocket_watcher.directories():
            try:
                pocket_queue.ensure_inbox(POCKET_INBOX)
                self.pocket_watcher.addPath(str(POCKET_INBOX))
            except OSError:
                pass

        try:
            pending = pocket_queue.has_pending(POCKET_INBOX)
        except OSError:
            return

        if pending:
            self.merge_pocket_captures()

    def merge_pocket_captures(self):
        """Combine queued captures into the Little List.

        Captures are claimed atomically, committed through the normal
        commit path, and only removed from the queue once saved. If
        saving fails they go back to the queue untouched.
        """

        if self.pocket_merging or self.storage_error:
            return False

        self.pocket_merging = True

        try:
            try:
                claims = pocket_queue.claim(POCKET_INBOX)
            except OSError:
                return False

            if not claims:
                return False

            merged, added = pocket_queue.merge(self.tasks, claims)

            if added and not self.commit(merged):
                for item in claims:
                    item.release()

                self.pocket_failed = True
                self.pocket_failed_ids = {
                    item.ident for item in claims
                }
                return False

            for item in claims:
                item.acknowledge()

            return bool(added)

        finally:
            self.pocket_merging = False

    def load(self):
        if not TASK_FILE.exists():
            return

        try:
            data = json.loads(
                TASK_FILE.read_text(encoding="utf-8")
            )

            if not isinstance(data, list):
                raise ValueError("Invalid task list")

            seen = set()

            for task in data:
                if (
                    not isinstance(task, dict)
                    or not isinstance(task.get("id"), str)
                    or not isinstance(task.get("text"), str)
                    or not isinstance(task.get("done"), bool)
                    or task["id"] in seen
                ):
                    raise ValueError("Invalid task entry")

                seen.add(task["id"])

            self.tasks = data

        except Exception as exc:
            self.storage_error = str(exc)

    def warn(self, message):
        QMessageBox.warning(
            self.owner,
            "The little list",
            message
        )

    def commit(self, tasks):
        if self.storage_error:
            self.warn(
                "The existing task file could not be read.\n"
                "It has been left untouched.\n\n"
                + self.storage_error
            )
            return False

        try:
            for task in tasks:
                category = str(
                    task.get("category") or ""
                ).strip()

                if category:
                    self.folders.ensure(category)

        except Exception as exc:
            self.warn(str(exc))
            return False

        tasks = [
            self.normalize_task(task)
            for task in tasks
        ]

        try:
            atomic_json(TASK_FILE, tasks)
        except OSError as exc:
            self.warn(
                "The task list could not be saved.\n\n"
                + str(exc)
            )
            return False

        self.tasks = tasks
        self.tasks_changed.emit()

        if self.list_dialog is not None:
            QTimer.singleShot(
                0, self.refresh_open_list
            )

        return True

    def refresh_open_list(self):
        if self.list_dialog is not None:
            self.list_dialog.refresh()

    def add(self, text, category=""):
        text = text.strip()

        if not text:
            return False

        updated = self.tasks + [{
            "id": uuid.uuid4().hex,
            "text": text,
            "done": False,
            "category": category.strip(),
            "project_id": self.project_for_category(
                category
            )
        }]

        if not self.commit(updated):
            return False

        if self.list_dialog is not None:
            self.list_dialog.refresh()

        return True

    def set_checked(self, ident, checked):
        updated = [
            dict(task, done=checked)
            if task["id"] == ident else dict(task)
            for task in self.tasks
        ]

        return self.commit(updated)

    def clear_completed(self):
        remaining = [
            task for task in self.tasks
            if not task["done"]
        ]

        if len(remaining) == len(self.tasks):
            return True

        return self.commit(remaining)

    def show_list(self):
        if self.storage_error:
            self.warn(self.storage_error)
            return

        if self.list_dialog is not None:
            self.list_dialog.raise_()
            self.list_dialog.activateWindow()
            return

        dialog = LittleList(self)
        self.list_dialog = dialog

        dialog.category_entry.setEditText(
            self.current_project_category()
        )

        def finished(*_):
            self.list_dialog = None
            dialog.deleteLater()

        dialog.finished.connect(finished)

        dialog.restore_window_geometry()
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        dialog.entry.setFocus()

    def quick_capture(self):
        if self.storage_error:
            self.warn(self.storage_error)
            return

        if self.capture_dialog is not None:
            self.capture_dialog.raise_()
            self.capture_dialog.entry.setFocus()
            return

        previous_focus = QApplication.focusWidget()
        previous_window = QApplication.activeWindow()

        dialog = QuickCapture(self)
        self.capture_dialog = dialog

        def finished(*_):
            self.capture_dialog = None
            dialog.deleteLater()

            def restore_focus():
                try:
                    if previous_window is not None:
                        previous_window.activateWindow()

                    if previous_focus is not None:
                        previous_focus.setFocus()
                except RuntimeError:
                    pass

            QTimer.singleShot(0, restore_focus)

        dialog.finished.connect(finished)

        dialog.center()
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        dialog.entry.setFocus()

    def is_text_input(self, widget):
        while widget is not None:
            if isinstance(widget, (
                QLineEdit,
                QTextEdit,
                QPlainTextEdit,
                QAbstractSpinBox,
                QKeySequenceEdit
            )):
                return True

            if (
                isinstance(widget, QComboBox)
                and widget.isEditable()
            ):
                return True

            widget = widget.parentWidget()

        return False

    def eventFilter(self, watched, event):
        if event.type() != QEvent.Type.KeyPress:
            return False

        if event.isAutoRepeat():
            return False

        active = QApplication.activeWindow()

        if active not in (
            self.owner,
            self.list_dialog
        ):
            return False

        if (
            event.key() == Qt.Key.Key_QuoteLeft
            and event.modifiers()
                == Qt.KeyboardModifier.NoModifier
            and not self.is_text_input(
                QApplication.focusWidget()
            )
        ):
            self.quick_capture()
            return True

        return False

    def shutdown(self):
        if self.capture_dialog is not None:
            self.capture_dialog.reject()

        if self.list_dialog is not None:
            self.list_dialog.reject()

        return self.list_dialog is None
