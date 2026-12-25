"""Persistent Little List folder preferences."""

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QCheckBox,
    QPushButton
)


class FolderStore:

    def __init__(self, manager, path, writer):
        self.manager = manager
        self.path = Path(path)
        self.writer = writer
        self.records = {}

        if self.path.exists():
            data = json.loads(
                self.path.read_text(encoding="utf-8")
            )

            if not isinstance(data, dict):
                raise ValueError("Invalid folder metadata")

            for name, record in data.items():
                if (
                    not isinstance(name, str)
                    or not isinstance(record, dict)
                    or "project_id" not in record
                ):
                    raise ValueError("Invalid folder record")

            self.records = data

        else:
            for ident, name in manager.projects().items():
                self.records[name] = {
                    "project_id": ident
                }

            for task in manager.tasks:
                name = str(
                    task.get("category") or ""
                ).strip()

                if name and name not in self.records:
                    self.records[name] = {
                        "project_id": task.get("project_id")
                    }

            self.save()

    def save(self):
        self.writer(self.path, self.records)

    def find(self, name):
        name = str(name or "").strip().casefold()

        return next(
            (
                key for key in self.records
                if key.casefold() == name
            ),
            None
        )

    def project_id(self, name):
        key = self.find(name)

        if key is None:
            return None

        ident = self.records[key].get("project_id")

        return (
            ident
            if ident in self.manager.projects()
            else None
        )

    def name_for_project(self, ident):
        if ident is None:
            return ""

        return next(
            (
                name for name, record in self.records.items()
                if record.get("project_id") == ident
            ),
            ""
        )

    def names(self):
        return sorted(self.records, key=str.casefold)

    def ensure(self, name):
        name = str(name or "").strip()

        if not name:
            return ""

        existing = self.find(name)

        if existing is not None:
            return existing

        self.records[name] = {"project_id": None}

        try:
            self.save()
        except Exception:
            self.records.pop(name, None)
            raise

        return name

    def reconcile(self):
        projects = self.manager.projects()

        previous = {
            name: dict(record)
            for name, record in self.records.items()
        }

        changed = False

        for name, record in self.records.items():
            ident = record.get("project_id")

            if ident is not None and ident not in projects:
                record["project_id"] = None
                changed = True

        if changed:
            try:
                self.save()
            except Exception:
                self.records = previous
                raise


class FolderDialog(QDialog):

    def __init__(self, parent, name="", linked=False):
        super().__init__(parent)

        self.setWindowTitle("Plant a little folder")
        self.setMinimumWidth(360)

        layout = QVBoxLayout(self)

        heading = QLabel("Plant a little folder")
        heading.setObjectName("taskHeading")
        layout.addWidget(heading)

        layout.addWidget(QLabel("Folder name"))

        self.name = QLineEdit(name)
        self.name.setPlaceholderText("Enter a name...")
        layout.addWidget(self.name)

        self.linked = QCheckBox(
            "Link with the main notebook"
        )
        self.linked.setChecked(linked)
        layout.addWidget(self.linked)

        hint = QLabel(
            "Linked folders hold both tickets and tasks. "
            "Independent folders stay in the Little List."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        buttons = QHBoxLayout()
        buttons.addStretch()

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)

        create = QPushButton("Create folder")
        create.setObjectName("primary")
        create.clicked.connect(self.accept)
        buttons.addWidget(create)

        layout.addLayout(buttons)

        self.name.returnPressed.connect(self.accept)
        self.name.setFocus()

    def accept(self):
        if not self.name.text().strip():
            return

        super().accept()
