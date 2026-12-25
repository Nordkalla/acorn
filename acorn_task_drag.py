"""Native drag-and-drop support for the Little List."""

from PySide6.QtCore import Qt, QMimeData, QTimer
from PySide6.QtGui import QDrag, QPainter, QColor
from PySide6.QtWidgets import (
    QApplication, QWidget, QPushButton
)

MIME = "application/x-acorn-task-id"


class TaskDragHandle(QWidget):

    def __init__(self, ident):
        super().__init__()

        self.ident = str(ident)
        self.origin = None

        self.setFixedSize(18, 26)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip(
            "Drag to reorder or move to another category"
        )
        self.setAccessibleName("Drag task")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(
            QPainter.RenderHint.Antialiasing
        )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#91a987"))

        for x in (6, 12):
            for y in (7, 13, 19):
                painter.drawEllipse(x - 1, y - 1, 3, 3)

        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origin = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            self.origin is None
            or not event.buttons() & Qt.MouseButton.LeftButton
        ):
            return

        distance = (
            event.position().toPoint() - self.origin
        ).manhattanLength()

        if distance < QApplication.startDragDistance():
            return

        self.origin = None

        mime = QMimeData()
        mime.setData(MIME, self.ident.encode("utf-8"))

        drag = QDrag(self)
        drag.setMimeData(mime)

        row = self.parentWidget()

        if row is not None:
            pixmap = row.grab()

            if not pixmap.isNull():
                drag.setPixmap(pixmap)

        drag.exec(Qt.DropAction.MoveAction)

        from shiboken6 import isValid

        if isValid(self):
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mouseReleaseEvent(self, event):
        self.origin = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        event.accept()


class TaskDropMixin:

    def configure_drop(
        self, callback, category, target=None
    ):
        self.drop_callback = callback
        self.drop_category = category
        self.drop_target = target
        self.drop_original_style = None

        self.setAcceptDrops(True)

    def dragged_id(self, event):
        if not event.mimeData().hasFormat(MIME):
            return None

        try:
            return bytes(
                event.mimeData().data(MIME)
            ).decode("utf-8")
        except UnicodeDecodeError:
            return None

    def valid_drop(self, event):
        ident = self.dragged_id(event)

        return (
            ident is not None
            and ident != self.drop_target
        )

    def show_drop_highlight(self, event):
        if self.drop_original_style is None:
            self.drop_original_style = self.styleSheet()

        if self.drop_target is None:
            border = "border: 2px solid #819b73;"
        elif event.position().y() < self.height() / 2:
            border = "border-top: 3px solid #819b73;"
        else:
            border = "border-bottom: 3px solid #819b73;"

        selector = (
            "#" + self.objectName()
            if self.objectName()
            else "QPushButton"
        )

        self.setStyleSheet(
            self.drop_original_style
            + selector
            + " { background: #d5e2cc; "
            + border
            + " }"
        )

    def clear_drop_highlight(self):
        if self.drop_original_style is not None:
            self.setStyleSheet(self.drop_original_style)
            self.drop_original_style = None

    def dragEnterEvent(self, event):
        if self.valid_drop(event):
            self.show_drop_highlight(event)
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self.valid_drop(event):
            self.show_drop_highlight(event)
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        else:
            self.clear_drop_highlight()
            event.ignore()

    def dragLeaveEvent(self, event):
        self.clear_drop_highlight()
        event.accept()

    def dropEvent(self, event):
        self.clear_drop_highlight()

        if not self.valid_drop(event):
            event.ignore()
            return

        ident = self.dragged_id(event)
        category = self.drop_category
        target = self.drop_target

        before = (
            event.position().y() < self.height() / 2
        )

        callback = self.drop_callback

        # Defer mutation until the native drag operation
        # has returned, avoiding destruction of its source.
        QTimer.singleShot(
            0,
            lambda: callback(
                ident, category, target, before
            )
        )

        event.setDropAction(Qt.DropAction.MoveAction)
        event.accept()


class CategoryDropButton(TaskDropMixin, QPushButton):

    def __init__(self, text, category, callback):
        super().__init__(text)

        self.configure_drop(
            callback, category
        )

        self.setToolTip(
            "Click to collapse or expand. "
            "Drop a task here to move it into this category."
        )
