"""Floating, project-aware Little List for Acorn."""

from PySide6.QtCore import (
    Qt, QEvent, QPoint, QSize, QTimer
)
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QWidget, QFrame, QLabel,
    QPushButton, QCheckBox, QLineEdit,
    QVBoxLayout, QHBoxLayout, QScrollArea,
    QSizeGrip
)

from acorn_tasks import STYLE, ROOT


class ProjectTaskPanel(QFrame):

    def __init__(self, owner, host):
        super().__init__(host)

        self.owner = owner
        self.host = host
        self.manager = owner.tasks
        self.settings = owner.settings

        self.project_id = None
        self.signature = None
        self.drag_origin = None
        self.drag_position = None
        self.dragged = False

        self.collapsed = self.settings.value(
            "project_tasks_collapsed",
            True,
            type=bool
        )

        self.expanded_size = self.settings.value(
            "project_tasks_size",
            QSize(350, 400)
        )

        self.setObjectName("taskPanel")
        self.setStyleSheet(STYLE)

        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(12, 10, 12, 10)
        self.outer.setSpacing(9)

        # Shared draggable header.

        self.header = QWidget(self)
        self.header.setCursor(
            Qt.CursorShape.OpenHandCursor
        )

        header_row = QHBoxLayout(self.header)
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(7)

        self.emblem = QLabel()
        self.emblem.setPixmap(
            QIcon(
                str(ROOT / "assets" / "acorn.svg")
            ).pixmap(30, 30)
        )

        self.heading = QLabel()
        self.heading.setStyleSheet(
            "font-family: Georgia;"
            "font-size: 17px;"
            "font-weight: bold;"
            "color: #40583a;"
        )

        for label in (self.emblem, self.heading):
            label.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents
            )

        header_row.addWidget(self.emblem)
        header_row.addWidget(self.heading, 1)

        self.collapse_button = QPushButton("−")
        self.collapse_button.setFixedSize(27, 27)
        self.collapse_button.setStyleSheet(
            "padding: 0; font-size: 18px;"
        )
        self.collapse_button.setToolTip(
            "Collapse project tasks"
        )
        self.collapse_button.clicked.connect(
            self.toggle_collapsed
        )

        header_row.addWidget(self.collapse_button)

        self.outer.addWidget(self.header)

        self.header.installEventFilter(self)
        self.host.installEventFilter(self)

        # Expanded content.

        self.body = QWidget(self)
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(8)

        self.count = QLabel()
        self.count.setObjectName("taskCaption")
        body_layout.addWidget(self.count)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.contents = QWidget()
        self.contents.setObjectName("taskContents")

        self.rows = QVBoxLayout(self.contents)
        self.rows.setContentsMargins(0, 2, 4, 2)
        self.rows.setSpacing(6)

        self.scroll.setWidget(self.contents)
        body_layout.addWidget(self.scroll, 1)

        entry_row = QHBoxLayout()

        self.entry = QLineEdit()
        self.entry.setPlaceholderText(
            "Add project task..."
        )
        self.entry.returnPressed.connect(self.add_task)

        self.add_button = QPushButton("+")
        self.add_button.setFixedWidth(32)
        self.add_button.setStyleSheet(
            "padding: 6px;"
        )
        self.add_button.setToolTip("Add project task")
        self.add_button.clicked.connect(self.add_task)

        self.add_button.setEnabled(False)

        self.entry.textChanged.connect(
            lambda text: self.add_button.setEnabled(
                bool(text.strip())
            )
        )

        entry_row.addWidget(self.entry, 1)
        entry_row.addWidget(self.add_button)

        body_layout.addLayout(entry_row)

        footer = QHBoxLayout()

        full_list = QPushButton("Full Little List")
        full_list.setStyleSheet(
            "padding: 4px 8px; font-size: 11px;"
        )
        full_list.clicked.connect(
            self.manager.show_list
        )

        footer.addWidget(full_list)
        footer.addStretch()

        self.grip = QSizeGrip(self)
        self.grip.setToolTip("Resize project tasks")
        footer.addWidget(self.grip)

        body_layout.addLayout(footer)
        self.outer.addWidget(self.body, 1)

        self.manager.tasks_changed.connect(
            self.refresh_context
        )

        self.apply_collapsed_state()

        position = self.settings.value(
            "project_tasks_position"
        )

        if isinstance(position, QPoint):
            self.move(position)
        else:
            self.move(
                max(8, host.width() - self.width() - 16),
                max(8, host.height() - self.height() - 16)
            )

        self.hide()

    def active_project(self):
        if getattr(self.owner, "trash", False):
            return None

        ident = getattr(
            self.owner, "current_folder", None
        )

        if ident not in self.manager.projects():
            return None

        return ident

    def refresh_context(self, *_):
        ident = self.active_project()

        if ident is None:
            self.project_id = None
            self.signature = None
            self.hide()
            return

        if ident != self.project_id:
            self.entry.clear()
            self.project_id = ident
            self.signature = None

        name = self.manager.projects()[ident]
        tasks = self.manager.project_tasks(ident)

        remaining = sum(
            not task["done"] for task in tasks
        )

        self.heading.setText(
            str(remaining) if self.collapsed else name
        )

        self.header.setToolTip(
            f"{name}: {remaining} tasks remaining"
            + (
                "\nClick to expand; drag to move."
                if self.collapsed
                else "\nDrag to move."
            )
        )

        self.count.setText(
            f"{remaining} remaining"
            f"  ·  {len(tasks) - remaining} completed"
        )

        signature = (
            ident,
            name,
            tuple(
                (t["id"], t["text"], t["done"])
                for t in tasks
            )
        )

        if signature != self.signature:
            self.signature = signature
            self.rebuild_rows(tasks)

        self.show()
        self.clamp_position()
        self.raise_()

    def rebuild_rows(self, tasks):
        scrollbar = self.scroll.verticalScrollBar()
        position = scrollbar.value()

        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

        if not tasks:
            empty = QLabel(
                "No project tasks yet.\n"
                "A little room to breathe."
            )
            empty.setAlignment(
                Qt.AlignmentFlag.AlignCenter
            )
            empty.setWordWrap(True)
            empty.setStyleSheet(
                "color: #87937d;"
                "font-family: Georgia;"
                "font-style: italic;"
                "padding: 14px;"
            )
            self.rows.addWidget(empty)

        for task in tasks:
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(2, 4, 2, 4)
            layout.setSpacing(8)

            check = QCheckBox()
            check.setChecked(task["done"])
            check.setAccessibleName(task["text"])
            check.setCursor(
                Qt.CursorShape.PointingHandCursor
            )

            label = QLabel(task["text"])
            label.setTextFormat(
                Qt.TextFormat.PlainText
            )
            label.setWordWrap(True)

            font = label.font()
            font.setStrikeOut(task["done"])
            label.setFont(font)

            if task["done"]:
                label.setStyleSheet(
                    "color: #929c88;"
                )

            check.toggled.connect(
                lambda checked, ident=task["id"],
                control=check:
                    self.set_checked(
                        ident, checked, control
                    )
            )

            layout.addWidget(
                check, 0,
                Qt.AlignmentFlag.AlignTop
            )
            layout.addWidget(label, 1)

            self.rows.addWidget(row)

        self.rows.addStretch(1)

        QTimer.singleShot(
            0, lambda: scrollbar.setValue(position)
        )

    def set_checked(self, ident, checked, control):
        if not self.manager.set_checked(
            ident, checked
        ):
            previous = control.blockSignals(True)
            control.setChecked(not checked)
            control.blockSignals(previous)

    def add_task(self):
        ident = self.active_project()

        if ident is None:
            return

        store = self.manager.folders

        if store is None:
            return

        category = store.name_for_project(ident)

        if not category:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.information(
                self,
                "No linked Little List folder",
                "Link a Little List folder to this project "
                "before adding project tasks."
            )
            return

        if self.manager.add(
            self.entry.text(),
            category=category
        ):
            self.entry.clear()
            self.entry.setFocus()

    def apply_collapsed_state(self):
        if self.collapsed:
            self.body.hide()
            self.collapse_button.hide()
            self.setMinimumSize(0, 0)
            self.setMaximumSize(100, 52)
            self.resize(88, 52)

            self.header.setCursor(
                Qt.CursorShape.PointingHandCursor
            )
        else:
            self.setMaximumSize(
                16777215, 16777215
            )
            self.setMinimumSize(230, 210)
            self.body.show()
            self.collapse_button.show()

            self.resize(self.expanded_size)

            self.header.setCursor(
                Qt.CursorShape.OpenHandCursor
            )

    def toggle_collapsed(self):
        if not self.collapsed:
            self.expanded_size = self.size()

        self.collapsed = not self.collapsed

        self.apply_collapsed_state()
        self.refresh_context()
        self.save_state()

    def clamp_position(self):
        if self.collapsed:
            width = min(88, self.host.width())
            height = min(52, self.host.height())
            self.resize(width, height)
        else:
            width = min(
                self.width(),
                max(230, self.host.width() - 12)
            )
            height = min(
                self.height(),
                max(210, self.host.height() - 12)
            )
            self.resize(width, height)

        x = max(
            0,
            min(
                self.x(),
                self.host.width() - self.width()
            )
        )

        y = max(
            0,
            min(
                self.y(),
                self.host.height() - self.height()
            )
        )

        self.move(x, y)

    def save_state(self):
        if not self.collapsed:
            self.expanded_size = self.size()

        self.settings.setValue(
            "project_tasks_size",
            self.expanded_size
        )

        self.settings.setValue(
            "project_tasks_position",
            self.pos()
        )

        self.settings.setValue(
            "project_tasks_collapsed",
            self.collapsed
        )

    def eventFilter(self, watched, event):
        kind = event.type()

        if watched is self.host:
            if kind == QEvent.Type.Resize:
                QTimer.singleShot(
                    0, self.clamp_position
                )

            return False

        if watched is not self.header:
            return False

        if kind == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton:
                self.drag_origin = (
                    event.globalPosition().toPoint()
                )
                self.drag_position = self.pos()
                self.dragged = False
                return True

        elif kind == QEvent.Type.MouseMove:
            if self.drag_origin is not None:
                delta = (
                    event.globalPosition().toPoint()
                    - self.drag_origin
                )

                if (
                    delta.manhattanLength()
                    >= QApplication.startDragDistance()
                ):
                    self.dragged = True

                if self.dragged:
                    self.move(
                        self.drag_position + delta
                    )
                    self.clamp_position()

                return True

        elif kind == QEvent.Type.MouseButtonRelease:
            if self.drag_origin is not None:
                was_dragged = self.dragged
                self.drag_origin = None
                self.drag_position = None

                if self.collapsed and not was_dragged:
                    self.toggle_collapsed()

                self.save_state()
                return True

        return False
