import sys
import sqlite3
import re
from pathlib import Path
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, QSignalBlocker, QSettings, QSize
from PySide6.QtGui import QAction, QKeySequence, QFont, QColor, QIcon, QPixmap, QTextCursor, QTextFormat, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QDialog,
    QVBoxLayout, QHBoxLayout, QSplitter, QLabel,
    QPushButton, QLineEdit, QTreeWidget, QTreeWidgetItem,
    QComboBox, QTextEdit, QTextBrowser, QStackedWidget, QScrollArea, QPlainTextEdit,
    QInputDialog, QMessageBox, QMenu, QStyle
)

from acorn_pocket_platform import (
    DEFAULT_SHORTCUT as POCKET_DEFAULT_SHORTCUT,
    LOGIN_KEY as POCKET_LOGIN_KEY
)

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"

def asset(name):
    return str(ASSETS / f"{name}.svg")

def tree_icon(name):
    icon = QIcon()

    normal = QIcon(asset(name)).pixmap(48, 48)

    selected = (
        QIcon(asset("ticket_selected")).pixmap(48, 48)
        if name == "ticket"
        else normal
    )

    for mode in (
        QIcon.Mode.Normal,
        QIcon.Mode.Selected,
        QIcon.Mode.Active,
        QIcon.Mode.Disabled
    ):
        pixmap = (
            selected
            if mode == QIcon.Mode.Selected
            else normal
        )

        icon.addPixmap(pixmap, mode, QIcon.State.Off)
        icon.addPixmap(pixmap, mode, QIcon.State.On)

    return icon


BG = "#f7f5ee"
PAPER = "#fffdf8"
SAGE = "#e4eadf"
GREEN = "#526d4c"
INK = "#354432"
MUTED = "#7b8974"

STYLE = '\nQWidget {\n    font-family: \'__ACORN_UI_FONT__\';\n    font-size: 13px;\n    color: #354432;\n    background: #f7f5ee;\n}\nQFrame#sidebar {\n    background: #e4eadf;\n    border-right: 1px solid #d3ddcc;\n}\nQFrame#sidebar QLabel {\n    background: transparent;\n}\nQLabel#brand {\n    font-family: Georgia;\n    font-size: 34px;\n    font-weight: bold;\n    color: #40583b;\n}\nQLabel#muted {\n    color: #7b8974;\n    font-size: 12px;\n}\nQLabel#section {\n    color: #708269;\n    font-size: 11px;\n    font-weight: bold;\n}\nQPushButton {\n    background: #e4eadf;\n    border: 1px solid #d4decd;\n    border-radius: 8px;\n    padding: 9px 14px;\n    font-weight: 500;\n}\nQPushButton:hover {\n    background: #d3dfca;\n    border-color: #b6c8ad;\n}\nQPushButton:pressed {\n    background: #c5d4bc;\n}\nQPushButton[primary="true"] {\n    background: #526d4c;\n    color: #fffdf8;\n    border-color: #526d4c;\n}\nQPushButton[primary="true"]:hover {\n    background: #64825d;\n}\nQPushButton:disabled {\n    color: #a1aa9c;\n    background: #eeeee7;\n    border-color: #e2e5dc;\n}\nQLineEdit, QComboBox {\n    background: #fffdf8;\n    border: 1px solid #d5ddce;\n    border-radius: 8px;\n    padding: 9px 11px;\n    selection-background-color: #c5d7bb;\n}\nQComboBox::drop-down {\n    subcontrol-origin: padding;\n    subcontrol-position: top right;\n    width: 25px;\n    border: none;\n}\nQComboBox::down-arrow {\n    image: url(@ASSETS@/expanded.svg);\n    width: 14px;\n    height: 14px;\n}\nQComboBox QAbstractItemView {\n    background: #fffdf8;\n    border: 1px solid #d5ddce;\n    selection-background-color: #c7d7be;\n    selection-color: #354432;\n    padding: 4px;\n}\nQPushButton[active="true"] {\n    background: #c7d7be;\n    border-color: #a7b99a;\n    font-weight: bold;\n}\nQLineEdit:focus, QComboBox:focus {\n    border-color: #8ca383;\n}\nQTextEdit#title {\n    background: transparent;\n    border: none;\n    padding: 5px 0px;\n    font-family: Georgia;\n    font-size: 27px;\n    font-weight: bold;\n}\nQTreeWidget {\n    background: #e4eadf;\n    border: none;\n    outline: none;\n    padding: 3px;\n}\nQTreeWidget::item {\n    min-height: 34px;\n    padding: 3px 5px;\n    border-radius: 6px;\n}\nQTreeWidget::item:hover {\n    background: #d9e3d2;\n}\nQTreeWidget::item:selected {\n    background: #c7d7be;\n    color: #354432;\n    border-radius: 0px;\n}\nQTreeWidget::branch {\n    background: #e4eadf;\n}\nQTreeWidget::branch:selected {\n    background: #e4eadf;\n}\nQTreeWidget::branch:has-children:closed {\n    image: url(@ASSETS@/collapsed.svg);\n}\nQTreeWidget::branch:has-children:open {\n    image: url(@ASSETS@/expanded.svg);\n}\nQTextEdit, QTextBrowser {\n    background: #fffdf8;\n    border: 1px solid #e0e3d8;\n    border-radius: 12px;\n    padding: 22px;\n    selection-background-color: #c5d7bb;\n    font-size: 15px;\n}\nQSplitter::handle {\n    background: #d9e1d3;\n    width: 4px;\n}\nQScrollBar:vertical {\n    background: transparent;\n    width: 10px;\n    margin: 3px;\n}\nQScrollBar::handle:vertical {\n    background: #b9c9b1;\n    border-radius: 4px;\n    min-height: 25px;\n}\nQScrollBar::add-line:vertical,\nQScrollBar::sub-line:vertical {\n    height: 0px;\n}\nQMenu {\n    background: #fffdf8;\n    border: 1px solid #d5ddce;\n    padding: 5px;\n}\nQMenu::item {\n    padding: 8px 20px;\n    border-radius: 5px;\n}\nQMenu::item:selected {\n    background: #dce6d5;\n}\nQDialog {\n    background: #f7f5ee;\n}\nQLabel#dialogHeading {\n    font-family: Georgia;\n    font-size: 23px;\n    font-weight: bold;\n    color: #40583b;\n}\nQLabel#dialogBody {\n    font-size: 14px;\n    color: #52634c;\n}\nQPushButton[danger="true"] {\n    background: #a66b5c;\n    border-color: #a66b5c;\n    color: #fffdf8;\n}\nQPushButton[danger="true"]:hover {\n    background: #925b4e;\n}\nQFrame#formatToolbar {\n    background: #eef1e8;\n    border: 1px solid #dce3d5;\n    border-radius: 9px;\n}\nQFrame#formatToolbar QPushButton {\n    background: transparent;\n    border: 1px solid transparent;\n    border-radius: 5px;\n    padding: 5px 8px;\n    min-width: 19px;\n    color: #526d4c;\n}\nQFrame#formatToolbar QPushButton:hover {\n    background: #d6e2ce;\n    border-color: #c5d4bc;\n}\nQFrame#formatToolbar QPushButton:pressed {\n    background: #c7d7be;\n}\nQScrollArea#documentScroll {\n    background: #fcf9f0;\n    border: 1px solid #deded0;\n    border-radius: 8px;\n}\nQWidget#documentContent {\n    background: #faf8f0;\n}\nQTextBrowser#markdownSection {\n    background: #faf8f0;\n    border: none;\n    padding: 0px;\n}\nQFrame#codeCard {\n    background: #edf2e7;\n    border: 1px solid #d3dfca;\n    border-radius: 10px;\n}\nQFrame#codeHeader {\n    background: #dce6d4;\n    border: none;\n    border-top-left-radius: 9px;\n    border-top-right-radius: 9px;\n}\nQLabel#codeLanguage {\n    background: transparent;\n    color: #526d4c;\n    font-size: 12px;\n    font-weight: bold;\n}\nQPushButton#copyCode {\n    background: transparent;\n    border: 1px solid transparent;\n    color: #526d4c;\n    padding: 5px 9px;\n    border-radius: 5px;\n}\nQPushButton#copyCode:hover {\n    background: #c7d7be;\n}\nQPlainTextEdit#codeContent {\n    background: #edf2e7;\n    border: none;\n    color: #40583b;\n    font-family: __ACORN_MONO_FONT__;\n    font-size: 13px;\n    padding: 8px;\n    selection-background-color: #c7d7be;\n}\nQToolTip {\n    background: #f5f0e4;\n    color: #52634c;\n    border: 1px solid #bcc9ad;\n    padding: 7px;\n    font-size: 12px;\n}\n\nQScrollBar:horizontal {\n    background: #e8ede1;\n    height: 8px;\n    margin: 1px 3px;\n    border-radius: 4px;\n}\n\nQScrollBar::handle:horizontal {\n    background: #a9bb9d;\n    min-width: 30px;\n    border-radius: 3px;\n}\n\nQScrollBar::handle:horizontal:hover {\n    background: #879f79;\n}\n\nQScrollBar::add-line:horizontal,\nQScrollBar::sub-line:horizontal {\n    width: 0px;\n}\n\nQScrollBar::add-page:horizontal,\nQScrollBar::sub-page:horizontal,\nQScrollBar::add-page:vertical,\nQScrollBar::sub-page:vertical {\n    background: transparent;\n}\n'.replace("__ACORN_UI_FONT__", ("Helvetica Neue" if __import__("sys").platform == "darwin" else "Segoe UI")).replace("__ACORN_MONO_FONT__", ("Menlo" if __import__("sys").platform == "darwin" else "Consolas"))

def now():
    return datetime.now().isoformat()

db = sqlite3.connect(ROOT / "acorn.db")
db.row_factory = sqlite3.Row

db.executescript("""
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL DEFAULT 'Untitled ticket',
    body TEXT NOT NULL DEFAULT '',
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    trashed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    expanded INTEGER NOT NULL DEFAULT 1
);
""")

if "folder_id" not in {
    row["name"] for row in db.execute("PRAGMA table_info(tickets)")
}:
    db.execute("ALTER TABLE tickets ADD COLUMN folder_id INTEGER")

if "auto_title" not in {
    row["name"] for row in db.execute("PRAGMA table_info(tickets)")
}:
    db.execute(
        "ALTER TABLE tickets ADD COLUMN auto_title "
        "INTEGER NOT NULL DEFAULT 0"
    )

if "emoji" not in {
    row["name"] for row in db.execute("PRAGMA table_info(folders)")
}:
    db.execute(
        "ALTER TABLE folders ADD COLUMN emoji TEXT NOT NULL DEFAULT ''"
    )

db.commit()


class AcornDialog(QDialog):
    def __init__(
        self, parent, title, message,
        action="Continue", initial=None,
        danger=False
    ):
        super().__init__(parent)

        self.setWindowTitle(title)
        self.setWindowIcon(QIcon(asset("acorn")))
        self.setModal(True)
        self.setMinimumWidth(380)
        self.setMaximumWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 24)
        layout.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(12)

        emblem = QLabel()
        emblem.setPixmap(
            QIcon(asset("acorn")).pixmap(36, 36)
        )
        emblem.setFixedSize(36, 36)

        heading = QLabel(title)
        heading.setObjectName("dialogHeading")
        heading.setWordWrap(True)

        if title == "Empty trash":
            squirrel = QLabel()
            squirrel.setPixmap(
                QIcon(asset("hungry_acorn")).pixmap(170, 145)
            )
            squirrel.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(squirrel)

            heading.setText("Feed all these to Acorn?")
            heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(heading)
        else:
            header.addWidget(emblem)
            header.addWidget(heading, 1)
            layout.addLayout(header)

        body = QLabel(message)
        body.setObjectName("dialogBody")
        body.setWordWrap(True)

        if title == "Empty trash":
            body.setText("This cannot be undone.")
            body.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(body)

        self.field = None

        if initial is not None:
            self.field = QLineEdit(initial)
            self.field.setPlaceholderText("Folder name")
            self.field.setMaxLength(80)
            layout.addWidget(self.field)
            self.field.returnPressed.connect(self.accept)

        buttons = QHBoxLayout()
        buttons.addStretch()

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)

        confirm = QPushButton(action)
        confirm.setProperty(
            "danger" if danger else "primary", True
        )
        confirm.clicked.connect(self.accept)
        buttons.addWidget(confirm)

        layout.addSpacing(5)
        layout.addLayout(buttons)

        if danger:
            cancel.setDefault(True)
            cancel.setFocus()
        else:
            confirm.setDefault(True)

        if self.field is not None:
            self.field.setFocus()
            self.field.selectAll()

    def value(self):
        return self.field.text() if self.field else ""


class MarkdownSection(QTextBrowser):
    def mouseMoveEvent(self, event):
        from PySide6.QtGui import QTextBlockFormat

        super().mouseMoveEvent(event)

        point = event.position().toPoint()
        cursor = self.cursorForPosition(point)
        block = cursor.block()
        marker = block.blockFormat().marker()

        mapping = getattr(self, "_task_mapping", {})

        if (
            marker in (
                QTextBlockFormat.MarkerType.Checked,
                QTextBlockFormat.MarkerType.Unchecked
            )
            and block.blockNumber() in mapping
        ):
            rect = self.cursorRect(QTextCursor(block))

            if (
                rect.left() - 36 <= point.x() <= rect.left() + 5
                and rect.top() <= point.y() <= rect.bottom()
            ):
                self.viewport().setCursor(
                    Qt.CursorShape.PointingHandCursor
                )
                self.viewport().setToolTip(
                    "Mark incomplete"
                    if marker == QTextBlockFormat.MarkerType.Checked
                    else "Mark complete"
                )
                return

        self.viewport().setToolTip("")

        self.viewport().setCursor(
            Qt.CursorShape.PointingHandCursor
            if self.anchorAt(point)
            else Qt.CursorShape.IBeamCursor
        )

    def mouseReleaseEvent(self, event):
        from PySide6.QtGui import QTextBlockFormat

        if event.button() == Qt.MouseButton.LeftButton:
            cursor = self.cursorForPosition(
                event.position().toPoint()
            )
            block = cursor.block()

            marker = block.blockFormat().marker()

            if marker in (
                QTextBlockFormat.MarkerType.Checked,
                QTextBlockFormat.MarkerType.Unchecked
            ):
                start = QTextCursor(block)
                rect = self.cursorRect(start)
                x = event.position().x()

                # Restrict activation to the checkbox area.
                if rect.left() - 36 <= x <= rect.left() + 5:
                    callback = getattr(
                        self, "_task_callback", None
                    )
                    mapping = getattr(
                        self, "_task_mapping", {}
                    )
                    offset = mapping.get(block.blockNumber())

                    if callback is not None and offset is not None:
                        event.accept()

                        QTimer.singleShot(
                            0,
                            lambda cb=callback, pos=offset:
                                cb(pos)
                        )
                        return

        super().mouseReleaseEvent(event)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setObjectName("markdownSection")
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)

        self.setOpenExternalLinks(False)
        self.setOpenLinks(False)

        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.document().setDocumentMargin(2)
        self.document().setDefaultFont(
            QFont('__ACORN_UI_FONT__'.replace("__ACORN_UI_FONT__", ("Helvetica Neue" if __import__("sys").platform == "darwin" else "Segoe UI")).replace("__ACORN_MONO_FONT__", ("Menlo" if __import__("sys").platform == "darwin" else "Consolas")), 13)
        )

        self.document().documentLayout().documentSizeChanged.connect(
            self.fit_document
        )

    def fit_document(self, *_):
        height = max(
            24,
            int(self.document().size().height()) + 8
        )

        if self.height() != height:
            self.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_document()


class CodeCard(QFrame):
    def __init__(self, code, language=""):
        super().__init__()

        self.code = code
        self.setObjectName("codeCard")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("codeHeader")

        bar = QHBoxLayout(header)
        bar.setContentsMargins(12, 5, 8, 5)

        names = {
            "bash": "Bash",
            "sh": "Shell",
            "zsh": "Zsh",
            "python": "Python",
            "py": "Python",
            "javascript": "JavaScript",
            "js": "JavaScript",
            "java": "Java",
            "json": "JSON",
            "toml": "TOML",
            "yaml": "YAML",
            "xml": "XML",
            "html": "HTML",
            "powershell": "PowerShell",
            "ps1": "PowerShell",
            "sql": "SQL",
            "svg": "SVG",
            "text": "Plain text"
        }

        language = language.strip()

        label = QLabel(
            names.get(
                language.lower(),
                language or "Code"
            )
        )

        label.setObjectName("codeLanguage")
        label.setTextFormat(Qt.TextFormat.PlainText)

        bar.addWidget(label)
        bar.addStretch()

        self.copy_button = QPushButton("Copy code")
        self.copy_button.setObjectName("copyCode")
        self.copy_button.setIcon(
            QIcon(asset("copy"))
        )
        self.copy_button.setIconSize(QSize(15, 15))
        self.copy_button.clicked.connect(self.copy_code)

        bar.addWidget(self.copy_button)
        layout.addWidget(header)

        editor = QPlainTextEdit()
        editor.setObjectName("codeContent")
        editor.setReadOnly(True)
        editor.setPlainText(code)

        editor.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.NoWrap
        )

        editor.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        editor.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        font = QFont('__ACORN_MONO_FONT__'.replace("__ACORN_UI_FONT__", ("Helvetica Neue" if __import__("sys").platform == "darwin" else "Segoe UI")).replace("__ACORN_MONO_FONT__", ("Menlo" if __import__("sys").platform == "darwin" else "Consolas")), 10)
        editor.setFont(font)

        line_height = editor.fontMetrics().lineSpacing()
        line_count = max(1, len(code.splitlines()))

        editor.setFixedHeight(
            min(460, max(65, line_count * line_height + 42))
        )

        layout.addWidget(editor)

        self.reset_timer = QTimer(self)
        self.reset_timer.setSingleShot(True)
        self.reset_timer.timeout.connect(
            lambda: self.copy_button.setText("Copy code")
        )

    def copy_code(self):
        QApplication.clipboard().setText(self.code)
        self.copy_button.setText("Copied!")
        self.reset_timer.start(1800)


class TitleEditor(QTextEdit):
    def __init__(self):
        super().__init__()
        self.setAcceptRichText(False)
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.document().setDocumentMargin(0)
        self.document().documentLayout().documentSizeChanged.connect(
            self.adjust_height
        )
        self.setMinimumHeight(44)

    def text(self):
        return self.toPlainText()

    def setText(self, text):
        self.setPlainText(text)
        cursor = self.textCursor()
        cursor.setPosition(0)
        self.setTextCursor(cursor)
        self.adjust_height()

    def adjust_height(self, *_):
        import math

        compact = getattr(self, "_compact_title", False)

        document_height = math.ceil(
            self.document().size().height()
        )

        if compact:
            height = max(1, document_height)
        else:
            height = max(44, document_height + 10)

        if self.height() != height:
            self.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.adjust_height()

    def keyPressEvent(self, event):
        if event.key() in (
            Qt.Key.Key_Return, Qt.Key.Key_Enter
        ):
            self.clearFocus()
            return
        super().keyPressEvent(event)

    def insertFromMimeData(self, source):
        if source.hasText():
            self.insertPlainText(
                " ".join(source.text().splitlines())
            )


class Editor(QTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.on_paste = None
        self.setAcceptRichText(False)

    def insertFromMimeData(self, source):
        if source.hasText():
            self.insertPlainText(source.text())
            if self.on_paste:
                self.on_paste()



class AcornTicketTree(QTreeWidget):

    def __init__(self, owner):
        super().__init__()

        from PySide6.QtWidgets import QAbstractItemView

        self.owner = owner
        self._drop_target = None
        self._drop_background = None

        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)

        self.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove
        )

        self.setDefaultDropAction(
            Qt.DropAction.MoveAction
        )

        self.setDropIndicatorShown(False)

        self.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

    def item_identity(self, item):
        if item is None:
            return None

        return item.data(
            0, Qt.ItemDataRole.UserRole
        )

    def startDrag(self, actions):
        if self.owner.trash:
            return

        identity = self.item_identity(
            self.currentItem()
        )

        if not identity or identity[0] != "ticket":
            return

        self._dragged_ticket = identity[1]

        try:
            super().startDrag(
                Qt.DropAction.MoveAction
            )
        finally:
            self._dragged_ticket = None
            self.clear_drop_highlight()

    def destination(self, event):
        if self.owner.trash:
            return None

        if event.source() is not self:
            return None

        if getattr(self, "_dragged_ticket", None) is None:
            return None

        item = self.itemAt(
            event.position().toPoint()
        )

        identity = self.item_identity(item)

        if not identity:
            return None

        # Dropping onto a ticket means dropping
        # into that ticket's parent folder.
        if identity[0] == "ticket":
            item = item.parent()
            identity = self.item_identity(item)

        if not identity or identity[0] != "folder":
            return None

        return item

    def clear_drop_highlight(self):
        if self._drop_target is not None:
            try:
                self._drop_target.setBackground(
                    0, self._drop_background
                )
            except RuntimeError:
                pass

        self._drop_target = None
        self._drop_background = None

    def highlight_destination(self, item):
        from PySide6.QtGui import QBrush, QColor

        if item is self._drop_target:
            return

        self.clear_drop_highlight()

        if item is not None:
            self._drop_target = item
            self._drop_background = item.background(0)

            item.setBackground(
                0, QBrush(QColor("#c5d8b8"))
            )

    def dragEnterEvent(self, event):
        if (
            event.source() is self
            and not self.owner.trash
            and getattr(
                self, "_dragged_ticket", None
            ) is not None
        ):
            event.setDropAction(
                Qt.DropAction.MoveAction
            )
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        target = self.destination(event)

        self.highlight_destination(target)

        if target is None:
            event.ignore()
            return

        event.setDropAction(
            Qt.DropAction.MoveAction
        )
        event.accept()

    def dragLeaveEvent(self, event):
        self.clear_drop_highlight()
        event.accept()

    def dropEvent(self, event):
        target = self.destination(event)

        if target is None:
            self.clear_drop_highlight()
            event.ignore()
            return

        identity = self.item_identity(target)

        ticket_id = self._dragged_ticket
        folder_id = identity[1]

        self.clear_drop_highlight()

        # Do not let Qt move or delete tree items itself.
        # SQLite remains the authoritative filing system.
        event.ignore()

        QTimer.singleShot(
            0,
            lambda tid=ticket_id, fid=folder_id:
                self.owner.move_to_folder(tid, fid)
        )


class Acorn(QMainWindow):
    def __init__(self):
        super().__init__()

        self.current = None
        self.auto_title = False
        self.generating_title = False
        self.current_folder = None
        self.trash = False
        self.loading = False
        self.unsorted_expanded = True
        self.reading = False

        self.settings = QSettings("Acorn", "DevelopmentNotebook")
        self.setWindowIcon(QIcon(asset("acorn")))
        self.setWindowTitle("Acorn")
        self.resize(1200, 800)
        self.setMinimumSize(720, 480)

        self.autosave = QTimer(self)
        self.autosave.setSingleShot(True)
        self.autosave.setInterval(300)
        self.autosave.timeout.connect(self.save)

        self.paste_timer = QTimer(self)
        self.paste_timer.setSingleShot(True)
        self.paste_timer.setInterval(500)
        self.paste_timer.timeout.connect(self.finish_paste)

        self.build_ui()
        QTimer.singleShot(0, self.install_keyboard_shortcuts)

        geometry = self.settings.value("window_geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)

        splitter_state = self.settings.value("splitter_state")
        if splitter_state is not None:
            self.splitter.restoreState(splitter_state)

        self.refresh()
        self.select_first()

        # Pocket Acorn is always on: start it if it is not running.
        QTimer.singleShot(1500, self.start_pocket)

    def start_pocket(self):
        try:
            import acorn_pocket
            acorn_pocket.ensure_running()
        except Exception as exc:
            print("Pocket Acorn could not be started:", exc,
                  file=sys.stderr)

    def button(self, text, callback, primary=False):
        button = QPushButton(text)
        button.setProperty("primary", primary)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(callback)
        return button

    def label(self, text, name="muted"):
        label = QLabel(text)
        label.setObjectName(name)
        return label

    def build_ui(self):
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        self.setCentralWidget(splitter)
        self.splitter = splitter

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setMinimumWidth(220)

        left = QVBoxLayout(sidebar)
        left.setContentsMargins(20, 24, 20, 18)
        left.setSpacing(12)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(9)

        from acorn_tasks import AcornTasks
        from PySide6.QtCore import QSize

        self.tasks = AcornTasks(self)

        emblem = QPushButton()
        emblem.setIcon(
            QIcon(asset("acorn"))
        )
        emblem.setIconSize(QSize(43, 43))
        emblem.setFixedSize(43, 43)
        emblem.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        emblem.setToolTip("Open the little list")
        emblem.setAccessibleName("Open the little list")
        emblem.setStyleSheet(
            "QPushButton {"
            "background: transparent;"
            "border: none;"
            "padding: 0;"
            "border-radius: 9px;"
            "}"
            "QPushButton:hover {"
            "background: #d3dfca;"
            "}"
            "QPushButton:pressed {"
            "background: #c5d4bb;"
            "}"
        )
        emblem.clicked.connect(
            self.tasks.show_list
        )

        brand_row.addWidget(emblem)
        brand_row.addWidget(self.label("Acorn", "brand"))
        brand_row.addStretch()
        left.addLayout(brand_row)

        subtitle = self.label(
            "a little stash for big ideas"
        )
        subtitle.setWordWrap(True)
        left.addWidget(subtitle)

        # The original acorn is the Little List launcher.
        self.little_list_emblem = emblem

        def update_acorn_tooltip():
            remaining = self.tasks.remaining_count()

            emblem.setToolTip(
                '<div style="padding: 5px 8px;">'
                '<b>The Little List</b><br>'
                f'{remaining} remaining'
                '</div>'
            )

            emblem.setAccessibleName(
                f"The Little List, {remaining} remaining"
            )

        self.tasks.tasks_changed.connect(
            update_acorn_tooltip
        )

        update_acorn_tooltip()

        emblem.setStyleSheet(
            emblem.styleSheet() +
            """
            QToolTip {
                background-color: #40583a;
                color: #fff9ed;
                border: 1px solid #819b73;
                border-radius: 7px;
                padding: 5px;
                font-size: 12px;
            }
            """
        )

        # Illustrated Grove navigation card.
        from PySide6.QtWidgets import QSizePolicy

        self.dashboard_button = self.button(
            "",
            self.show_dashboard
        )

        self.dashboard_button.setObjectName("groveNavigation")
        self.dashboard_button.setAccessibleName(
            "The Grove dashboard"
        )

        self.dashboard_button.setToolTip(
            "Overview of all projects, tickets and tasks"
        )

        self.dashboard_button.setMinimumHeight(76)
        self.dashboard_button.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed
        )

        self.dashboard_button.setCheckable(True)

        self.dashboard_button.setStyleSheet("""
            QPushButton#groveNavigation {
                background: #cadbc1;
                border: 1px solid #a9bf9b;
                border-radius: 10px;
                padding: 0px;
            }

            QPushButton#groveNavigation:hover {
                background: #bed2b3;
                border-color: #91a987;
            }

            QPushButton#groveNavigation:checked {
                background: #b3caa7;
                border: 2px solid #819b73;
            }

            QPushButton#groveNavigation:pressed {
                background: #a9c29c;
            }
        """)

        grove_row = QHBoxLayout(self.dashboard_button)
        grove_row.setContentsMargins(10, 8, 8, 8)
        grove_row.setSpacing(8)

        grove_icon = QLabel()
        grove_icon.setPixmap(
            QIcon(asset("grove")).pixmap(48, 48)
        )
        grove_icon.setFixedSize(48, 48)
        grove_icon.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        grove_icon.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )

        grove_icon.setStyleSheet(
            "background: transparent; border: none;"
        )

        grove_row.addWidget(grove_icon)

        grove_text = QWidget()
        grove_text.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )
        grove_text.setStyleSheet(
            "background: transparent; border: none;"
        )

        grove_text_layout = QVBoxLayout(grove_text)
        grove_text_layout.setContentsMargins(0, 0, 0, 0)
        grove_text_layout.setSpacing(2)

        self.grove_nav_title = QLabel("The Grove")
        self.grove_nav_title.setStyleSheet(
            "font-family: Georgia;"
            "font-size: 18px;"
            "font-weight: bold;"
            "color: #354832;"
            "background: transparent;"
            "border: none;"
        )

        grove_subtitle = QLabel(
            "Your projects at a glance"
        )
        grove_subtitle.setWordWrap(True)
        grove_subtitle.setStyleSheet(
            "font-size: 11px;"
            "color: #617e55;"
            "background: transparent;"
            "border: none;"
        )

        grove_text_layout.addWidget(self.grove_nav_title)
        grove_text_layout.addWidget(grove_subtitle)

        grove_row.addWidget(grove_text, 1)

        left.addWidget(self.dashboard_button)

        left.addSpacing(8)

        left.addWidget(
            self.button("+ New ticket", self.new_ticket, True)
        )

        from acorn_draft import open_draft_ticket

        self.draft_button = self.button(
            "Draft ticket",
            lambda: open_draft_ticket(self)
        )
        self.draft_button.setToolTip(
            "Turn an idea into a development-ticket prompt"
        )
        self.draft_button.setIcon(QIcon(asset("draft_ticket")))
        self.draft_button.setIconSize(QSize(19, 19))

        from acorn_library import AcornLibrary

        self.library = AcornLibrary(self, db)
        self.library.button.setIcon(QIcon(asset("library")))
        self.library.button.setIconSize(QSize(19, 19))
        self.library.button.setText("Library")

        utility_row = QHBoxLayout()
        utility_row.setSpacing(6)
        utility_row.addWidget(self.draft_button, 1)
        utility_row.addWidget(self.library.button, 1)
        left.addLayout(utility_row)


        self.search = QLineEdit()
        self.search.setPlaceholderText("Search tickets...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        left.addWidget(self.search)

        header = QHBoxLayout()
        self.section = self.label("YOUR PROJECTS", "section")
        header.addWidget(self.section)
        header.addStretch()

        add_folder = self.button("+ Folder", self.new_folder)
        header.addWidget(add_folder)
        left.addLayout(header)

        self.tree = AcornTicketTree(self)
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(20)
        self.tree.setIconSize(QSize(19, 19))
        self.tree.setUniformRowHeights(True)
        self.tree.setAnimated(True)

        self.tree.currentItemChanged.connect(self.select)
        self.tree.itemExpanded.connect(
            lambda item: self.expansion(item, True)
        )
        self.tree.itemCollapsed.connect(
            lambda item: self.expansion(item, False)
        )

        self.tree.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.tree.customContextMenuRequested.connect(
            self.context_menu
        )

        left.addWidget(self.tree, 1)

        tabs = QHBoxLayout()
        self.open_btn = self.button(
            "Open", lambda: self.switch(False)
        )
        self.trash_btn = self.button(
            "Trash", lambda: self.switch(True)
        )
        tabs.addWidget(self.open_btn)
        tabs.addWidget(self.trash_btn)
        left.addLayout(tabs)

        self.empty_btn = self.button(
            "Empty trash", self.empty_trash
        )
        self.empty_btn.setStyleSheet("color: #a35b50;")
        left.addWidget(self.empty_btn)

        main = QWidget()
        main.setMinimumWidth(460)

        right = QVBoxLayout(main)
        right.setContentsMargins(30, 18, 30, 22)
        right.setSpacing(8)

        self.breadcrumb = self.label("Your notebook")

        notebook_header = QHBoxLayout()
        notebook_header.addWidget(self.breadcrumb, 1)

        self.manual_button = QPushButton()
        self.manual_button.setIcon(QIcon(asset("keyboard")))
        self.manual_button.setIconSize(QSize(24, 24))
        self.manual_button.setFixedSize(38, 34)
        self.manual_button.setToolTip(
            "The Squirrel's Field Manual | Keyboard shortcuts"
        )
        self.manual_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.manual_button.setStyleSheet("""
            QPushButton {
                background: #e4eadf;
                border: 1px solid #c5d3bc;
                border-radius: 8px;
            }
            QPushButton:hover {
                background: #d4e1cc;
                border-color: #91a987;
            }
            QPushButton:pressed {
                background: #c5d7bb;
            }
        """)
        self.manual_button.clicked.connect(
            self.open_field_manual
        )

        self.table_toggle = QPushButton()
        self.table_toggle.setFixedSize(116, 34)
        self.table_toggle.setIconSize(QSize(23, 23))

        self.table_toggle.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        self.table_toggle.setStyleSheet(
            self.manual_button.styleSheet()
        )

        self.table_toggle.clicked.connect(
            self.toggle_table_striping
        )

        self.update_table_toggle()

        self.width_toggle = QPushButton()
        self.width_toggle.setFixedSize(108, 34)
        self.width_toggle.setIconSize(QSize(23, 23))

        self.width_toggle.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        self.width_toggle.setStyleSheet(
            self.manual_button.styleSheet()
        )

        self.width_toggle.clicked.connect(
            self.toggle_reading_width
        )

        self.update_width_toggle()

        notebook_header.addWidget(self.width_toggle)
        notebook_header.addWidget(self.table_toggle)


        notebook_header.addWidget(self.manual_button)
        right.addLayout(notebook_header)

        from PySide6.QtGui import QFontDatabase

        heading_font_id = QFontDatabase.addApplicationFont(
            str(
                Path(__file__).resolve().parent
                / "assets"
                / "fonts"
                / "CormorantGaramond.ttf"
            )
        )

        heading_families = (
            QFontDatabase.applicationFontFamilies(
                heading_font_id
            )
            if heading_font_id >= 0 else []
        )

        self.heading_family = (
            heading_families[0]
            if heading_families else "Georgia"
        )

        self.grove_nav_title.setStyleSheet(
            'font-family: "' + self.heading_family + '";'
            'font-size: 21px;'
            'font-weight: 600;'
            'color: #354832;'
            'background: transparent;'
            'border: none;'
        )

        self.title = TitleEditor()
        self.title.setObjectName("title")

        self.title.setStyleSheet(
            'font-family: "' + self.heading_family + '";'
            'font-size: 34px;'
            'font-weight: 600;'
            'color: #354832;'
            'background: transparent;'
            'border: none;'
            'padding: 0px;'
        )
        self.title.setPlaceholderText("Untitled ticket")
        self.title.setToolTip(
            "Edit to set a manual title. "
            "Right-click to restore automatic naming."
        )
        self.title.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.title.customContextMenuRequested.connect(
            self.title_context_menu
        )
        self.title.textChanged.connect(self.title_changed)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)

        self.title_sprig = QLabel()
        self.title_sprig.setPixmap(
            QIcon(asset("herbarium_wildflower")).pixmap(54, 61)
        )
        self.title_sprig.setFixedSize(56, 64)
        self.title_sprig.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.title_sprig.setStyleSheet(
            "background: transparent; border: none;"
        )

        title_row.addWidget(
            self.title_sprig,
            0,
            Qt.AlignmentFlag.AlignVCenter
        )
        self.title.setAlignment(
            Qt.AlignmentFlag.AlignHCenter
        )

        title_row.addWidget(self.title, 1)
        from PySide6.QtWidgets import QSizePolicy

        self.title_group = QWidget()
        self.title_row = title_row

        self.masthead_layout = QVBoxLayout(
            self.title_group
        )

        self.masthead_layout.setContentsMargins(
            0, 0, 0, 0
        )
        self.masthead_layout.setSpacing(0)

        self.masthead_layout.addLayout(
            self.title_row
        )

        self.flower_band = QWidget()
        self.flower_band.setStyleSheet(
            "background: transparent; border: none;"
        )

        self.flower_layout = QHBoxLayout(
            self.flower_band
        )

        self.flower_layout.setContentsMargins(
            0, 0, 0, 0
        )
        self.flower_layout.setSpacing(12)

        self.flower_layout.addStretch(1)

        self.flower_left_line = QFrame()
        self.flower_right_line = QFrame()

        for line in (
            self.flower_left_line,
            self.flower_right_line
        ):
            line.setFixedSize(155, 1)
            line.setStyleSheet(
                "background: #b2bda4;"
                "border: none;"
            )

        self.flower_layout.addWidget(
            self.flower_left_line
        )

        self.flower_layout.addWidget(
            self.flower_right_line
        )

        self.flower_layout.addStretch(1)

        self.masthead_layout.addWidget(
            self.flower_band
        )

        self.title_group.setMaximumWidth(16777215)

        self.title_group.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred
        )

        right.addWidget(self.title_group)

        self.title.textChanged.connect(
            self.center_ticket_title
        )

        QTimer.singleShot(
            0, self.center_ticket_title
        )

        self.masthead_ornament = QLabel()

        self.masthead_ornament.setPixmap(
            QIcon(asset("herbarium_masthead")).pixmap(
                340, 14
            )
        )

        self.masthead_ornament.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        self.masthead_ornament.setFixedHeight(14)

        self.masthead_ornament.setStyleSheet(
            "background: transparent; border: none;"
        )

        self.masthead_ornament.setFixedWidth(340)

        self.wide_title_column = QWidget()

        self.wide_title_column.setStyleSheet(
            "background: transparent; border: none;"
        )

        self.wide_title_layout = QVBoxLayout(
            self.wide_title_column
        )

        self.wide_title_layout.setContentsMargins(
            0, 0, 0, 0
        )

        self.wide_title_layout.setSpacing(0)
        self.wide_title_layout.setAlignment(
            Qt.AlignmentFlag.AlignTop
        )

        self.wide_underline_row = QHBoxLayout()

        self.wide_underline_row.setContentsMargins(
            0, 0, 0, 0
        )

        self.wide_underline_row.setSpacing(0)

        self.wide_underline_inset = QWidget()
        self.wide_underline_inset.setFixedWidth(0)

        self.wide_underline_row.addWidget(
            self.wide_underline_inset
        )

        self.wide_underline_row.addWidget(
            self.masthead_ornament
        )

        self.wide_underline_row.addStretch(1)

        self.wide_title_layout.addLayout(
            self.wide_underline_row
        )

        self.wide_title_column.hide()

        self.center_ticket_title()

        self.status = self.label("Ready")

        utility = QHBoxLayout()
        utility.setContentsMargins(0, 0, 0, 4)
        utility.setSpacing(10)

        utility.addWidget(self.status)

        self.checklist_progress = self.label("")
        self.checklist_progress.setStyleSheet(
            "color: #526d4c; font-size: 12px;"
            "font-weight: 600;"
        )
        self.checklist_progress.hide()
        utility.addWidget(self.checklist_progress)
        utility.addStretch(1)

        folderbar = QHBoxLayout()
        folderbar.addWidget(self.label("Folder"))

        self.folder = QComboBox()
        self.folder.setMinimumWidth(140)
        self.folder.setMaximumWidth(280)
        self.folder.currentIndexChanged.connect(
            self.change_folder
        )
        folderbar.addWidget(self.folder)
        folderbar.setSpacing(6)
        utility.addLayout(folderbar)

        utility.addStretch(1)

        toolbar = QHBoxLayout()

        self.complete_btn = self.button(
            "Mark resolved", self.resolve, True
        )
        self.copy_btn = self.button(
            "Copy ticket", self.copy_ticket
        )
        self.edit_btn = self.button(
            "Edit ticket", self.toggle_reading
        )

        toolbar.addWidget(self.complete_btn)
        toolbar.addWidget(self.copy_btn)
        toolbar.addWidget(self.edit_btn)
        toolbar.setSpacing(7)

        utility.addLayout(toolbar)
        right.addLayout(utility)

        self.format_toolbar = QFrame()
        self.format_toolbar.setObjectName("formatToolbar")

        format_layout = QHBoxLayout(self.format_toolbar)
        format_layout.setContentsMargins(6, 5, 6, 5)
        format_layout.setSpacing(2)

        groups = [
            [
                ("H1", "Heading 1", "h1"),
                ("H2", "Heading 2", "h2"),
                ("H3", "Heading 3", "h3"),
            ],
            [
                ("B", "Bold (Ctrl+B)", "bold"),
                ("I", "Italic (Ctrl+I)", "italic"),
                ("S", "Strikethrough", "strike"),
            ],
            [
                ("• List", "Bullet list", "bullet"),
                ("1.", "Numbered list", "number"),
                ("☐", "Checklist", "check"),
            ],
            [
                ("❝", "Block quote", "quote"),
                ("</>", "Inline code", "code"),
                ("{ }", "Code block", "codeblock"),
                ("Link", "Insert link", "link"),
                ("―", "Horizontal divider", "rule"),
            ]
        ]

        for group_index, group in enumerate(groups):
            if group_index:
                separator = QFrame()
                separator.setFixedWidth(1)
                separator.setStyleSheet(
                    "background: #cbd7c3;"
                )
                format_layout.addWidget(separator)

            for label, tooltip, command in group:
                button = QPushButton(label)

                if command in (
                    "bullet", "number", "check", "quote",
                    "code", "codeblock", "link", "rule"
                ):
                    button.setText("")
                    button.setIcon(
                        QIcon(asset("toolbar_" + command))
                    )
                    button.setIconSize(QSize(19, 19))
                    button.setFixedSize(34, 32)

                button.setProperty(
                    "shortcutCommand", command
                )
                button.setToolTip(tooltip)
                button.setFocusPolicy(
                    Qt.FocusPolicy.NoFocus
                )
                button.setCursor(
                    Qt.CursorShape.PointingHandCursor
                )

                font = button.font()

                if command == "bold":
                    font.setBold(True)
                elif command == "italic":
                    font.setItalic(True)
                elif command == "strike":
                    font.setStrikeOut(True)

                button.setFont(font)

                button.clicked.connect(
                    lambda checked=False, c=command:
                    self.format_markdown(c)
                )

                format_layout.addWidget(button)

        format_layout.addStretch()
        right.addWidget(self.format_toolbar)
        self.format_toolbar.hide()

        self.pages = QStackedWidget()

        self.editor = Editor()
        self.editor.setPlaceholderText(
            "Paste a ticket or start writing..."
        )
        self.editor.textChanged.connect(self.body_changed)
        self.editor.on_paste = self.schedule_preview

        self.reader = QTextBrowser()
        self.reader.setOpenExternalLinks(False)
        self.reader.setOpenLinks(False)

        font = QFont('__ACORN_UI_FONT__'.replace("__ACORN_UI_FONT__", ("Helvetica Neue" if __import__("sys").platform == "darwin" else "Segoe UI")).replace("__ACORN_MONO_FONT__", ("Menlo" if __import__("sys").platform == "darwin" else "Consolas")), 12)
        self.reader.document().setDefaultFont(font)
        self.reader.document().setDocumentMargin(14)

        self.pages.addWidget(self.editor)
        self.preview_scroll = QScrollArea()
        self.preview_scroll.setObjectName("documentScroll")
        self.preview_scroll.setWidgetResizable(True)

        self.preview_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.preview_content = QWidget()
        self.preview_content.setObjectName("documentContent")

        self.preview_content.setStyleSheet("""
            QWidget#documentContent {
                background: #fcf9f0;
                border: none;
            }

            QTextBrowser#markdownSection {
                background: transparent;
                border: none;
                font-size: 17px;
            }
        """)

        self.preview_layout = QVBoxLayout(
            self.preview_content
        )
        self.preview_layout.setContentsMargins(
            28, 18, 28, 22
        )
        self.preview_layout.setSpacing(10)

        self.preview_scroll.setWidget(
            self.preview_content
        )

        self.pages.addWidget(self.preview_scroll)

        right.addWidget(self.pages, 1)

        from PySide6.QtGui import QIcon as ForageIcon
        from PySide6.QtCore import QSize as ForageSize
        from pathlib import Path as ForagePath

        self.forage_button = QPushButton(
            "Forage\nFind what you've tucked away"
        )

        self.forage_button.setIcon(
            ForageIcon(
                str(
                    ForagePath(__file__).resolve().parent
                    / "assets" / "forage.svg"
                )
            )
        )

        self.forage_button.setIconSize(
            ForageSize(34, 34)
        )

        self.forage_button.setMinimumHeight(56)
        self.forage_button.clicked.connect(self.show_forage)

        self.forage_button.setToolTip(
            "Search tickets, tasks and projects"
        )

        self.forage_button.setCheckable(True)

        self.forage_button.setStyleSheet("""
            QPushButton {
                background: #e4eadf;
                border: 1px solid #b9cbae;
                border-radius: 8px;
                padding: 10px;
                text-align: left;
                color: #40583a;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #d3dfca;
            }
            QPushButton:checked {
                background: #b8cfa9;
            }
        """)

        forage_parent = self.dashboard_button.parentWidget()
        forage_layout = forage_parent.layout()

        if forage_layout is None:
            raise RuntimeError(
                "Cannot locate Grove navigation layout."
            )

        forage_position = forage_layout.indexOf(
            self.dashboard_button
        )

        if forage_position < 0:
            forage_layout.addWidget(self.forage_button)
        else:
            forage_layout.insertWidget(
                forage_position + 1,
                self.forage_button
            )

        from acorn_dashboard import AcornDashboard

        self.workspace = QStackedWidget()
        self.notebook_workspace = main

        self.dashboard = AcornDashboard(self, db)

        self.workspace.addWidget(main)
        self.workspace.addWidget(self.dashboard)

        from acorn_search_ui import ForageWorkspace

        self.forage = ForageWorkspace(self, db)
        self.workspace.addWidget(self.forage)

        splitter.addWidget(sidebar)
        splitter.addWidget(self.workspace)
        splitter.setSizes([310, 890])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        from acorn_project_tasks import ProjectTaskPanel

        self.project_task_panel = ProjectTaskPanel(
            self, main
        )

        self.clear_editor()

    def ensure_task_project(self, name):
        name = name.strip()

        for ident, existing in self.task_projects().items():
            if existing.casefold() == name.casefold():
                return ident

        with db:
            cursor = db.execute(
                "INSERT INTO folders (name) VALUES (?)",
                (name,)
            )

        return cursor.lastrowid

    def task_projects(self):
        return {
            row["id"]: row["name"]
            for row in db.execute(
                "SELECT id, name FROM folders ORDER BY name"
            )
        }

    def task_project_changed(self):
        if hasattr(self, "tasks"):
            self.tasks.sync_projects()

    def folder_name(self, folder_id):
        if folder_id is None:
            return "Unsorted"
        row = db.execute(
            "SELECT name FROM folders WHERE id=?",
            (folder_id,)
        ).fetchone()
        return row["name"] if row else "Unsorted"

    def show_forage(self):
        self.save(refresh=False)
        self.dashboard_button.setChecked(False)
        self.forage_button.setChecked(True)

        self.workspace.setCurrentWidget(self.forage)
        self.forage.activate()

    def hide_forage(self):
        if hasattr(self, "forage_button"):
            self.forage_button.setChecked(False)

        if hasattr(self, "workspace"):
            self.workspace.setCurrentWidget(
                self.notebook_workspace
            )

    def show_dashboard(self):
        if hasattr(self, "forage_button"):
            self.forage_button.setChecked(False)

        self.dashboard_button.setChecked(True)
        self.save(refresh=False)
        self.workspace.setCurrentWidget(self.dashboard)
        self.dashboard.refresh()

    def hide_dashboard(self):
        if hasattr(self, "forage_button"):
            self.forage_button.setChecked(False)

        if hasattr(self, "dashboard_button"):
            self.dashboard_button.setChecked(False)

        if hasattr(self, "workspace"):
            self.workspace.setCurrentWidget(
                self.notebook_workspace
            )

    def refresh(self, *_):
        previous = self.loading
        self.loading = True

        try:
            rows = db.execute(
                "SELECT * FROM tickets ORDER BY updated DESC"
            ).fetchall()

            folders = db.execute(
                "SELECT * FROM folders ORDER BY name COLLATE NOCASE"
            ).fetchall()

            active = sum(not r["trashed"] for r in rows)
            deleted = sum(bool(r["trashed"]) for r in rows)

            self.open_btn.setText(f"Open ({active})")
            self.trash_btn.setText(f"Trash ({deleted})")

            for button, active_tab in (
                (self.open_btn, not self.trash),
                (self.trash_btn, self.trash)
            ):
                button.setProperty("active", active_tab)
                button.style().unpolish(button)
                button.style().polish(button)
                button.update()
            self.empty_btn.setVisible(self.trash)
            self.empty_btn.setEnabled(bool(deleted))

            self.section.setText(
                "COMPLETED TICKETS"
                if self.trash else "YOUR PROJECTS"
            )

            self.folder.clear()
            self.folder.addItem("Unsorted", None)

            for folder in folders:
                self.folder.addItem(
                    folder["name"], folder["id"]
                )

            index = self.folder.findData(self.current_folder)
            self.folder.setCurrentIndex(max(0, index))

            query = self.search.text().strip().casefold()

            visible = [
                row for row in rows
                if bool(row["trashed"]) == self.trash
                and query in (
                    row["title"] + " " + row["body"]
                ).casefold()
            ]

            self.tree.clear()

            groups = [
                (f["id"], f["name"], bool(f["expanded"]))
                for f in folders
            ]

            groups.append(
                (None, "Unsorted", self.unsorted_expanded)
            )

            valid = {f["id"] for f in folders}
            selected = None
            selected_folder = None

            for fid, name, expanded in groups:
                members = [
                    row for row in visible
                    if (
                        row["folder_id"]
                        if row["folder_id"] in valid else None
                    ) == fid
                ]

                if self.trash and not members:
                    continue

                group = QTreeWidgetItem(
                    [f"{name} ({len(members)})"]
                )

                group.setData(
                    0, Qt.ItemDataRole.UserRole, ("folder", fid)
                )

                emoji_row = db.execute(
                    "SELECT emoji FROM folders WHERE id=?",
                    (fid,)
                ).fetchone()

                emoji = emoji_row["emoji"] if emoji_row else ""

                if emoji:
                    from PySide6.QtGui import QPainter

                    pixmap = QPixmap(64, 64)
                    pixmap.fill(Qt.GlobalColor.transparent)

                    painter = QPainter(pixmap)
                    font = QFont()
                    font.setPixelSize(46)
                    painter.setFont(font)

                    painter.drawText(
                        pixmap.rect(),
                        Qt.AlignmentFlag.AlignCenter,
                        emoji
                    )

                    painter.end()
                    group.setIcon(0, QIcon(pixmap))
                else:
                    group.setIcon(0, tree_icon("folder"))

                group.setFlags(
                    (
                        group.flags()
                        | Qt.ItemFlag.ItemIsDropEnabled
                    )
                    & ~Qt.ItemFlag.ItemIsDragEnabled
                )

                font = group.font(0)
                font.setBold(True)
                group.setFont(0, font)
                group.setToolTip(0, name)

                self.tree.addTopLevelItem(group)

                if fid == self.current_folder:
                    selected_folder = group

                for row in members:
                    item = QTreeWidgetItem([
                        self.clean_ticket_title(row["title"])
                    ])

                    item.setData(
                        0, Qt.ItemDataRole.UserRole,
                        ("ticket", row["id"])
                    )

                    item.setIcon(
                        0, tree_icon("ticket")
                    )

                    item.setFlags(
                        (
                            item.flags()
                            | Qt.ItemFlag.ItemIsDragEnabled
                        )
                        & ~Qt.ItemFlag.ItemIsDropEnabled
                    )

                    item.setToolTip(
                        0, self.clean_ticket_title(row["title"])
                    )
                    group.addChild(item)

                    if row["id"] == self.current:
                        selected = item

                group.setExpanded(
                    bool(query) or expanded
                    or (selected is not None
                        and selected.parent() == group)
                )

            if selected is not None:
                self.tree.setCurrentItem(selected)
            elif self.current is None and selected_folder:
                self.tree.setCurrentItem(selected_folder)

        finally:
            self.loading = previous

        if hasattr(self, "dashboard"):
            self.dashboard.schedule_refresh()

        if hasattr(self, "project_task_panel"):
            self.project_task_panel.refresh_context()

    def select_first(self):
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            if group.childCount():
                group.setExpanded(True)
                self.tree.setCurrentItem(group.child(0))
                return

    def select(self, item, previous=None):
        if self.loading or item is None:
            return

        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return

        kind, value = data

        self.hide_dashboard()

        if kind == "ticket" and value == self.current:
            return

        self.save(refresh=False)
        self.paste_timer.stop()

        if kind == "folder":
            self.current_folder = value
            self.clear_editor()
            self.breadcrumb.setText(self.folder_name(value))
            self.status.setText(
                "Folder selected. New tickets will go here."
            )
        else:
            self.load(value)

    def expansion(self, item, expanded):
        if self.loading or self.search.text().strip():
            return

        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data or data[0] != "folder":
            return

        fid = data[1]

        if fid is None:
            self.unsorted_expanded = expanded
        else:
            with db:
                db.execute(
                    "UPDATE folders SET expanded=? WHERE id=?",
                    (int(expanded), fid)
                )

    def clear_editor(self):
        self.checklist_progress.hide()
        self.format_toolbar.hide()
        previous = self.loading
        self.loading = True
        self.autosave.stop()
        self.paste_timer.stop()
        self.current = None

        self.title.clear()
        self.editor.clear()
        self.reader.clear()
        self.clear_preview()

        for widget in (
            self.title, self.folder, self.editor,
            self.complete_btn, self.copy_btn, self.edit_btn
        ):
            widget.setEnabled(False)

        self.breadcrumb.setText("Your notebook")
        self.status.setText("Select or create a ticket.")
        self.pages.setCurrentWidget(self.editor)
        self.reading = False
        self.loading = previous

        if hasattr(self, "project_task_panel"):
            self.project_task_panel.refresh_context()

    def load(self, ticket_id):
        row = db.execute(
            "SELECT * FROM tickets WHERE id=?",
            (ticket_id,)
        ).fetchone()

        if not row:
            return

        self.autosave.stop()
        self.paste_timer.stop()
        self.loading = True

        self.current = ticket_id
        self.auto_title = bool(row["auto_title"])
        self.current_folder = row["folder_id"]

        completed = bool(row["trashed"])

        self.title.setText(
            self.clean_ticket_title(row["title"])
        )
        self.editor.setPlainText(row["body"])

        index = self.folder.findData(self.current_folder)
        self.folder.setCurrentIndex(max(0, index))

        self.title.setEnabled(True)
        self.title.setReadOnly(completed)
        self.editor.setEnabled(True)
        self.editor.setReadOnly(completed)

        self.folder.setEnabled(not completed)
        self.complete_btn.setEnabled(True)
        self.copy_btn.setEnabled(True)
        self.edit_btn.setEnabled(not completed)

        self.complete_btn.setText(
            "Restore ticket" if completed else "Mark resolved"
        )

        self.breadcrumb.setText(
            self.folder_name(self.current_folder) + " / Ticket"
        )

        self.status.setText(
            "Completed - in trash"
            if completed else "Saved locally"
        )

        self.loading = False

        if row["body"].strip() or completed:
            self.show_reader()
        else:
            self.show_editor()

        if hasattr(self, "project_task_panel"):
            self.project_task_panel.refresh_context()

    def new_ticket(self):
        self.hide_dashboard()
        self.save(refresh=False)
        self.paste_timer.stop()

        with db:
            cur = db.execute(
                """
                INSERT INTO tickets (
                    created, updated, folder_id, auto_title
                )
                VALUES (?, ?, ?, 1)
                """,
                (now(), now(), self.current_folder)
            )
            ticket_id = cur.lastrowid

            if self.current_folder is not None:
                db.execute(
                    "UPDATE folders SET expanded=1 WHERE id=?",
                    (self.current_folder,)
                )
            else:
                self.unsorted_expanded = True

        self.trash = False

        with QSignalBlocker(self.search):
            self.search.clear()

        self.load(ticket_id)
        self.refresh()
        self.show_editor()
        self.editor.setFocus()

    def title_context_menu(self, position):
        menu = self.title.createStandardContextMenu()
        menu.addSeparator()

        action = menu.addAction(
            "Generate title from ticket"
        )
        action.setEnabled(
            self.current is not None and not self.trash
        )
        action.triggered.connect(self.enable_auto_title)

        menu.exec(
            self.title.viewport().mapToGlobal(position)
        )

    def enable_auto_title(self):
        if self.current is None or self.trash:
            return

        self.auto_title = True
        self.update_auto_title()
        self.changed()

    @staticmethod
    def clean_ticket_title(title):
        title = title.strip()

        title = re.sub(
            r"^(?:\\?#{1,6}\s*)+",
            "",
            title
        )

        title = re.sub(
            r"\s+#+$",
            "",
            title
        )

        return title.strip() or "Untitled ticket"

    def derive_title(self):
        text = self.editor.toPlainText()

        lines = [
            line.strip()
            for line in text.splitlines()
            if line.strip()
        ]

        # Prefer the first valid Markdown heading.
        for line in lines:
            match = re.match(r"^#{1,6}\s+(.+)$", line)

            if match:
                candidate = self.clean_ticket_title(match.group(1))
                candidate = re.sub(
                    r"\s+#+$", "", candidate
                ).strip()

                if any(c.isalnum() for c in candidate):
                    return candidate[:160]

        # Otherwise use the first meaningful line.
        for line in lines:
            candidate = re.sub(
                r"^#{1,6}\s*", "", line
            )
            candidate = re.sub(
                r"^[-*+]\s+", "", candidate
            )
            candidate = re.sub(
                r"^\[[ xX]\]\s*", "", candidate
            )
            candidate = candidate.strip(" *_`~>#")

            if any(c.isalnum() for c in candidate):
                return candidate[:160]

        return "Untitled ticket"

    def title_changed(self):
        if self.loading or self.current is None or self.trash:
            return

        if not self.generating_title:
            self.auto_title = False

        self.changed()

    def update_auto_title(self):
        if not self.auto_title:
            return

        candidate = self.derive_title()

        if candidate == self.title.text():
            return

        self.generating_title = True

        try:
            self.title.setText(candidate)
        finally:
            self.generating_title = False

    def body_changed(self):
        if self.loading or self.current is None or self.trash:
            return

        self.update_auto_title()
        self.changed()

    def changed(self, *_):
        if self.loading or self.current is None or self.trash:
            return

        self.status.setText("Saving...")
        self.autosave.start()

    def save(self, refresh=True):
        self.autosave.stop()

        if self.loading or self.current is None or self.trash:
            return

        title = self.clean_ticket_title(
            self.title.text()
        )
        body = self.editor.toPlainText()

        existing = db.execute(
            "SELECT title, body, auto_title FROM tickets WHERE id=?",
            (self.current,)
        ).fetchone()

        if existing and (
            existing["title"] != title
            or existing["body"] != body
            or bool(existing["auto_title"]) != self.auto_title
        ):
            with db:
                db.execute(
                    """
                    UPDATE tickets
                    SET title=?, body=?, updated=?, auto_title=?
                    WHERE id=?
                    """,
                    (title, body, now(), int(self.auto_title), self.current)
                )

            if refresh:
                self.refresh()

        self.status.setText("Saved locally")

    def schedule_preview(self):
        if self.current is not None and not self.trash:
            self.paste_timer.start()

    def finish_paste(self):
        if (
            self.current is not None
            and not self.trash
            and self.editor.toPlainText().strip()
        ):
            self.save()
            self.show_reader()


    def insert_quote_template(self):
        editor = self.editor
        cursor = editor.textCursor()

        selected = cursor.selectedText().replace(
            chr(8233), chr(10)
        ).replace(chr(8232), chr(10))

        quote = selected if selected.strip() else "Quote"

        quote_lines = [
            "> " + line if line else ">"
            for line in quote.splitlines()
        ]

        template = chr(10).join(
            quote_lines + [
                ">",
                "> " + chr(8212) + " Attribution"
            ]
        )

        prefix = ""

        if cursor.selectionStart() > 0:
            document = editor.document()
            position = cursor.selectionStart()
            block = document.findBlock(position)

            if position != block.position():
                prefix = chr(10) * 2
            else:
                prefix = chr(10)

        cursor.beginEditBlock()

        start = cursor.selectionStart()

        cursor.insertText(
            prefix + template + chr(10) * 2
        )

        if not selected.strip():
            start += len(prefix) + 2
            length = len("Quote")
        else:
            start += len(
                (prefix + template).encode("utf-16-le")
            ) // 2 - len("Attribution")

            length = len("Attribution")

        cursor.setPosition(start)
        cursor.setPosition(
            start + length,
            QTextCursor.MoveMode.KeepAnchor
        )

        cursor.endEditBlock()

        editor.setTextCursor(cursor)
        editor.setFocus()

    def format_markdown(self, command):
        if command == "quote":
            self.insert_quote_template()
            return

        if (
            self.current is None
            or self.trash
            or self.reading
        ):
            return

        cursor = self.editor.textCursor()

        selected = cursor.selectedText().replace(
            "\u2029", "\n"
        )

        wrappers = {
            "bold": ("**", "**", "bold text"),
            "italic": ("*", "*", "italic text"),
            "strike": ("~~", "~~", "text"),
            "code": ("`", "`", "code"),
        }

        prefixes = {
            "h1": "# ",
            "h2": "## ",
            "h3": "### ",
            "bullet": "- ",
            "number": "1. ",
            "check": "- [ ] ",
            "quote": "> ",
        }

        if command in wrappers:
            before, after, placeholder = wrappers[command]

            content = selected or placeholder

            if (
                selected.startswith(before)
                and selected.endswith(after)
                and len(selected) > len(before) + len(after)
            ):
                cursor.insertText(
                    selected[len(before):-len(after)]
                )
            else:
                cursor.insertText(before + content + after)

                if not selected:
                    cursor.movePosition(
                        QTextCursor.MoveOperation.Left,
                        QTextCursor.MoveMode.MoveAnchor,
                        len(after)
                    )
                    cursor.movePosition(
                        QTextCursor.MoveOperation.Left,
                        QTextCursor.MoveMode.KeepAnchor,
                        len(content)
                    )

        elif command in prefixes:
            prefix = prefixes[command]

            # Expand the selection to whole affected lines.
            start = cursor.selectionStart()
            end = cursor.selectionEnd()

            cursor.setPosition(start)
            cursor.movePosition(
                QTextCursor.MoveOperation.StartOfBlock
            )
            first = cursor.position()

            cursor.setPosition(end)

            # Do not include an extra line if the selection
            # ends exactly at the start of that line.
            if end > start and cursor.atBlockStart():
                cursor.movePosition(
                    QTextCursor.MoveOperation.Left
                )

            cursor.movePosition(
                QTextCursor.MoveOperation.EndOfBlock
            )

            last = cursor.position()

            cursor.setPosition(first)
            cursor.setPosition(
                last, QTextCursor.MoveMode.KeepAnchor
            )

            lines = cursor.selectedText().replace(
                "\u2029", "\n"
            ).split("\n")

            result = []

            for index, line in enumerate(lines, 1):
                clean = re.sub(
                    r"^(?:#{1,6}\s+|"
                    r"[-*+]\s+(?:\[[ xX]\]\s+)?|"
                    r"\d+\\.\s+|>\s*)",
                    "",
                    line
                )

                current_prefix = (
                    f"{index}. "
                    if command == "number"
                    else prefix
                )

                result.append(current_prefix + clean)

            cursor.insertText("\n".join(result))

        elif command == "codeblock":
            content = selected or "code"

            cursor.insertText(
                "\n```\n" + content + "\n```\n"
            )

            if not selected:
                cursor.movePosition(
                    QTextCursor.MoveOperation.Left,
                    QTextCursor.MoveMode.MoveAnchor,
                    5
                )
                cursor.movePosition(
                    QTextCursor.MoveOperation.Left,
                    QTextCursor.MoveMode.KeepAnchor,
                    len(content)
                )

        elif command == "link":
            dialog = AcornDialog(
                self,
                "Insert link",
                "Where should this link lead?",
                action="Insert link",
                initial="https://"
            )

            dialog.field.setPlaceholderText(
                "https://example.com"
            )
            dialog.field.setMaxLength(2048)

            if dialog.exec() != QDialog.DialogCode.Accepted:
                self.editor.setFocus()
                return

            url = dialog.value().strip()

            if not url:
                return

            label = selected or "link text"

            cursor.insertText(
                "[" + label + "](" + url + ")"
            )

            if not selected:
                cursor.movePosition(
                    QTextCursor.MoveOperation.Left,
                    QTextCursor.MoveMode.MoveAnchor,
                    len(url) + 3
                )
                cursor.movePosition(
                    QTextCursor.MoveOperation.Left,
                    QTextCursor.MoveMode.KeepAnchor,
                    len(label)
                )

        elif command == "rule":
            cursor.insertText("\n\n---\n\n")

        self.editor.setTextCursor(cursor)
        self.editor.setFocus()
        self.changed()

    def style_literary_quotes(self):
        from PySide6.QtGui import (
            QTextCursor, QTextCharFormat,
            QTextFormat, QColor
        )

        document = self.reader.document()
        marker = getattr(self.reader, "_quote_marker", "")

        quote_property = QTextFormat.Property.BlockQuoteLevel
        groups = []
        group = []
        markers = []

        block = document.begin()

        while block.isValid():
            level = block.blockFormat().intProperty(
                quote_property
            )

            text = block.text().strip()

            if marker and text == marker:
                if group:
                    groups.append(group)
                    group = []

                markers.append(block.position())

            elif level > 0:
                group.append((block.position(), level))

            elif group:
                groups.append(group)
                group = []

            block = block.next()

        if group:
            groups.append(group)

        for group in reversed(groups):
            for index in reversed(range(len(group))):
                position, level = group[index]
                block = document.findBlock(position)

                if not block.isValid():
                    continue

                cursor = QTextCursor(block)
                text = block.text().strip()

                attribution = text.startswith(
                    ("\u2014", "\u2013", "--")
                )

                first = index == 0
                last = index == len(group) - 1

                fmt = block.blockFormat()
                fmt.setIndent(0)
                fmt.setLeftMargin(
                    18 + (level - 1) * 22
                    + (12 if attribution else 0)
                )
                fmt.setRightMargin(18)
                fmt.setTopMargin(
                    6 if first else 1 if attribution else 3
                )
                fmt.setBottomMargin(
                    9 if last else 1
                )
                fmt.setLineHeight(115, 1)
                fmt.setAlignment(Qt.AlignmentFlag.AlignLeft)

                cursor.setBlockFormat(fmt)

                cursor.movePosition(
                    QTextCursor.MoveOperation.StartOfBlock
                )
                cursor.movePosition(
                    QTextCursor.MoveOperation.EndOfBlock,
                    QTextCursor.MoveMode.KeepAnchor
                )

                char = QTextCharFormat()
                char.setFontFamilies(["Georgia"])
                char.setFontPointSize(
                    10 if attribution else 12
                )
                char.setFontItalic(True)
                char.setForeground(QColor(
                    "#7b8974" if attribution
                    else "#52634c" if level > 1
                    else "#40583b"
                ))

                cursor.mergeCharFormat(char)

                if first and not attribution:
                    cursor.movePosition(
                        QTextCursor.MoveOperation.StartOfBlock
                    )

                    mark = QTextCharFormat()
                    mark.setFontFamilies(["Georgia"])
                    mark.setFontPointSize(13)
                    mark.setForeground(QColor("#91a482"))

                    cursor.insertText("\u201c ", mark)

        # Remove temporary boundary markers after styling.
        # Search again because inserted quote marks have
        # shifted the original document positions.
        if marker:
            while True:
                found = document.find(marker)

                if found.isNull():
                    break

                block = found.block()
                cursor = QTextCursor(block)

                cursor.movePosition(
                    QTextCursor.MoveOperation.StartOfBlock
                )
                cursor.movePosition(
                    QTextCursor.MoveOperation.EndOfBlock,
                    QTextCursor.MoveMode.KeepAnchor
                )
                cursor.removeSelectedText()

                fmt = cursor.blockFormat()
                fmt.setTopMargin(0)
                fmt.setBottomMargin(0)
                fmt.setLineHeight(1, 2)
                cursor.setBlockFormat(fmt)

    def style_inline_code(self, browser):
        document = browser.document()
        block = document.begin()
        spans = []

        while block.isValid():
            iterator = block.begin()

            while not iterator.atEnd():
                fragment = iterator.fragment()

                if fragment.isValid():
                    fmt = fragment.charFormat()

                    families = fmt.fontFamilies() or []
                    family_names = " ".join(
                        str(name) for name in families
                    ).lower()

                    monospace = (
                        fmt.fontFixedPitch()
                        or any(
                            name in family_names
                            for name in (
                                "mono", "consolas", "courier"
                            )
                        )
                    )

                    if monospace:
                        spans.append((
                            fragment.position(),
                            fragment.length()
                        ))

                iterator += 1

            block = block.next()

        for position, length in spans:
            cursor = QTextCursor(document)
            cursor.setPosition(position)
            cursor.setPosition(
                position + length,
                QTextCursor.MoveMode.KeepAnchor
            )

            fmt = QTextCharFormat()
            fmt.setBackground(QColor("#e4eadf"))
            fmt.setForeground(QColor("#40583b"))
            fmt.setFontFamilies(['__ACORN_MONO_FONT__'.replace("__ACORN_UI_FONT__", ("Helvetica Neue" if __import__("sys").platform == "darwin" else "Segoe UI")).replace("__ACORN_MONO_FONT__", ("Menlo" if __import__("sys").platform == "darwin" else "Consolas"))])
            cursor.mergeCharFormat(fmt)

    def render_markdown_section(
        self, browser, markdown, remove_title=False
    ):
        import re
        import uuid

        quote_marker = "ACORNQUOTE" + uuid.uuid4().hex
        browser._quote_marker = quote_marker

        prepared = []
        previous_quote = False

        for line in markdown.splitlines(keepends=True):
            quoted = bool(re.match(r"^ {0,3}>", line))

            if quoted and not previous_quote:
                prepared.append(
                    "\n> " + quote_marker + "\n>\n"
                )

            prepared.append(line)
            previous_quote = quoted

        browser.setMarkdown("".join(prepared))

        from PySide6.QtGui import QTextCursor

        document = browser.document()

        def normalize_title(text):
            return " ".join(text.split()).casefold()

        first = document.begin()

        while first.isValid() and not first.text().strip():
            first = first.next()

        if (
            remove_title
            and first.isValid()
            and first.blockFormat().headingLevel() > 0
            and normalize_title(first.text())
            == normalize_title(self.title.text())
        ):
            cursor = QTextCursor(document)
            cursor.setPosition(first.position())
            following = first.next()

            if following.isValid():
                cursor.setPosition(
                    following.position(),
                    QTextCursor.MoveMode.KeepAnchor
                )
            else:
                cursor.movePosition(
                    QTextCursor.MoveOperation.End,
                    QTextCursor.MoveMode.KeepAnchor
                )

            cursor.removeSelectedText()

        block = document.begin()

        while block.isValid():
            cursor = QTextCursor(block)
            fmt = block.blockFormat()
            level = fmt.headingLevel()

            if level:
                fmt.setTopMargin(
                    {1: 26, 2: 19, 3: 15,
                     4: 12, 5: 10, 6: 9}.get(level, 12)
                )
                fmt.setBottomMargin(5)

                cursor.setBlockFormat(fmt)

                cursor.select(
                    QTextCursor.SelectionType.BlockUnderCursor
                )
                char = cursor.charFormat()
                char.setFontFamilies([self.heading_family])
                char.setFontPointSize(
                    {1: 29, 2: 23, 3: 19,
                     4: 14, 5: 13, 6: 12}.get(level, 12)
                )
                char.setForeground(QColor(
                    "#344633" if level == 1
                    else "#40543b" if level == 2
                    else "#53664a"
                ))
                cursor.mergeCharFormat(char)
            else:
                if block.textList() is not None:
                    fmt.setTopMargin(1)
                    fmt.setBottomMargin(2)
                    fmt.setLineHeight(115, 1)
                else:
                    fmt.setTopMargin(3)
                    fmt.setBottomMargin(7)
                    fmt.setLineHeight(140, 1)

                cursor.setBlockFormat(fmt)

            block = block.next()

        previous_reader = self.reader
        self.reader = browser

        try:
            self.style_literary_quotes()
        finally:
            self.reader = previous_reader

        self.style_inline_code(browser)
        self.style_herbarium_tables(browser)
        self.style_herbarium_tasks(browser)
        self.decorate_herbarium(browser)
        self.style_editorial_alignment(browser)
        browser.fit_document()

    def update_wide_ornament(self):
        from PySide6.QtCore import QByteArray
        from PySide6.QtGui import (
            QFontMetricsF, QPixmap, QPainter
        )
        from PySide6.QtSvg import QSvgRenderer

        if self.reading_width_mode() != "wide":
            return

        document = self.title.document()

        font = self.title.font()
        metrics = QFontMetricsF(font)

        title_width = 0.0
        block = document.begin()

        while block.isValid():
            layout = block.layout()

            if layout is not None and layout.lineCount():
                for index in range(layout.lineCount()):
                    line = layout.lineAt(index)

                    title_width = max(
                        title_width,
                        line.naturalTextWidth()
                    )
            else:
                title_width = max(
                    title_width,
                    metrics.horizontalAdvance(block.text())
                )

            block = block.next()

        available = max(
            1, self.title.viewport().width()
        )

        title_width = min(
            max(1, title_width),
            available
        )

        width = max(1, round(title_width * 0.85))

        inset = max(
            0,
            round(
                document.documentMargin()
                + (title_width - width) / 2
            )
        )

        inset = min(
            inset,
            max(0, available - width)
        )

        self.wide_underline_inset.setFixedWidth(inset)

        middle = width / 2

        if width < 32:
            artwork = f"""
            <path d="M0 7 H{width}"
                  stroke="#b2bda4"
                  stroke-width="0.9"/>
            """
        else:
            artwork = f"""
            <path d="M0 7 H{middle-13}
                     M{middle+13} 7 H{width}"
                  fill="none"
                  stroke="#b2bda4"
                  stroke-width="0.9"/>

            <path d="M{middle} 4.5
                     L{middle+3} 7
                     L{middle} 9.5
                     L{middle-3} 7 Z"
                  fill="#c8b58b"
                  stroke="#b3a078"
                  stroke-width="0.7"/>

            <circle cx="{middle-10}" cy="7"
                    r="1.5" fill="#a8b59a"/>

            <circle cx="{middle+10}" cy="7"
                    r="1.5" fill="#a8b59a"/>
            """

        svg = f"""<svg
            xmlns="http://www.w3.org/2000/svg"
            width="{width}" height="10"
            viewBox="0 4 {width} 10">
            {artwork}
        </svg>"""

        renderer = QSvgRenderer(
            QByteArray(svg.encode("utf-8"))
        )

        pixmap = QPixmap(width * 2, 20)

        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.end()

        pixmap.setDevicePixelRatio(2)

        self.masthead_ornament.setFixedSize(
            width, 10
        )

        self.masthead_ornament.setPixmap(pixmap)

    def center_ticket_title(self):
        from PySide6.QtGui import (
            QTextCursor, QTextBlockFormat
        )

        if not hasattr(self, "masthead_ornament"):
            return

        if getattr(self, "_centering_title", False):
            return

        self._centering_title = True

        previous = self.title.blockSignals(True)

        try:
            reading = self.reading_width_mode() != "wide"

            mode = "reading" if reading else "wide"

            if getattr(self, "_masthead_mode", None) != mode:

                self.title_row.removeWidget(
                    self.title_sprig
                )

                self.flower_layout.removeWidget(
                    self.title_sprig
                )

                if reading:
                    self.wide_title_layout.removeWidget(
                        self.title
                    )

                    self.title_row.removeWidget(
                        self.wide_title_column
                    )

                    self.wide_title_column.hide()

                    self.title_row.addWidget(
                        self.title, 1
                    )

                    self.title.show()

                    # Title above, flowers below.
                    self.flower_layout.insertWidget(
                        2,
                        self.title_sprig,
                        0,
                        Qt.AlignmentFlag.AlignVCenter
                    )

                    self.title_sprig.setFixedSize(
                        48, 54
                    )

                    self.title_sprig.setPixmap(
                        QIcon(
                            asset("herbarium_wildflower")
                        ).pixmap(46, 52)
                    )

                    self.flower_band.show()
                    self.masthead_ornament.hide()

                else:
                    self.title_row.removeWidget(
                        self.title
                    )

                    self.wide_title_layout.insertWidget(
                        0, self.title
                    )

                    self.title_row.addWidget(
                        self.wide_title_column, 1
                    )

                    self.wide_title_column.show()
                    self.title.show()

                    # Flowers beside the left-aligned title.
                    self.title_row.insertWidget(
                        0,
                        self.title_sprig,
                        0,
                        Qt.AlignmentFlag.AlignVCenter
                    )

                    self.title_sprig.setFixedSize(
                        56, 64
                    )

                    self.title_sprig.setPixmap(
                        QIcon(
                            asset("herbarium_wildflower")
                        ).pixmap(54, 61)
                    )

                    self.flower_band.hide()
                    self.masthead_ornament.show()

                self.title_sprig.show()
                self._masthead_mode = mode

            alignment = (
                Qt.AlignmentFlag.AlignHCenter
                if reading
                else Qt.AlignmentFlag.AlignLeft
            )

            document = self.title.document()

            # Apply alignment to every title paragraph
            # without moving the user's editing cursor.

            block = document.begin()

            while block.isValid():
                fmt = block.blockFormat()

                if fmt.alignment() != alignment:
                    cursor = QTextCursor(block)
                    fmt.setAlignment(alignment)
                    cursor.setBlockFormat(fmt)

                block = block.next()

            self.title_group.updateGeometry()

            QTimer.singleShot(
                0, self.title.adjust_height
            )

            self.title._compact_title = not reading

            self.title.adjust_height()

            if not reading:
                QTimer.singleShot(
                    0, self.update_wide_ornament
                )

        finally:
            self.title.blockSignals(previous)
            self._centering_title = False


    def style_editorial_alignment(self, browser):
        from PySide6.QtGui import (
            QTextCursor, QTextFormat,
            QTextTable, QTextLength
        )

        document = browser.document()
        reading = self.reading_width_mode() != "wide"

        block = document.begin()

        while block.isValid():
            cursor = QTextCursor(block)
            fmt = block.blockFormat()

            heading = fmt.headingLevel()

            quote = fmt.intProperty(
                QTextFormat.Property.BlockQuoteLevel
            )

            divider = False
            fragment = block.begin()

            while not fragment.atEnd():
                item = fragment.fragment()

                if item.isValid():
                    char = item.charFormat()

                    if char.isImageFormat():
                        image = char.toImageFormat()

                        if "herbarium_divider" in image.name():
                            divider = True

                fragment += 1

            centered = (
                cursor.currentTable() is not None
                or (
                    reading
                    and (heading > 0 or divider)
                )
            )

            if block.textList() is not None:
                centered = False

            fmt.setAlignment(
                Qt.AlignmentFlag.AlignHCenter
                if centered
                else Qt.AlignmentFlag.AlignLeft
            )

            if heading:
                fmt.setTopMargin(
                    {1: 28, 2: 20, 3: 16,
                     4: 12, 5: 10, 6: 9}.get(heading, 12)
                )

                fmt.setBottomMargin(
                    10 if heading <= 2 else 6
                )

            if quote > 0:
                inset = 36 + (quote - 1) * 24
                fmt.setLeftMargin(inset)
                fmt.setRightMargin(inset)

            cursor.setBlockFormat(fmt)

            block = block.next()

        def visit(frame):
            for child in frame.childFrames():
                if isinstance(child, QTextTable):
                    fmt = child.format()

                    fmt.setAlignment(
                        Qt.AlignmentFlag.AlignHCenter
                    )

                    fmt.setWidth(QTextLength(
                        QTextLength.Type.PercentageLength,
                        96
                    ))

                    child.setFormat(fmt)

                visit(child)

        visit(document.rootFrame())

    def reading_width_mode(self):
        from PySide6.QtCore import QSettings

        mode = QSettings("Acorn", "Acorn").value(
            "appearance/reading_width",
            "comfortable",
            type=str
        )

        return mode if mode in (
            "comfortable", "wide"
        ) else "comfortable"


    def update_width_toggle(self):
        wide = self.reading_width_mode() == "wide"

        self.width_toggle.setText(
            "Wide" if wide else "Reading"
        )

        self.width_toggle.setIcon(
            QIcon(asset(
                "layout_wide" if wide
                else "layout_reading"
            ))
        )

        self.width_toggle.setToolTip(
            "Switch to comfortable reading width"
            if wide else
            "Switch to full-width documentation"
        )


    def apply_reading_width(self, widget):
        from PySide6.QtCore import QObject, QEvent
        from PySide6.QtWidgets import QSizePolicy

        viewport = self.preview_scroll.viewport()

        if not hasattr(self, "_reading_width_watcher"):
            owner = self

            class ReadingWidthWatcher(QObject):
                def eventFilter(self, watched, event):
                    if event.type() == QEvent.Type.Resize:
                        QTimer.singleShot(
                            0, owner.refresh_reading_width
                        )

                    return False

            self._reading_width_watcher = (
                ReadingWidthWatcher(viewport)
            )

            viewport.installEventFilter(
                self._reading_width_watcher
            )

        # Remove the fixed width imposed by Receipt Recall.
        widget.setMinimumWidth(0)
        widget.setMaximumWidth(16777215)

        policy = widget.sizePolicy()

        policy.setHorizontalPolicy(
            QSizePolicy.Policy.Expanding
        )

        widget.setSizePolicy(policy)

        # Let the layout determine the width.
        self.preview_layout.setAlignment(
            widget, Qt.AlignmentFlag(0)
        )

        if isinstance(widget, MarkdownSection):
            QTimer.singleShot(
                0, widget.fit_document
            )


    def refresh_reading_width(self):
        self.center_ticket_title()
        viewport = self.preview_scroll.viewport()

        available = viewport.width()
        wide = self.reading_width_mode() == "wide"

        maximum_reading_width = 920

        if wide:
            margin = 24
        else:
            margin = max(
                40,
                int(available * 0.09),
                (available - maximum_reading_width) // 2
            )

        margin = min(
            margin,
            max(12, (available - 280) // 2)
        )

        current = self.preview_layout.contentsMargins()

        if (
            current.left() != margin
            or current.right() != margin
        ):
            self.preview_layout.setContentsMargins(
                margin, 30, margin, 36
            )

        self.preview_layout.invalidate()
        self.preview_layout.activate()

        for index in range(self.preview_layout.count()):
            widget = self.preview_layout.itemAt(index).widget()

            if isinstance(widget, MarkdownSection):
                widget.fit_document()


    def toggle_reading_width(self):
        from PySide6.QtCore import QSettings

        mode = (
            "comfortable"
            if self.reading_width_mode() == "wide"
            else "wide"
        )

        settings = QSettings("Acorn", "Acorn")
        settings.setValue(
            "appearance/reading_width", mode
        )
        settings.sync()

        self.update_width_toggle()
        self.refresh_reading_width()

        for browser in self.preview_scroll.findChildren(
            MarkdownSection
        ):
            self.style_editorial_alignment(browser)
            browser.fit_document()

        QTimer.singleShot(
            0, self.refresh_reading_width
        )

    def table_striping(self):
        from PySide6.QtCore import QSettings

        mode = QSettings("Acorn", "Acorn").value(
            "appearance/table_striping",
            "columns",
            type=str
        )

        return mode if mode in ("rows", "columns") else "columns"


    def update_table_toggle(self):
        mode = self.table_striping()

        self.table_toggle.setIcon(
            QIcon(asset("table_" + mode))
        )

        self.table_toggle.setText(
            "Columns" if mode == "columns" else "Rows"
        )

        self.table_toggle.setToolTip(
            "Table shading: " + mode.capitalize()
            + ". Click to switch."
        )

        self.table_toggle.setAccessibleName(
            "Switch table shading orientation"
        )

        self.table_toggle.show()


    def toggle_table_striping(self):
        from PySide6.QtCore import QSettings

        mode = (
            "rows" if self.table_striping() == "columns"
            else "columns"
        )

        settings = QSettings("Acorn", "Acorn")

        settings.setValue(
            "appearance/table_striping", mode
        )

        settings.sync()

        self.update_table_toggle()

        if not self.reading:
            return

        # Restyle existing documents in place.
        for browser in self.preview_scroll.findChildren(
            MarkdownSection
        ):
            self.style_herbarium_tables(browser)
            browser.fit_document()

    def style_herbarium_tables(self, browser):
        from PySide6.QtGui import (
            QTextTable,
            QTextFrameFormat,
            QTextLength,
            QTextCharFormat,
            QTextCursor,
            QFont,
            QColor,
            QBrush
        )

        document = browser.document()
        mode = self.table_striping()

        def visit(frame):
            for child in frame.childFrames():
                if isinstance(child, QTextTable):
                    style_table(child)

                visit(child)

        def style_table(table):
            fmt = table.format()

            fmt.setBorder(0)
            fmt.setCellSpacing(0)
            fmt.setCellPadding(8)
            fmt.setTopMargin(5)
            fmt.setBottomMargin(10)
            fmt.setBorderCollapse(True)

            fmt.setWidth(QTextLength(
                QTextLength.Type.PercentageLength, 96
            ))

            fmt.setAlignment(
                Qt.AlignmentFlag.AlignHCenter
            )
            fmt.setHeaderRowCount(1)
            table.setFormat(fmt)

            for row in range(table.rows()):
                for col in range(table.columns()):
                    cell = table.cellAt(row, col)

                    if cell.row() != row or cell.column() != col:
                        continue

                    cf = cell.format().toTableCellFormat()

                    if mode == "columns":
                        if row == 0:
                            background = (
                                "#d5e1cb" if col % 2 == 0
                                else "#e5ebdc"
                            )
                        else:
                            background = (
                                "#e9eee1" if col % 2 == 0
                                else "#faf8f0"
                            )
                    else:
                        background = (
                            "#dce5d3" if row == 0
                            else "#eef1e7" if row % 2 == 0
                            else "#faf8f0"
                        )

                    cf.setBackground(
                        QBrush(QColor(background))
                    )

                    cf.setTopPadding(7)
                    cf.setBottomPadding(7)
                    cf.setLeftPadding(12)
                    cf.setRightPadding(12)

                    # Clear previous orientation borders.
                    cf.setBorder(0)
                    cf.setTopBorder(0)
                    cf.setBottomBorder(0)
                    cf.setLeftBorder(0)
                    cf.setRightBorder(0)

                    border_brush = QBrush(
                        QColor("#d6ddce")
                    )

                    border_style = (
                        QTextFrameFormat.BorderStyle
                        .BorderStyle_Solid
                    )

                    if mode == "columns":
                        if col < table.columns() - 1:
                            cf.setRightBorder(1)
                            cf.setRightBorderBrush(border_brush)
                            cf.setRightBorderStyle(border_style)
                    else:
                        cf.setBottomBorder(1)
                        cf.setBottomBorderBrush(border_brush)
                        cf.setBottomBorderStyle(border_style)

                    cf.setVerticalAlignment(
                        QTextCharFormat.VerticalAlignment.AlignMiddle
                    )

                    cell.setFormat(cf)

                    # Center every paragraph within the cell.
                    cursor = cell.firstCursorPosition()
                    end = cell.lastCursorPosition().position()
                    block = cursor.block()

                    while block.isValid() and block.position() <= end:
                        block_cursor = QTextCursor(block)
                        block_format = block.blockFormat()

                        block_format.setAlignment(
                            Qt.AlignmentFlag.AlignHCenter
                        )

                        block_format.setTopMargin(0)
                        block_format.setBottomMargin(0)

                        block_cursor.setBlockFormat(
                            block_format
                        )

                        block = block.next()

                    if row == 0:
                        cursor = cell.firstCursorPosition()

                        cursor.setPosition(
                            cell.lastCursorPosition().position(),
                            QTextCursor.MoveMode.KeepAnchor
                        )

                        char = QTextCharFormat()

                        char.setFontWeight(
                            QFont.Weight.DemiBold
                        )

                        char.setForeground(
                            QColor("#40543b")
                        )

                        cursor.mergeCharFormat(char)

        visit(document.rootFrame())


    def style_herbarium_tasks(self, browser):
        from PySide6.QtGui import (
            QTextBlockFormat, QTextCursor,
            QTextCharFormat, QColor
        )

        document = browser.document()
        block = document.begin()

        while block.isValid():
            fmt = block.blockFormat()
            marker = fmt.marker()

            if marker == QTextBlockFormat.MarkerType.Checked:
                cursor = QTextCursor(block)

                cursor.movePosition(
                    QTextCursor.MoveOperation.StartOfBlock
                )
                cursor.movePosition(
                    QTextCursor.MoveOperation.EndOfBlock,
                    QTextCursor.MoveMode.KeepAnchor
                )

                char = QTextCharFormat()
                char.setFontStrikeOut(True)
                char.setForeground(QColor("#84917b"))
                cursor.mergeCharFormat(char)

            block = block.next()

    def decorate_herbarium(self, browser):
        import unicodedata

        from PySide6.QtCore import QUrl
        from PySide6.QtGui import (
            QTextCursor, QTextDocument,
            QTextImageFormat, QTextFormat,
            QImage, QPainter
        )
        from PySide6.QtSvg import QSvgRenderer

        document = browser.document()

        def register_art(name, width, height):
            # Rasterize original SVG artwork at 3x resolution
            # for sharp display on high-DPI screens.
            renderer = QSvgRenderer(str(asset(name)))

            if not renderer.isValid():
                return None

            image = QImage(
                width * 3,
                height * 3,
                QImage.Format.Format_ARGB32_Premultiplied
            )

            image.fill(0)

            painter = QPainter(image)
            renderer.render(painter)
            painter.end()

            url = QUrl("herbarium:/" + name)

            document.addResource(
                QTextDocument.ResourceType.ImageResource,
                url,
                image
            )

            fmt = QTextImageFormat()
            fmt.setName(url.toString())
            fmt.setWidth(width)
            fmt.setHeight(height)

            return fmt

        fern = register_art(
            "herbarium_fern", 23, 26
        )

        divider = register_art(
            "herbarium_divider", 300, 39
        )

        def starts_with_emoji(text):
            text = text.lstrip()

            if not text:
                return False

            code = ord(text[0])

            return (
                0x1F000 <= code <= 0x1FAFF
                or 0x2600 <= code <= 0x27BF
                or unicodedata.category(text[0]) == "So"
            )

        headings = []
        rules = []

        block = document.begin()

        while block.isValid():
            fmt = block.blockFormat()

            # Never decorate headings inside quotations.
            quoted = fmt.intProperty(
                QTextFormat.Property.BlockQuoteLevel
            ) > 0

            if (
                fmt.headingLevel() == 2
                and not quoted
                and not starts_with_emoji(block.text())
            ):
                headings.append(block.position())

            if fmt.hasProperty(
                QTextFormat.Property.BlockTrailingHorizontalRulerWidth
            ):
                rules.append(block.position())

            block = block.next()

        # Work backwards to preserve earlier cursor positions.
        operations = (
            [(p, "heading") for p in headings]
            + [(p, "rule") for p in rules]
        )

        for position, kind in sorted(
            operations, reverse=True
        ):
            block = document.findBlock(position)

            if not block.isValid():
                continue

            cursor = QTextCursor(block)

            if kind == "heading" and fern is not None:
                cursor.movePosition(
                    QTextCursor.MoveOperation.StartOfBlock
                )

                original_format = cursor.charFormat()

                cursor.insertImage(fern)
                cursor.insertText(" ", original_format)

            elif kind == "rule" and divider is not None:
                fmt = block.blockFormat()

                fmt.clearProperty(
                    QTextFormat.Property.BlockTrailingHorizontalRulerWidth
                )

                fmt.setAlignment(
                    Qt.AlignmentFlag.AlignCenter
                )

                fmt.setTopMargin(4)
                fmt.setBottomMargin(4)

                cursor.setBlockFormat(fmt)

                cursor.movePosition(
                    QTextCursor.MoveOperation.EndOfBlock
                )

                cursor.insertImage(divider)




    def split_preview(self, markdown):
        lines = markdown.splitlines(keepends=True)
        prose = []
        code = []
        sections = []

        fence = None
        language = ""

        for line in lines:
            stripped = line.rstrip("\
\
")

            if fence is None:
                match = re.match(
                    r"^ {0,3}(`{3,}|~{3,})(.*)$",
                    stripped
                )

                if match:
                    marker = match.group(1)
                    info = match.group(2).strip()

                    if marker[0] == "`" and "`" in info:
                        prose.append(line)
                        continue

                    if prose:
                        sections.append((
                            "markdown", "".join(prose), ""
                        ))
                        prose = []

                    fence = marker
                    language = (
                        info.split()[0] if info else ""
                    )
                    code = []

                else:
                    prose.append(line)

            else:
                closing = re.match(
                    r"^ {0,3}(" +
                    re.escape(fence[0]) +
                    r"{" + str(len(fence)) + r",})[ \	]*$",
                    stripped
                )

                if closing:
                    sections.append((
                        "code", "".join(code), language
                    ))
                    fence = None
                    code = []
                    language = ""

                else:
                    code.append(line)

        if fence is not None:
            sections.append((
                "code", "".join(code), language
            ))

        if prose:
            sections.append((
                "markdown", "".join(prose), ""
            ))

        return sections

    def markdown_task_offsets(self, markdown):
        pattern = re.compile(
            '^[ \\t]*(?:[-+*]|\\d+[.)])[ \\t]+\\[([ xX])\\](?=[ \\t]|$)',
            re.MULTILINE
        )

        offsets = []
        position = 0

        for kind, content, language in self.split_preview(
            markdown
        ):
            start = markdown.find(content, position)

            if start < 0:
                continue

            position = start + len(content)

            if kind == "markdown":
                offsets.extend(
                    start + match.start(1)
                    for match in pattern.finditer(content)
                )

        return offsets

    def update_checklist_progress(self):
        markdown = self.editor.toPlainText()
        offsets = self.markdown_task_offsets(markdown)

        total = len(offsets)
        completed = sum(
            markdown[pos].lower() == "x"
            for pos in offsets
        )

        if total:
            percent = round(100 * completed / total)

            self.checklist_progress.setText(
                f"{completed}/{total} tasks complete"
                f" · {percent}%"
            )
            self.checklist_progress.show()
        else:
            self.checklist_progress.hide()

    def bind_markdown_tasks(self, browser, content, start):
        from PySide6.QtGui import QTextBlockFormat

        pattern = re.compile(
            '^[ \\t]*(?:[-+*]|\\d+[.)])[ \\t]+\\[([ xX])\\](?=[ \\t]|$)',
            re.MULTILINE
        )

        offsets = [
            start + match.start(1)
            for match in pattern.finditer(content)
        ]

        blocks = []
        block = browser.document().begin()

        while block.isValid():
            if block.blockFormat().marker() in (
                QTextBlockFormat.MarkerType.Checked,
                QTextBlockFormat.MarkerType.Unchecked
            ):
                blocks.append(block.blockNumber())

            block = block.next()

        # Fail safely if Qt parsed a different number of
        # tasks than the source mapper identified.
        browser._task_mapping = (
            dict(zip(blocks, offsets))
            if len(blocks) == len(offsets)
            else {}
        )

        ticket_id = self.current

        browser._task_callback = (
            lambda pos, tid=ticket_id:
                self.toggle_markdown_task(pos, tid)
        )

    def toggle_markdown_task(self, position, ticket_id):
        if (
            self.current != ticket_id
            or self.current is None
            or self.trash
            or not self.reading
        ):
            return

        markdown = self.editor.toPlainText()

        if position not in self.markdown_task_offsets(markdown):
            return

        if markdown[position] not in " xX":
            return

        scroll = self.preview_scroll.verticalScrollBar().value()

        replacement = (
            " " if markdown[position].lower() == "x"
            else "x"
        )

        updated = (
            markdown[:position]
            + replacement
            + markdown[position + 1:]
        )

        self.editor.setPlainText(updated)
        self.save(refresh=False)
        self.show_reader()

        def restore_scroll():
            if self.current == ticket_id and self.reading:
                self.preview_scroll.verticalScrollBar().setValue(
                    scroll
                )

        QTimer.singleShot(0, restore_scroll)
        QTimer.singleShot(80, restore_scroll)

    def clear_preview(self):
        while self.preview_layout.count():
            item = self.preview_layout.takeAt(0)
            widget = item.widget()

            if widget is not None:
                widget.hide()
                widget.deleteLater()

    def show_reader(self):
        self.format_toolbar.hide()
        self.paste_timer.stop()
        self.clear_preview()

        markdown = self.editor.toPlainText()
        first_section = True
        source_position = 0

        for kind, content, language in self.split_preview(
            markdown
        ):
            section_start = markdown.find(
                content, source_position
            )

            if section_start >= 0:
                source_position = (
                    section_start + len(content)
                )
            if kind == "code":
                card = CodeCard(content, language)
                self.preview_layout.addWidget(card)
                self.apply_reading_width(card)

            elif content.strip():
                browser = MarkdownSection()

                self.preview_layout.addWidget(browser)
                self.apply_reading_width(browser)

                self.render_markdown_section(
                    browser,
                    content,
                    remove_title=first_section
                )

                if section_start >= 0:
                    self.bind_markdown_tasks(
                        browser, content, section_start
                    )

            first_section = False

        self.preview_layout.addStretch()

        self.pages.setCurrentWidget(self.preview_scroll)
        QTimer.singleShot(0, self.refresh_reading_width)
        self.preview_scroll.verticalScrollBar().setValue(0)

        self.reading = True
        self.update_checklist_progress()
        self.edit_btn.setText("Edit ticket")

    def show_editor(self):
        self.checklist_progress.hide()
        self.format_toolbar.setVisible(
            self.current is not None and not self.trash
        )
        self.paste_timer.stop()
        self.pages.setCurrentWidget(self.editor)
        self.reading = False
        self.edit_btn.setText("Done editing")

    def toggle_reading(self):
        if self.current is None or self.trash:
            return

        if self.reading:
            self.show_editor()
            self.editor.setFocus()
        else:
            self.save()
            self.show_reader()

    def copy_ticket(self):
        if self.current is not None:
            QApplication.clipboard().setText(
                self.editor.toPlainText()
            )
            self.status.setText("Copied to clipboard")

    def switch(self, trash):
        self.hide_dashboard()
        self.save(refresh=False)
        self.trash = trash
        self.clear_editor()
        self.refresh()
        self.select_first()

    def resolve(self):
        if self.current is None:
            return

        self.save(refresh=False)

        with db:
            db.execute(
                "UPDATE tickets SET trashed=?, updated=? WHERE id=?",
                (0 if self.trash else 1, now(), self.current)
            )

        self.clear_editor()
        self.refresh()
        self.select_first()

    def confirm(self, title, text):
        dialog = AcornDialog(
            self, title, text,
            action=(
                "Feed Acorn"
                if title == "Empty trash"
                else title
            ),
            danger=True
        )
        return dialog.exec() == QDialog.DialogCode.Accepted

    def empty_trash(self):
        if not self.confirm(
            "Empty trash",
            "Permanently delete all completed tickets?\n\n"
            "This cannot be undone."
        ):
            return

        with db:
            db.execute("DELETE FROM tickets WHERE trashed=1")

        self.clear_editor()
        self.refresh()

    def folder_prompt(self, title, initial=""):
        dialog = AcornDialog(
            self,
            title,
            "Give your ideas a little home.",
            action=(
                "Create folder"
                if title == "New folder"
                else "Save name"
            ),
            initial=initial
        )

        accepted = (
            dialog.exec() == QDialog.DialogCode.Accepted
        )
        name = dialog.value()

        name = name.strip()[:80]

        if not accepted or not name:
            return None

        if name.casefold() == "unsorted":
            QMessageBox.warning(
                self, "Folder name",
                "Unsorted is a reserved folder name."
            )
            return None

        return name

    def new_folder(self):
        name = self.folder_prompt("New folder")
        if not name:
            return

        self.save(refresh=False)

        try:
            with db:
                cur = db.execute(
                    "INSERT INTO folders (name) VALUES (?)",
                    (name,)
                )
                fid = cur.lastrowid
        except sqlite3.IntegrityError:
            QMessageBox.warning(
                self, "Folder exists",
                "A folder with that name already exists."
            )
            return

        self.trash = False
        self.current_folder = fid
        self.clear_editor()

        with QSignalBlocker(self.search):
            self.search.clear()

        self.task_project_changed()
        self.refresh()
        self.breadcrumb.setText(name)
        self.status.setText("Folder created")

        if (
            hasattr(self, "tasks")
            and self.tasks.folders is not None
        ):
            store = self.tasks.folders

            if store.find(name) is None:
                store.records[name] = {
                    "project_id": fid
                }

                try:
                    store.save()
                    self.tasks.sync_projects()
                except Exception as exc:
                    store.records.pop(name, None)
                    self.tasks.warn(str(exc))

    def rename_folder(self, fid):
        name = self.folder_prompt(
            "Rename folder", self.folder_name(fid)
        )

        if not name:
            return

        try:
            with db:
                db.execute(
                    "UPDATE folders SET name=? WHERE id=?",
                    (name, fid)
                )
        except sqlite3.IntegrityError:
            QMessageBox.warning(
                self, "Folder exists",
                "A folder with that name already exists."
            )
            return

        self.task_project_changed()
        self.refresh()

        if self.current_folder == fid:
            self.breadcrumb.setText(
                name + (" / Ticket" if self.current else "")
            )

    def delete_folder(self, fid):
        if not self.confirm(
            "Delete folder",
            "Delete this folder? Its tickets will move to Unsorted."
        ):
            return

        self.save(refresh=False)

        with db:
            db.execute(
                "UPDATE tickets SET folder_id=NULL WHERE folder_id=?",
                (fid,)
            )
            db.execute(
                "DELETE FROM folders WHERE id=?", (fid,)
            )

        if self.current_folder == fid:
            self.current_folder = None
            self.breadcrumb.setText(
                "Unsorted" + (" / Ticket" if self.current else "")
            )

        self.task_project_changed()
        self.refresh()

    def change_folder(self, index):
        if self.loading or self.current is None or self.trash:
            return

        self.move_to_folder(
            self.current, self.folder.itemData(index)
        )

    def move_to_folder(self, ticket_id, fid):
        self.save(refresh=False)

        with db:
            db.execute(
                "UPDATE tickets SET folder_id=? WHERE id=?",
                (fid, ticket_id)
            )

            if fid is not None:
                db.execute(
                    "UPDATE folders SET expanded=1 WHERE id=?",
                    (fid,)
                )
            else:
                self.unsorted_expanded = True

        if self.current == ticket_id:
            self.current_folder = fid
            self.breadcrumb.setText(
                self.folder_name(fid) + " / Ticket"
            )

        self.refresh()
        self.status.setText("Ticket moved")

    def change_folder_emoji(self, fid):
        from PySide6.QtWidgets import (
            QGridLayout, QSizePolicy
        )

        row = db.execute(
            "SELECT emoji FROM folders WHERE id=?",
            (fid,)
        ).fetchone()

        current = row["emoji"] if row else ""

        dialog = QDialog(self)
        dialog.setWindowTitle("The Icon Almanac")
        dialog.setWindowIcon(QIcon(asset("acorn")))
        dialog.setMinimumWidth(470)
        dialog.resize(510, 650)

        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(22, 20, 22, 20)
        outer.setSpacing(12)

        heading = QLabel("The Icon Almanac")
        heading.setObjectName("dialogHeading")
        outer.addWidget(heading)

        subtitle = QLabel(
            "A little personality for every project."
        )
        subtitle.setObjectName("muted")
        outer.addWidget(subtitle)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        groups = QVBoxLayout(content)
        groups.setContentsMargins(0, 4, 8, 4)
        groups.setSpacing(12)

        collections = [
            ("Woodland",
             "🌰 🍄 🪵 🌲 🌳 🍂 🍁 🌿 ☘️ 🪺 🪶 "
             "🐿️ 🦔 🦊 🦌 🦉 🐇 🦝 🐻 🦡 🐭"),
            ("Botanical",
             "🌷 🌸 🌼 🌻 🪻 🪷 🌹 🥀 💐 🪴 "
             "🌱 🍃 🌾 🌵"),
            ("Cottage & kitchen",
             "🏡 🛖 🧺 🕯️ 🫖 🍵 🥐 🍞 🧈 🍯 "
             "🫙 🥧 🍓 🫐 🍒 🍎 🍐 🍑 🍋 🥨"),
            ("Magic & sky",
             "✨ 🌙 ⭐ 🌟 🪄 🔮 🧚 🦋 🌈 ☁️ "
             "🌦️ ❄️ 🫧 🪽 🪐 ☀️ 🌛"),
            ("Little workshop",
             "📚 📖 📜 ✒️ 🖋️ 📝 🧵 🪡 🧶 🎨 "
             "🗝️ 🧰 ⚙️ 💻 🖥️ 🐛 🐝 🐞 🔬"),
            ("Little companions",
             "🐈 🐈‍⬛ 🐕 🐑 🐐 🐄 🐓 🐣 🦆 "
             "🦢 🐸 🐌 🦦 🐾 🦩 🐦"),
            ("Treasures",
             "💌 🎀 🪞 🪭 🪮 💎 🏺 🪶 🏮 "
             "🎐 🪙 🧸 🎁 🧭 🕰️ 🪟"),
        ]

        field = QLineEdit(current)
        field.setPlaceholderText("Or enter a custom emoji...")
        field.setMaxLength(24)

        preview = QLabel()
        preview.setFixedSize(56, 56)
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)

        emoji_font = (
            "Apple Color Emoji"
            if sys.platform == "darwin"
            else "Segoe UI Emoji"
        )

        preview.setFont(QFont(emoji_font, 28))

        preview.setStyleSheet(
            "background: #e4eadf;"
            "border: 1px solid #c5d4bc;"
            "border-radius: 12px;"
        )

        buttons = []

        def update_selection(text):
            text = text.strip()

            if text:
                preview.setPixmap(QPixmap())
                preview.setText(text)
            else:
                preview.setText("")
                preview.setPixmap(
                    QIcon(asset("folder")).pixmap(32, 32)
                )

            for button, emoji in buttons:
                selected = emoji == text

                button.setStyleSheet(
                    "QPushButton {"
                    "background: "
                    + ("#c7d7be" if selected else "#fffdf8")
                    + "; border: 1px solid "
                    + ("#8ca383" if selected else "#dce3d5")
                    + "; border-radius: 8px;"
                    "padding: 0px;"
                    "}"
                    "QPushButton:hover {"
                    "background: #dce8d3;"
                    "border-color: #91a987;"
                    "}"
                )

        for name, emojis in collections:
            label = QLabel(name)
            label.setStyleSheet(
                "font-family: Georgia;"
                "font-size: 16px;"
                "font-weight: bold;"
                "color: #526d4c;"
            )
            groups.addWidget(label)

            grid = QGridLayout()
            grid.setSpacing(5)

            for index, emoji in enumerate(emojis.split()):
                button = QPushButton(emoji)
                button.setFont(QFont(emoji_font, 20))
                button.setFixedSize(45, 45)
                button.setToolTip(emoji)

                button.setCursor(
                    Qt.CursorShape.PointingHandCursor
                )

                button.setAutoDefault(False)

                button.clicked.connect(
                    lambda checked=False, e=emoji:
                        field.setText(e)
                )

                buttons.append((button, emoji))
                grid.addWidget(button, index // 8, index % 8)

            groups.addLayout(grid)

        groups.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        selection = QHBoxLayout()
        selection.addWidget(preview)

        field_column = QVBoxLayout()
        field_column.addWidget(QLabel("Selected icon"))
        field_column.addWidget(field)

        selection.addLayout(field_column, 1)
        outer.addLayout(selection)

        field.textChanged.connect(update_selection)
        update_selection(current)

        actions = QHBoxLayout()

        reset = QPushButton("Default folder")
        reset.clicked.connect(lambda: field.clear())
        actions.addWidget(reset)

        actions.addStretch()

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(dialog.reject)
        actions.addWidget(cancel)

        confirm = QPushButton("Use icon")
        confirm.setProperty("primary", True)
        confirm.clicked.connect(dialog.accept)
        confirm.setDefault(True)
        actions.addWidget(confirm)

        outer.addLayout(actions)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            with db:
                db.execute(
                    "UPDATE folders SET emoji=? WHERE id=?",
                    (field.text().strip(), fid)
                )

            self.refresh()


    def reset_folder_emoji(self, fid):
        with db:
            db.execute(
                "UPDATE folders SET emoji='' WHERE id=?",
                (fid,)
            )

        self.refresh()

    def context_menu(self, position):
        item = self.tree.itemAt(position)
        if item is None:
            return

        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return

        kind, value = data
        menu = QMenu(self)

        if kind == "folder" and value is not None:
            menu.addAction(
                "Change folder icon...",
                lambda: self.change_folder_emoji(value)
            )

            menu.addAction(
                "Restore original icon",
                lambda: self.reset_folder_emoji(value)
            )

            menu.addSeparator()

            menu.addAction(
                "Rename folder",
                lambda: self.rename_folder(value)
            )
            menu.addAction(
                "Delete folder",
                lambda: self.delete_folder(value)
            )

        elif kind == "ticket" and not self.trash:
            submenu = menu.addMenu("Move to folder")

            submenu.addAction(
                "Unsorted",
                lambda: self.move_to_folder(value, None)
            )

            for row in db.execute(
                "SELECT * FROM folders ORDER BY name COLLATE NOCASE"
            ):
                fid = row["id"]

                submenu.addAction(
                    row["name"],
                    lambda checked=False, f=fid:
                    self.move_to_folder(value, f)
                )
        else:
            return

        menu.exec(self.tree.viewport().mapToGlobal(position))

    def closeEvent(self, event):
        if hasattr(self, "forage"):
            if not self.forage.shutdown():
                event.ignore()
                return

        if hasattr(self, "tasks"):
            if not self.tasks.shutdown():
                event.ignore()
                return

        if hasattr(self, "project_task_panel"):
            self.project_task_panel.save_state()

        self.settings.setValue(
            "window_geometry", self.saveGeometry()
        )
        self.settings.setValue(
            "splitter_state", self.splitter.saveState()
        )
        self.settings.sync()

        if hasattr(self, "library"):
            self.library.timer.stop()

        self.paste_timer.stop()
        self.save(refresh=False)

        if hasattr(self, "library"):
            self.library.shutdown()

        db.close()
        event.accept()


    def shortcut_definitions(self):
        return [
            ("new_ticket", "New ticket", "Ctrl+N", "Notebook"),
            ("new_folder", "New folder", "Ctrl+Shift+N", "Notebook"),
            ("resolve", "Resolve / restore ticket", "Ctrl+R", "Notebook"),
            ("edit", "Edit / read ticket", "Ctrl+E", "Notebook"),
            ("save", "Save and close editor", "Ctrl+S", "Notebook"),
            ("copy", "Copy ticket", "Ctrl+Shift+C", "Notebook"),
            ("search", "Search tickets", "Ctrl+F", "Notebook"),
            ("quick_capture", "Quick capture task", "Ctrl+`", "Notebook"),
            ("little_list", "Open the little list", "F1", "Notebook"),

            ("bold", "Bold", "Ctrl+B", "Markdown editor"),
            ("italic", "Italic", "Ctrl+I", "Markdown editor"),
            ("strike", "Strikethrough", "", "Markdown editor"),
            ("h1", "Heading 1", "Ctrl+1", "Markdown editor"),
            ("h2", "Heading 2", "Ctrl+2", "Markdown editor"),
            ("h3", "Heading 3", "Ctrl+3", "Markdown editor"),
            ("number", "Numbered list", "Ctrl+Shift+7", "Markdown editor"),
            ("bullet", "Bullet list", "Ctrl+Shift+8", "Markdown editor"),
            ("check", "Checklist", "Ctrl+Shift+9", "Markdown editor"),
            ("quote", "Attributed quotation", "Ctrl+Shift+Q", "Markdown editor"),
            ("code", "Inline code", "", "Markdown editor"),
            ("codeblock", "Code block", "", "Markdown editor"),
            ("link", "Insert link", "", "Markdown editor"),
            ("rule", "Horizontal divider", "", "Markdown editor"),

            # System-wide; registered by Pocket Acorn, not by Acorn.
            ("pocket_capture", "Pocket Acorn, from anywhere",
             POCKET_DEFAULT_SHORTCUT, "Pocket Acorn"),
        ]

    def shortcut_values(self):
        from PySide6.QtGui import QKeySequence

        return {
            key: QKeySequence.fromString(
                str(self.settings.value(
                    "shortcuts/" + key, default
                )),
                QKeySequence.SequenceFormat.PortableText
            ).toString(
                QKeySequence.SequenceFormat.PortableText
            )
            for key, label, default, group
            in self.shortcut_definitions()
        }

    def install_keyboard_shortcuts(self):
        from PySide6.QtGui import QShortcut, QKeySequence

        # Retire our previous shortcut objects before rebuilding.
        for shortcut in getattr(self, "keyboard_shortcuts", []):
            shortcut.setEnabled(False)
            shortcut.deleteLater()

        self.keyboard_shortcuts = []
        values = self.shortcut_values()

        def click(button):
            if button.isEnabled() and button.isVisible():
                button.click()

        def focus_search():
            self.search.setFocus()
            self.search.selectAll()

        def save_and_close():
            if self.current is None or self.trash:
                return

            self.save()

            if not self.reading:
                self.show_reader()

        callbacks = {
            "new_ticket": self.new_ticket,
            "new_folder": self.new_folder,
            "resolve": lambda: click(self.complete_btn),
            "edit": lambda: click(self.edit_btn),
            "save": save_and_close,
            "copy": lambda: click(self.copy_btn),
            "search": focus_search,
            "quick_capture": self.tasks.quick_capture,
            "little_list": self.tasks.show_list,
        }

        def bind(key, callback, parent, context):
            sequence = QKeySequence.fromString(
                values[key],
                QKeySequence.SequenceFormat.PortableText
            )

            if sequence.isEmpty():
                return

            shortcut = QShortcut(sequence, parent)
            shortcut.setContext(context)
            shortcut.activated.connect(callback)

            self.keyboard_shortcuts.append(shortcut)

        for key, label, default, group in self.shortcut_definitions():
            if group == "Pocket Acorn":
                continue

            if group == "Notebook":
                bind(
                    key,
                    callbacks[key],
                    self,
                    Qt.ShortcutContext.WindowShortcut
                )
            else:
                bind(
                    key,
                    lambda c=key: self.format_markdown(c),
                    self.editor,
                    Qt.ShortcutContext.WidgetWithChildrenShortcut
                )

        hints = {
            "+ new ticket": "new_ticket",
            "+ folder": "new_folder",
            "mark resolved": "resolve",
            "restore ticket": "resolve",
            "copy ticket": "copy",
            "edit ticket": "edit",
            "done editing": "edit",
        }

        for button in self.findChildren(QPushButton):
            label = button.text().strip().casefold()

            key = button.property("shortcutCommand")

            if not key:
                key = hints.get(label)

            if key:
                description = next(
                    name for ident, name, default, group
                    in self.shortcut_definitions()
                    if ident == key
                )

                binding = values.get(key, "")

                button.setToolTip(
                    description +
                    (" (" + binding + ")" if binding else "")
                )

    def open_field_manual(self):
        from PySide6.QtGui import QKeySequence
        from PySide6.QtWidgets import (
            QDialog, QKeySequenceEdit, QScrollArea,
            QGridLayout, QFrame, QWidget
        )

        # Pocket Acorn may have changed its shortcut meanwhile.
        self.settings.sync()

        definitions = self.shortcut_definitions()
        values = self.shortcut_values()

        portable = QKeySequence.SequenceFormat.PortableText

        dialog = QDialog(self)
        dialog.setWindowTitle("The Squirrel's Field Manual")
        dialog.setWindowIcon(QIcon(asset("keyboard")))
        dialog.resize(610, 760)
        dialog.setMinimumSize(490, 460)

        dialog.setStyleSheet("""
            QDialog {
                background: #f5f0e4;
                color: #526047;
            }

            QWidget#manualContent {
                background: #f5f0e4;
            }

            QLabel {
                background: transparent;
                border: none;
                color: #526047;
                font-size: 12px;
            }

            QLabel#manualHeading {
                font-family: Georgia;
                font-size: 23px;
                font-weight: normal;
                color: #43573a;
            }

            QLabel#manualSubtitle {
                font-family: Georgia;
                font-size: 12px;
                font-style: italic;
                color: #858b73;
            }

            QLabel#manualSection {
                font-size: 10px;
                font-weight: bold;
                color: #77866a;
            }

            QLabel#manualFootnote {
                font-family: Georgia;
                font-size: 10px;
                font-style: italic;
                color: #93937e;
            }

            QFrame#shortcutRow {
                background: #faf7ee;
                border: 1px solid #e1dfd1;
                border-radius: 8px;
            }

            QFrame#shortcutRow QLabel {
                background: transparent;
                border: none;
            }

            QKeySequenceEdit {
                background: #e1e7d6;
                color: #53664a;
                border: 1px solid #bcc9ad;
                border-bottom: 2px solid #a8b89a;
                border-radius: 6px;
                padding: 2px;
                min-height: 25px;
            }

            QKeySequenceEdit QLineEdit {
                background: transparent;
                border: none;
                color: #53664a;
                padding: 3px;
                selection-background-color: #a9b998;
                selection-color: #35482e;
            }

            QKeySequenceEdit:focus {
                background: #edf2e5;
                border: 1px solid #819c74;
            }

            QScrollArea {
                background: transparent;
                border: none;
            }

            QScrollBar:vertical {
                background: #ede8db;
                width: 7px;
                border-radius: 3px;
                margin: 0;
            }

            QScrollBar::handle:vertical {
                background: #a7b695;
                border-radius: 3px;
                min-height: 32px;
            }

            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {
                height: 0;
            }

            QScrollBar::add-page:vertical,
            QScrollBar::sub-page:vertical {
                background: transparent;
            }

            QPushButton {
                background: #e5e7d9;
                border: 1px solid #cdd3bf;
                border-radius: 8px;
                color: #526047;
                padding: 9px 13px;
                font-size: 12px;
            }

            QPushButton:hover {
                background: #dce4d1;
                border-color: #a7b695;
            }

            QPushButton:pressed {
                background: #cdd9c0;
            }

            QPushButton[primary="true"] {
                background: #657d56;
                color: #fffaf0;
                border: 1px solid #5b714e;
            }

            QPushButton[primary="true"]:hover {
                background: #748b65;
            }

            QPushButton:disabled {
                background: #e4dfd4;
                color: #a4a193;
                border-color: #d8d4c9;
            }
        """)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(9)

        def botanical(name, width, height):
            illustration = QLabel()
            illustration.setPixmap(
                QIcon(asset(name)).pixmap(width, height)
            )
            illustration.setFixedSize(width, height)
            illustration.setAlignment(
                Qt.AlignmentFlag.AlignCenter
            )
            illustration.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents
            )
            return illustration

        header = QHBoxLayout()
        header.setSpacing(4)

        header.addWidget(
            botanical("botanical_corner_left", 66, 86),
            0,
            Qt.AlignmentFlag.AlignVCenter
        )

        headings = QVBoxLayout()
        headings.setSpacing(4)

        emblem = botanical("keyboard", 52, 46)

        headings.addWidget(
            emblem, 0, Qt.AlignmentFlag.AlignHCenter
        )

        heading = QLabel("The Squirrel's Field Manual")
        heading.setObjectName("manualHeading")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setWordWrap(True)
        headings.addWidget(heading)

        subtitle = QLabel(
            "A woodland guide to the art of pressing things."
        )
        subtitle.setObjectName("manualSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        headings.addWidget(subtitle)

        header.addLayout(headings, 1)

        header.addWidget(
            botanical("botanical_corner_right", 66, 86),
            0,
            Qt.AlignmentFlag.AlignVCenter
        )

        layout.addLayout(header)

        instructions = QLabel(
            "Click a shortcut and press your preferred key "
            "combination. Use the small cross to clear a binding."
        )
        instructions.setWordWrap(True)
        layout.addWidget(instructions)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        content = QWidget()
        content.setObjectName("manualContent")
        rows = QVBoxLayout(content)
        rows.setContentsMargins(0, 4, 4, 4)
        rows.setSpacing(6)

        editors = {}
        frames = {}
        previous_group = None

        for key, label, default, group in definitions:
            if group != previous_group:
                section = QLabel(group.upper())
                section.setObjectName("manualSection")
                section.setAlignment(
                    Qt.AlignmentFlag.AlignCenter
                )

                section_row = QHBoxLayout()
                section_row.setSpacing(8)
                section_row.addStretch()

                section_row.addWidget(
                    botanical(
                        "botanical_branch_left", 74, 23
                    )
                )

                section_row.addWidget(section)

                section_row.addWidget(
                    botanical(
                        "botanical_branch_right", 74, 23
                    )
                )

                section_row.addStretch()

                rows.addSpacing(6)
                rows.addLayout(section_row)
                previous_group = group

            frame = QFrame()
            frame.setObjectName("shortcutRow")
            row = QHBoxLayout(frame)
            row.setContentsMargins(12, 4, 8, 4)

            name = QLabel(label)
            row.addWidget(name, 1)

            editor = QKeySequenceEdit(
                QKeySequence.fromString(values[key], portable)
            )

            editor.setMaximumSequenceLength(1)
            editor.setClearButtonEnabled(True)
            editor.setFixedWidth(158)

            row.addWidget(editor)

            editors[key] = editor
            frames[key] = frame

            rows.addWidget(frame)

        rows.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        feedback = QLabel(
            "Unassigned shortcuts are optional."
        )
        feedback.setWordWrap(True)
        layout.addWidget(feedback)

        from PySide6.QtWidgets import QCheckBox

        pocket_login = QCheckBox(
            "Start Pocket Acorn when I log in"
        )
        pocket_login.setToolTip(
            "Pocket Acorn captures little thoughts from anywhere. "
            "Press Cmd/Ctrl+, in its window for its own settings."
        )
        pocket_login.setChecked(
            str(self.settings.value(POCKET_LOGIN_KEY, True)).lower()
            not in ("false", "0", "no")
        )
        layout.addWidget(pocket_login)

        buttons = QHBoxLayout()

        reset = QPushButton("Restore defaults")
        cancel = QPushButton("Cancel")
        apply = QPushButton("Save shortcuts")
        apply.setProperty("primary", True)

        # Avoid accidental acceptance while capturing keys.
        for button in (reset, cancel, apply):
            button.setAutoDefault(False)

        buttons.addWidget(reset)
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(apply)

        layout.addWidget(
            botanical(
                "botanical_acorn_divider", 230, 32
            ),
            0,
            Qt.AlignmentFlag.AlignHCenter
        )

        layout.addLayout(buttons)

        footnote = QLabel(
            "Approved by the Woodland Faculty "
            "of Applied Squirrelry."
        )
        footnote.setObjectName("manualFootnote")
        footnote.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        footnote.setWordWrap(True)
        layout.addWidget(footnote)

        labels = {
            key: label
            for key, label, default, group in definitions
        }

        # Preserve normal text editing and clipboard operations.
        reserved = {
            QKeySequence(k).toString(portable)
            for k in (
                "Ctrl+A", "Ctrl+C", "Ctrl+V", "Ctrl+X",
                "Ctrl+Z", "Ctrl+Y", "Ctrl+Shift+Z",
                "Ctrl+Backspace", "Ctrl+Delete",
                "Alt+F4", "Alt+Tab", "Ctrl+Alt+Delete"
            )
        }

        def validate():
            used = {}
            problems = []
            invalid = set()

            for key, editor in editors.items():
                sequence = editor.keySequence()
                binding = sequence.toString(portable)

                if not binding:
                    continue

                if binding in reserved:
                    problems.append(
                        binding + " is reserved for normal editing."
                    )
                    invalid.add(key)

                combination = sequence[0]
                modifiers = combination.keyboardModifiers()

                allowed_modifiers = (
                    Qt.KeyboardModifier.ControlModifier |
                    Qt.KeyboardModifier.AltModifier |
                    Qt.KeyboardModifier.MetaModifier
                )

                function_key = (
                    Qt.Key.Key_F1.value
                    <= combination.key().value
                    <= Qt.Key.Key_F35.value
                )

                if not (modifiers & allowed_modifiers) and not function_key:
                    problems.append(
                        binding + " needs Ctrl, Alt or Meta."
                    )
                    invalid.add(key)

                if binding in used:
                    other = used[binding]
                    problems.append(
                        binding + " is assigned to both " +
                        labels[other] + " and " + labels[key] + "."
                    )
                    invalid.update((key, other))
                else:
                    used[binding] = key

            for key, editor in editors.items():
                editor.setStyleSheet(
                    "border: 1px solid #b46b5d;"
                    "background: #f7e4df;"
                    if key in invalid else ""
                )

            if problems:
                feedback.setText(problems[0])
                feedback.setStyleSheet("color: #a35b50;")
            else:
                feedback.setText(
                    "All shortcuts are ready to use."
                )
                feedback.setStyleSheet("color: #718b65;")

            apply.setEnabled(not problems)
            return not problems

        def restore_defaults():
            for key, label, default, group in definitions:
                editors[key].setKeySequence(
                    QKeySequence.fromString(default, portable)
                )

            validate()

        def commit():
            if not validate():
                return

            for key, editor in editors.items():
                self.settings.setValue(
                    "shortcuts/" + key,
                    editor.keySequence().toString(portable)
                )

            self.settings.setValue(
                POCKET_LOGIN_KEY, pocket_login.isChecked()
            )

            self.settings.sync()

            # Apply Launch at Login now, even while Pocket is stopped.
            try:
                import acorn_pocket_platform
                acorn_pocket_platform.current().login_item.ensure(
                    pocket_login.isChecked()
                )
            except Exception as exc:
                print("Pocket Acorn login item:", exc, file=sys.stderr)

            # Pocket Acorn re-registers its system-wide shortcut.
            try:
                import acorn_pocket
                acorn_pocket.notify("reload")
            except Exception:
                pass

            dialog.accept()

        for editor in editors.values():
            editor.keySequenceChanged.connect(
                lambda sequence: validate()
            )

        reset.clicked.connect(restore_defaults)
        cancel.clicked.connect(dialog.reject)
        apply.clicked.connect(commit)

        validate()

        # Suspend notebook shortcuts during key capture.
        for shortcut in self.keyboard_shortcuts:
            shortcut.setEnabled(False)

        try:
            dialog.exec()
        finally:
            self.install_keyboard_shortcuts()




if __name__ == "__main__":
    import ctypes
    import os

    if os.name == "nt":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Nordkalla.Acorn.Notebook"
        )

    app = QApplication(sys.argv)
    app.setApplicationName("Acorn")
    app.setStyle("Fusion")
    app.setWindowIcon(
        QIcon(str(ASSETS / "acorn.ico"))
    )
    app.setStyleSheet(
        STYLE.replace("@ASSETS@", ASSETS.as_posix())
    )

    window = Acorn()
    window.show()

    sys.exit(app.exec())
