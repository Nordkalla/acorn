from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QVBoxLayout,
    QHBoxLayout, QLabel, QLineEdit, QTextEdit,
    QPushButton, QCheckBox, QScrollArea, QWidget
)


SECTIONS = (
    "Objective and scope",
    "Technical requirements",
    "Dependencies and compatibility",
    "UI and design requirements",
    "Implementation plan",
    "Implementation checklist",
    "Testing and acceptance criteria",
    "Potential risks and edge cases",
)


class DraftTicket(QDialog):

    def __init__(self, owner):
        super().__init__(owner)

        self.owner = owner
        self.setWindowTitle("Draft ticket")
        self.setModal(True)
        self.resize(620, 740)
        self.setMinimumSize(420, 400)

        self.setStyleSheet("""
            QDialog {
                background: #f7f5ee;
            }
            QLabel {
                color: #40583b;
                background: transparent;
            }
            QLabel#draftHeading {
                font-family: Georgia;
                font-size: 27px;
                font-weight: bold;
            }
            QLineEdit, QTextEdit {
                background: #fffdf8;
                border: 1px solid #cbd7c4;
                border-radius: 9px;
                padding: 10px;
                font-size: 14px;
                color: #354832;
            }
            QCheckBox {
                color: #40583b;
                spacing: 9px;
                padding: 5px;
                font-size: 14px;
            }
            QPushButton {
                background: #e4eadf;
                border: 1px solid #c5d3bc;
                border-radius: 8px;
                padding: 9px 14px;
                color: #40583b;
            }
            QPushButton:hover {
                background: #d4e1cc;
            }
            QPushButton#copyPrompt {
                background: #54734c;
                color: white;
                border-color: #54734c;
                font-weight: bold;
            }
            QPushButton#copyPrompt:hover {
                background: #46633f;
            }
            QPushButton#copyPrompt:disabled {
                background: #cbd7c4;
                color: #798773;
                border-color: #cbd7c4;
            }
            QScrollArea {
                border: none;
                background: transparent;
            }
        """)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 20)
        outer.setSpacing(12)

        heading = QLabel("Draft a development ticket")
        heading.setObjectName("draftHeading")
        heading.setWordWrap(True)
        outer.addWidget(heading)

        subtitle = QLabel(
            "Turn a little idea into an actionable development plan."
        )
        subtitle.setWordWrap(True)
        outer.addWidget(subtitle)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        content = QWidget()
        content.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(9)

        layout.addWidget(QLabel("Project"))

        self.project = QLineEdit()
        self.project.setPlaceholderText("Project name")

        try:
            if owner.current_folder is not None:
                self.project.setText(
                    owner.folder_name(owner.current_folder)
                )
        except (AttributeError, TypeError):
            pass

        layout.addWidget(self.project)

        layout.addWidget(QLabel("What's your idea?"))

        self.idea = QTextEdit()
        self.idea.setAcceptRichText(False)
        self.idea.setPlaceholderText(
            "Describe what you want to build, change or fix..."
        )
        self.idea.setMinimumHeight(140)
        layout.addWidget(self.idea)

        section_row = QHBoxLayout()
        section_row.addWidget(QLabel("Include in the ticket"))
        section_row.addStretch()

        select_all = QPushButton("All")
        select_none = QPushButton("None")

        section_row.addWidget(select_all)
        section_row.addWidget(select_none)
        layout.addLayout(section_row)

        self.checks = []

        for section in SECTIONS:
            checkbox = QCheckBox(section)
            checkbox.setChecked(True)
            self.checks.append(checkbox)
            layout.addWidget(checkbox)

        select_all.clicked.connect(
            lambda: self.select_sections(True)
        )
        select_none.clicked.connect(
            lambda: self.select_sections(False)
        )

        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        footer = QHBoxLayout()

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)

        self.copy_button = QPushButton(
            "Copy ticket-generation prompt"
        )
        self.copy_button.setObjectName("copyPrompt")
        self.copy_button.setEnabled(False)
        self.copy_button.clicked.connect(self.copy_prompt)

        footer.addWidget(cancel)
        footer.addStretch()
        footer.addWidget(self.copy_button)

        outer.addLayout(footer)

        self.idea.textChanged.connect(self.update_button)
        self.idea.setFocus()

    def select_sections(self, checked):
        for checkbox in self.checks:
            checkbox.setChecked(checked)

    def update_button(self):
        self.copy_button.setEnabled(
            bool(self.idea.toPlainText().strip())
        )

    def build_prompt(self):
        project = self.project.text().strip()
        idea = self.idea.toPlainText().strip()

        sections = [
            "- " + checkbox.text()
            for checkbox in self.checks
            if checkbox.isChecked()
        ]

        parts = [
            "Turn the following idea into a structured, "
            "actionable development ticket for Acorn.",
            "Project: " + (project or "Not specified"),
            "Idea:\n" + idea,
        ]

        if sections:
            parts.append(
                "Include the following sections:\n"
                + "\n".join(sections)
            )
        else:
            parts.append(
                "Include only the sections necessary "
                "to communicate the idea clearly."
            )

        parts.append(
            "Formatting and content requirements:\n"
            "- Use clean Markdown.\n"
            "- Begin with one descriptive H1 title.\n"
            "- Use H2 headings for major sections.\n"
            "- Format actionable implementation tasks "
            "as Markdown checkboxes (- [ ]).\n"
            "- Organize tasks in logical implementation order.\n"
            "- Preserve my original intent and constraints.\n"
            "- Distinguish confirmed requirements from "
            "suggestions and unresolved questions.\n"
            "- Do not invent APIs, dependencies, paths "
            "or technical details.\n"
            "- Keep the scope proportionate to the idea.\n"
            "- Do not implement the feature yet.\n"
            "- Return only the finished Markdown ticket, "
            "ready to paste into Acorn.\n"
            "- Do not wrap the entire ticket in a code fence."
        )

        return "\n\n".join(parts)

    def copy_prompt(self):
        if not self.idea.toPlainText().strip():
            return

        QApplication.clipboard().setText(
            self.build_prompt()
        )

        self.owner.status.setText(
            "Ticket-generation prompt copied"
        )

        self.accept()


def open_draft_ticket(owner):
    dialog = DraftTicket(owner)
    dialog.exec()
