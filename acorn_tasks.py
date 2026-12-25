from pathlib import Path
import json
import os
import tempfile
import uuid

from PySide6.QtCore import (
    Qt, QObject, QEvent, QTimer, QSize
)
from PySide6.QtGui import QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QLabel,
    QPushButton, QLineEdit, QCheckBox,
    QVBoxLayout, QHBoxLayout, QScrollArea,
    QWidget, QTextEdit, QPlainTextEdit,
    QAbstractSpinBox, QComboBox,
    QKeySequenceEdit, QMessageBox
)


ROOT = Path(__file__).resolve().parent
TASK_FILE = ROOT / "acorn_tasks.json"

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
        row = QHBoxLayout()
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

        self.layout.addLayout(row)



class ClickableTaskRow(QWidget):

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

        self.resize(720, 560)

        self.heading(
            "The little list",
            "Things to do, one acorn at a time."
        )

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
        self.category_entry.setMaximumWidth(190)

        self.category_entry.addItem("")
        self.category_entry.lineEdit().setPlaceholderText(
            "Category (optional)"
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

        done = QPushButton("Done")
        done.setObjectName("primary")
        done.clicked.connect(self.accept)

        footer.addWidget(done)

        self.layout.addLayout(footer)

        self.refresh()

    def refresh(self):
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

        selected_category = self.category_entry.currentText()

        self.category_entry.blockSignals(True)
        self.category_entry.clear()
        self.category_entry.addItem("")
        self.category_entry.addItems(
            sorted(
                (c for c in categories if c),
                key=str.casefold
            )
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

            heading = QPushButton(
                ("▸ " if collapsed else "▾ ")
                + (category or "Inbox")
                + f"  ({remaining}/{len(members)})"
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

    def toggle_category(self, category):
        if category in self.collapsed_categories:
            self.collapsed_categories.remove(category)
        else:
            self.collapsed_categories.add(category)

        self.refresh()

    def update_task(self, ident, **changes):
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

        names = sorted(
            {
                str(t.get("category") or "").strip()
                for t in self.manager.tasks
            } - {""},
            key=str.casefold
        )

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
        if self.manager.clear_completed():
            super().done(result)


class QuickCapture(TaskDialog):

    def __init__(self, manager):
        super().__init__(manager)

        self.setFixedWidth(510)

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

        hint = QLabel(
            "Enter to add   ·   Esc to dismiss"
        )
        hint.setObjectName("taskCaption")

        self.layout.addWidget(hint)

        self.adjustSize()

    def submit(self):
        if self.manager.add(self.entry.text()):
            self.accept()


class AcornTasks(QObject):

    def __init__(self, owner):
        super().__init__(owner)

        self.owner = owner
        self.tasks = []
        self.list_dialog = None
        self.capture_dialog = None
        self.storage_error = None

        self.load()

        QApplication.instance().installEventFilter(
            self
        )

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
            atomic_json(TASK_FILE, tasks)
        except OSError as exc:
            self.warn(
                "The task list could not be saved.\n\n"
                + str(exc)
            )
            return False

        self.tasks = tasks
        return True

    def add(self, text, category=""):
        text = text.strip()

        if not text:
            return False

        updated = self.tasks + [{
            "id": uuid.uuid4().hex,
            "text": text,
            "done": False,
            "category": category.strip()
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

        def finished(*_):
            self.list_dialog = None
            dialog.deleteLater()

        dialog.finished.connect(finished)

        dialog.center()
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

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
