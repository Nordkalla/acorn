"""Acorn Grove: unified project dashboard."""

from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QSignalBlocker, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMessageBox
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout,
    QLineEdit, QComboBox, QCheckBox,
    QScrollArea, QSizePolicy
)


STYLE = """
QWidget#grove {
    background: #fcf9f0;
    color: #40583a;
}
QFrame#groveCard {
    background: #fffdf7;
    border: 1px solid #cbd7c3;
    border-radius: 12px;
}
QFrame#groveMetric {
    background: #e7ecdf;
    border: 1px solid #d3ddc9;
    border-radius: 10px;
}
QLabel {
    background: transparent;
    border: none;
    color: #40583a;
}
QPushButton {
    background: #e4eadf;
    border: 1px solid #c5d3bc;
    border-radius: 7px;
    padding: 6px 12px;
    min-height: 20px;
    color: #40583a;
}
QPushButton:hover {
    background: #d4e1cc;
}
QLineEdit, QComboBox {
    background: #fffdf7;
    border: 1px solid #c5d2bc;
    border-radius: 7px;
    padding: 8px;
    color: #40583a;
}
QScrollArea {
    border: none;
    background: transparent;
}
"""


class AcornDashboard(QWidget):

    def __init__(self, owner, database):
        super().__init__()

        self.owner = owner
        self.db = database
        self.manager = owner.tasks
        import json

        self.settings = owner.settings

        try:
            self.expanded = json.loads(
                self.settings.value(
                    "grove/card_expansion", "{}"
                )
            )

            if not isinstance(self.expanded, dict):
                self.expanded = {}

        except (ValueError, TypeError):
            self.expanded = {}
        self.project_filter = None

        self.setObjectName("grove")
        self.setStyleSheet(STYLE)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 20)
        outer.setSpacing(14)

        header = QHBoxLayout()

        headings = QVBoxLayout()

        title = QLabel("The Grove")
        title.setStyleSheet(
            "font-family: Georgia;"
            "font-size: 32px;"
            "font-weight: bold;"
        )

        subtitle = QLabel(
            "All your little ideas, growing together."
        )
        subtitle.setStyleSheet(
            "color: #87937d;"
            "font-family: Georgia;"
            "font-style: italic;"
        )

        headings.addWidget(title)
        headings.addWidget(subtitle)
        header.addLayout(headings, 1)

        back = QPushButton("Return to notebook")
        back.clicked.connect(owner.hide_dashboard)
        header.addWidget(back)

        outer.addLayout(header)

        metrics = QGridLayout()
        metrics.setSpacing(10)

        self.metrics = {}

        for i, name in enumerate((
            "Projects",
            "Open tickets",
            "Resolved tickets",
            "Outstanding tasks"
        )):
            frame = QFrame()
            frame.setObjectName("groveMetric")
            frame.setFixedHeight(112)
            frame.setSizePolicy(
                QSizePolicy.Policy.Expanding,
                QSizePolicy.Policy.Fixed
            )

            layout = QVBoxLayout(frame)
            layout.setContentsMargins(14, 12, 14, 12)

            label = QLabel(name)
            label.setWordWrap(True)

            value = QLabel("0")
            value.setStyleSheet(
                "font-family: Georgia;"
                "font-size: 28px;"
                "font-weight: bold;"
            )

            label.setFixedHeight(22)
            value.setMinimumHeight(48)

            layout.addWidget(label)

            if name == "Resolved tickets":
                metric_row = QHBoxLayout()
                metric_row.addWidget(value, 1)

                self.clear_resolved_button = QPushButton()

                icon = (
                    Path(__file__).resolve().parent
                    / "assets"
                    / "squirrel_clear_resolved.svg"
                )

                self.clear_resolved_button.setIcon(
                    QIcon(str(icon))
                )

                self.clear_resolved_button.setIconSize(
                    QSize(38, 38)
                )

                self.clear_resolved_button.setFixedSize(
                    46, 46
                )

                self.clear_resolved_button.setCursor(
                    Qt.CursorShape.PointingHandCursor
                )

                self.clear_resolved_button.setStyleSheet(
                    "QPushButton {"
                    "background: transparent;"
                    "border: 1px solid transparent;"
                    "padding: 3px;"
                    "border-radius: 10px;"
                    "}"
                    "QPushButton:hover {"
                    "background: #d5e2cc;"
                    "border-color: #b9cbae;"
                    "}"
                    "QPushButton:disabled {"
                    "background: transparent;"
                    "border: none;"
                    "}"
                )

                self.clear_resolved_button.setAccessibleName(
                    "Clear resolved tickets"
                )

                self.clear_resolved_button.clicked.connect(
                    self.clear_resolved
                )

                metric_row.addWidget(
                    self.clear_resolved_button
                )

                layout.addLayout(metric_row)

            else:
                metric_row = QHBoxLayout()
                metric_row.addWidget(value, 1)
                layout.addLayout(metric_row)

            metrics.addWidget(frame, i // 2, i % 2)
            self.metrics[name] = value

        metrics.setColumnStretch(0, 1)
        metrics.setColumnStretch(1, 1)

        outer.addLayout(metrics)

        controls = QHBoxLayout()

        self.search = QLineEdit()
        self.search.setPlaceholderText(
            "Find projects, tickets or tasks..."
        )
        self.search.setClearButtonEnabled(True)

        self.filter = QComboBox()
        self.sort = QComboBox()

        self.sort.addItems([
            "Project name",
            "Outstanding workload",
            "Recent ticket activity"
        ])

        controls.addWidget(self.search, 1)
        controls.addWidget(self.filter)
        controls.addWidget(self.sort)

        outer.addLayout(controls)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.content = QWidget()
        self.content.setObjectName("grove")

        self.cards = QVBoxLayout(self.content)
        self.cards.setContentsMargins(0, 0, 8, 0)
        self.cards.setSpacing(12)

        self.scroll.setWidget(self.content)
        outer.addWidget(self.scroll, 1)

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.refresh)

        self.search.textChanged.connect(
            self.schedule_refresh
        )
        self.filter.currentIndexChanged.connect(
            self.schedule_refresh
        )
        self.sort.currentIndexChanged.connect(
            self.schedule_refresh
        )

        self.manager.tasks_changed.connect(
            self.schedule_refresh
        )

    def schedule_refresh(self, *_):
        if self.isVisible():
            self.timer.start()

    def refresh(self):
        if not self.isVisible():
            return

        folders = self.db.execute(
            "SELECT id, name, emoji FROM folders "
            "ORDER BY name COLLATE NOCASE"
        ).fetchall()

        tickets = self.db.execute(
            "SELECT * FROM tickets ORDER BY updated DESC"
        ).fetchall()

        tasks = list(self.manager.tasks)

        self.metrics["Projects"].setText(
            str(len(folders))
        )

        self.metrics["Open tickets"].setText(
            str(sum(not t["trashed"] for t in tickets))
        )

        self.metrics["Resolved tickets"].setText(
            str(sum(bool(t["trashed"]) for t in tickets))
        )

        self.metrics["Outstanding tasks"].setText(
            str(sum(not t["done"] for t in tasks))
        )

        selected = self.filter.currentData()

        groups = {}

        for folder in folders:
            fid = folder["id"]

            groups[("project", fid)] = {
                "name": folder["name"],
                "emoji": folder["emoji"] or "",
                "tickets": [],
                "tasks": [],
                "fid": fid,
                "category": (
                    self.manager.folders.name_for_project(fid)
                    if self.manager.folders is not None
                    else ""
                )
            }

        groups[("inbox", None)] = {
            "name": "Inbox / Unsorted",
            "emoji": "",
            "tickets": [],
            "tasks": [],
            "fid": None,
            "category": ""
        }

        for ticket in tickets:
            key = ("project", ticket["folder_id"])

            if key not in groups:
                key = ("inbox", None)

            groups[key]["tickets"].append(ticket)

        for category in self.manager.category_names():
            if self.manager.project_for_category(
                category
            ) is not None:
                continue

            groups.setdefault(
                ("category", category),
                {
                    "name": category,
                    "emoji": "",
                    "tickets": [],
                    "tasks": [],
                    "fid": None,
                    "category": category
                }
            )

        for task in tasks:
            key = ("project", task.get("project_id"))

            if key not in groups:
                category = task.get("category") or ""

                if not category:
                    key = ("inbox", None)
                else:
                    key = ("category", category)

                    if key not in groups:
                        groups[key] = {
                            "name": category,
                            "emoji": "",
                            "tickets": [],
                            "tasks": [],
                            "fid": None,
                            "category": category
                        }

            groups[key]["tasks"].append(task)

        with QSignalBlocker(self.filter):
            self.filter.clear()
            self.filter.addItem("All projects", None)

            for key, group in groups.items():
                self.filter.addItem(group["name"], key)

            index = self.filter.findData(selected)
            self.filter.setCurrentIndex(max(0, index))

        selected = self.filter.currentData()

        if isinstance(selected, list):
            selected = tuple(selected)

        self.update_clear_resolved_button()

        query = self.search.text().strip().casefold()

        def workload(group):
            return (
                sum(not t["trashed"] for t in group["tickets"])
                + sum(not t["done"] for t in group["tasks"])
            )

        items = list(groups.items())

        if self.sort.currentIndex() == 1:
            items.sort(
                key=lambda item: (
                    -workload(item[1]),
                    item[1]["name"].casefold()
                )
            )
        elif self.sort.currentIndex() == 2:
            items.sort(
                key=lambda item: max(
                    (
                        str(t["updated"])
                        for t in item[1]["tickets"]
                    ),
                    default=""
                ),
                reverse=True
            )
        else:
            items.sort(
                key=lambda item: item[1]["name"].casefold()
            )

        scroll_position = (
            self.scroll.verticalScrollBar().value()
        )

        while self.cards.count():
            item = self.cards.takeAt(0)

            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

        shown = 0

        for key, group in items:
            if selected is not None and selected != key:
                continue

            project_match = (
                query in group["name"].casefold()
            )

            matching_tickets = [
                t for t in group["tickets"]
                if not query or project_match
                or query in (
                    t["title"] + " " + t["body"]
                ).casefold()
            ]

            matching_tasks = [
                t for t in group["tasks"]
                if not query or project_match
                or query in t["text"].casefold()
            ]

            if (
                query and not project_match
                and not matching_tickets
                and not matching_tasks
            ):
                continue

            self.add_card(
                key, group,
                matching_tickets,
                matching_tasks,
                bool(query)
            )

            shown += 1

        if not shown:
            empty = QLabel("No matching ideas found.")
            empty.setAlignment(
                Qt.AlignmentFlag.AlignCenter
            )
            self.cards.addWidget(empty)

        self.cards.addStretch()

        QTimer.singleShot(
            0,
            lambda: self.scroll.verticalScrollBar().setValue(
                scroll_position
            )
        )

    def add_card(
        self, key, group, tickets, tasks, searching
    ):
        frame = QFrame()
        frame.setObjectName("groveCard")

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(15, 12, 15, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()

        opened = sum(
            not t["trashed"] for t in group["tickets"]
        )
        resolved = len(group["tickets"]) - opened
        remaining = sum(
            not t["done"] for t in group["tasks"]
        )

        expanded = (
            searching or self.expanded.get(
                self.expansion_key(key), True
            )
        )

        name = (
            group["emoji"] + " " + group["name"]
        ).strip()

        title = QPushButton(
            ("▾ " if expanded else "▸ ") + name
        )

        title.setStyleSheet(
            "background: transparent;"
            "border: none;"
            "text-align: left;"
            "font-family: Georgia;"
            "font-size: 21px;"
            "font-weight: bold;"
            "padding: 3px;"
        )

        title.clicked.connect(
            lambda checked=False, k=key, e=expanded:
                self.toggle_card(k, e)
        )

        header.addWidget(title, 1)

        if key[0] != "category":
            new_ticket = QPushButton("+ Ticket")
            new_ticket.clicked.connect(
                lambda checked=False, fid=group["fid"]:
                    self.create_ticket(fid)
            )
            header.addWidget(new_ticket)

        layout.addLayout(header)

        summary = QLabel(
            f"{opened} open tickets  ·  "
            f"{resolved} resolved  ·  "
            f"{remaining} outstanding tasks"
        )
        summary.setWordWrap(True)
        summary.setStyleSheet(
            "color: #87937d; font-size: 12px;"
        )

        layout.addWidget(summary)

        if expanded:
            if tickets:
                heading = QLabel("TICKETS")
                heading.setStyleSheet(
                    "font-weight: bold;"
                    "font-size: 11px;"
                    "color: #87937d;"
                )
                layout.addWidget(heading)

            for ticket in tickets:
                name = self.owner.clean_ticket_title(
                    ticket["title"]
                ) or "Untitled ticket"

                button = QPushButton(
                    ("✓  " if ticket["trashed"] else "▤  ")
                    + name
                )

                button.setStyleSheet(
                    "background: transparent;"
                    "border: none;"
                    "text-align: left;"
                    "padding: 5px 8px;"
                )

                button.setToolTip(name)

                button.clicked.connect(
                    lambda checked=False,
                    tid=ticket["id"]:
                        self.open_ticket(tid)
                )

                layout.addWidget(button)

            if tasks:
                heading = QLabel("LITTLE LIST")
                heading.setStyleSheet(
                    "font-weight: bold;"
                    "font-size: 11px;"
                    "color: #87937d;"
                )
                layout.addWidget(heading)

            for task in tasks:
                row = QHBoxLayout()

                check = QCheckBox()
                check.setChecked(task["done"])
                check.setAccessibleName(task["text"])

                label = QLabel(task["text"])
                label.setTextFormat(
                    Qt.TextFormat.PlainText
                )
                label.setWordWrap(True)

                font = label.font()
                font.setStrikeOut(task["done"])
                label.setFont(font)

                check.toggled.connect(
                    lambda value, ident=task["id"],
                    control=check:
                        self.toggle_task(
                            ident, value, control
                        )
                )

                row.addWidget(
                    check, 0,
                    Qt.AlignmentFlag.AlignTop
                )
                row.addWidget(label, 1)

                layout.addLayout(row)

            if not tickets and not tasks:
                empty = QLabel(
                    "Nothing planted here yet."
                )
                empty.setStyleSheet(
                    "color: #87937d;"
                    "font-style: italic;"
                )
                layout.addWidget(empty)

            entry_row = QHBoxLayout()
            entry = QLineEdit()
            entry.setPlaceholderText("Add a little task...")

            add = QPushButton("+")
            add.setEnabled(False)

            entry.textChanged.connect(
                lambda text, button=add:
                    button.setEnabled(bool(text.strip()))
            )

            def submit(
                checked=False,
                field=entry,
                category=group["category"]
            ):
                if self.manager.add(
                    field.text(),
                    category=category
                ):
                    field.clear()

            entry.returnPressed.connect(submit)
            add.clicked.connect(submit)

            entry_row.addWidget(entry, 1)
            entry_row.addWidget(add)

            layout.addLayout(entry_row)

        self.cards.addWidget(frame)

    def resolved_scope(self):
        selected = self.filter.currentData()

        if isinstance(selected, list):
            selected = tuple(selected)

        if selected is None:
            return (
                "trashed=1",
                (),
                "all projects"
            )

        kind, ident = selected

        if kind == "project":
            return (
                "trashed=1 AND folder_id=?",
                (ident,),
                self.filter.currentText()
            )

        if kind == "inbox":
            return (
                "trashed=1 AND folder_id IS NULL",
                (),
                "Inbox / Unsorted"
            )

        return ("0=1", (), self.filter.currentText())

    def update_clear_resolved_button(self):
        where, params, scope = self.resolved_scope()

        count = self.db.execute(
            "SELECT COUNT(*) FROM tickets WHERE " + where,
            params
        ).fetchone()[0]

        self.clear_resolved_button.setEnabled(count > 0)

        if count:
            tooltip = (
                f"Feed the squirrel | Clear {count} "
                f"resolved ticket(s) from {scope}"
            )
        else:
            tooltip = (
                "The squirrel must wait. "
                "No resolved tickets in this selection."
            )

        self.clear_resolved_button.setToolTip(tooltip)

    def clear_resolved(self):
        where, params, scope = self.resolved_scope()

        rows = self.db.execute(
            "SELECT id FROM tickets WHERE " + where,
            params
        ).fetchall()

        ids = [row["id"] for row in rows]

        if not ids:
            return

        answer = QMessageBox.question(
            self,
            "The squirrel is hungry.",
            f"Permanently delete {len(ids)} resolved "
            f"ticket(s) from {scope}?\n\n"
            "Open tickets and Little List tasks "
            "will not be affected.\n\n"
            "This cannot be undone.",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        self.owner.save(refresh=False)

        with self.db:
            self.db.executemany(
                "DELETE FROM tickets "
                "WHERE id=? AND trashed=1",
                [(ident,) for ident in ids]
            )

        if self.owner.current in ids:
            self.owner.clear_editor()

        self.owner.refresh()
        self.refresh()

    def expansion_key(self, key):
        import json

        return json.dumps(
            list(key),
            ensure_ascii=False,
            separators=(",", ":")
        )

    def toggle_card(self, key, expanded):
        import json

        self.expanded[
            self.expansion_key(key)
        ] = not expanded

        self.settings.setValue(
            "grove/card_expansion",
            json.dumps(self.expanded)
        )

        self.settings.sync()
        self.refresh()

    def toggle_task(self, ident, checked, control):
        if not self.manager.set_checked(ident, checked):
            with QSignalBlocker(control):
                control.setChecked(not checked)

    def open_ticket(self, ident):
        row = self.db.execute(
            "SELECT trashed FROM tickets WHERE id=?",
            (ident,)
        ).fetchone()

        if row is None:
            self.refresh()
            return

        self.owner.save(refresh=False)
        self.owner.hide_dashboard()
        self.owner.trash = bool(row["trashed"])

        with QSignalBlocker(self.owner.search):
            self.owner.search.clear()

        self.owner.load(ident)
        self.owner.refresh()

    def create_ticket(self, fid):
        self.owner.save(refresh=False)
        self.owner.hide_dashboard()
        self.owner.current_folder = fid
        self.owner.new_ticket()
