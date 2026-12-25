"""Forage search workspace for Acorn."""

from pathlib import Path
import threading

from PySide6.QtCore import (
    Qt, QObject, Signal, QRunnable,
    QThreadPool, QTimer, QSignalBlocker
)
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QLineEdit,
    QComboBox, QCheckBox, QScrollArea,
    QProgressBar, QDialog, QFormLayout,
    QMessageBox
)

from acorn_search import ForageIndex, acorn_documents
from acorn_embeddings import (
    EmbeddingConfig, EmbeddingProvider
)

from acorn_search_related import (
    refine_results,
    related_documents,
    duplicate_documents,
    relevant_snippet
)

ROOT = Path(__file__).resolve().parent

STYLE = """
QWidget#forageWorkspace {
    background: #fcf9f0;
    color: #40583a;
}
QFrame#forageResult {
    background: #fffdf7;
    border: 1px solid #d5dfcc;
    border-radius: 10px;
}
QLineEdit, QComboBox {
    background: #fffdf7;
    border: 1px solid #b9cbae;
    border-radius: 7px;
    padding: 7px;
    color: #40583a;
}
QPushButton {
    background: #dfe8d6;
    color: #40583a;
    border: 1px solid #b9cbae;
    border-radius: 7px;
    padding: 7px 12px;
}
QPushButton:hover {
    background: #cadbc1;
}
QPushButton:disabled {
    color: #9aa494;
}
QProgressBar {
    border: 1px solid #c5d3bc;
    border-radius: 5px;
    background: #e8eddf;
    text-align: center;
}
QProgressBar::chunk {
    background: #91ad7e;
    border-radius: 4px;
}
"""


class WorkerSignals(QObject):
    progress = Signal(int, int)
    phase = Signal(str)
    result = Signal(object)
    error = Signal(str)
    finished = Signal()


class SearchWorker(QRunnable):

    def __init__(
        self, documents, config, query,
        mode, filters, embed_enabled,
        rebuild=False,
        operation="search",
        source_uid=None,
        threshold=0.45
    ):
        super().__init__()

        self.documents = documents
        self.config = config
        self.query = query
        self.mode = mode
        self.filters = filters
        self.embed_enabled = embed_enabled
        self.rebuild = rebuild
        self.operation = operation
        self.source_uid = source_uid
        self.threshold = threshold

        self.signals = WorkerSignals()
        self.cancelled = threading.Event()

    def cancel(self):
        self.cancelled.set()

    def run(self):
        index = None
        warning = ""

        try:
            self.signals.phase.emit(
                "Updating local search index..."
            )

            index = ForageIndex(
                ROOT / "acorn_search.db",
                EmbeddingProvider(self.config)
            )

            if self.rebuild:
                index.synchronize([])

            index.synchronize(self.documents)

            if self.cancelled.is_set():
                return

            if (
                self.embed_enabled
                and self.mode != "keyword"
            ):
                self.signals.phase.emit(
                    "Preparing semantic index..."
                )

                try:
                    index.index_embeddings(
                        progress=lambda done, total:
                            self.signals.progress.emit(
                                done, total
                            ),
                        cancelled=self.cancelled.is_set
                    )

                except Exception as exc:
                    warning = (
                        "Semantic indexing incomplete: "
                        + str(exc)
                    )

            if self.cancelled.is_set():
                return

            self.signals.phase.emit("Searching...")

            mode = (
                self.mode
                if self.embed_enabled
                else "keyword"
            )

            if warning:
                mode = "keyword"

            if self.operation == "related":
                if warning:
                    raise RuntimeError(warning)

                results = related_documents(
                    index, self.config,
                    self.source_uid,
                    threshold=max(
                        0.50, self.threshold
                    )
                )

            elif self.operation == "duplicates":
                if warning:
                    raise RuntimeError(warning)

                results = duplicate_documents(
                    index, self.config,
                    threshold=max(
                        0.75, self.threshold
                    ),
                    cancelled=self.cancelled.is_set
                )

            else:
                results = refine_results(
                    index, self.query,
                    mode, self.filters,
                    threshold=self.threshold
                )

            if self.cancelled.is_set():
                return

            self.signals.result.emit({
                "results": results,
                "stats": index.statistics(),
                "warning": (
                    warning or index.last_warning
                ),
                "mode": mode,
                "operation": self.operation,
                "query": self.query
            })

        except Exception as exc:
            self.signals.error.emit(str(exc))

        finally:
            if index is not None:
                index.close()

            self.signals.finished.emit()


class ForageSettings(QDialog):

    def __init__(self, parent, settings):
        super().__init__(parent)

        self.settings = settings
        self.setWindowTitle("Forage settings")
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.endpoint = QLineEdit(
            settings.value(
                "forage/endpoint",
                "http://127.0.0.1:1234/v1"
            )
        )

        self.model = QLineEdit(
            settings.value(
                "forage/model",
                "text-embedding-nomic-embed-text-v1.5"
            )
        )

        self.document_prefix = QLineEdit(
            settings.value(
                "forage/document_prefix",
                "search_document: "
            )
        )

        self.query_prefix = QLineEdit(
            settings.value(
                "forage/query_prefix",
                "search_query: "
            )
        )

        self.enabled = QCheckBox(
            "Enable semantic indexing"
        )

        self.enabled.setChecked(
            settings.value(
                "forage/semantic_enabled",
                True,
                type=bool
            )
        )

        form.addRow("Embedding endpoint", self.endpoint)
        form.addRow("Embedding model", self.model)
        form.addRow("Document prefix", self.document_prefix)
        form.addRow("Query prefix", self.query_prefix)
        form.addRow(self.enabled)

        layout.addLayout(form)

        hint = QLabel(
            "Forage sends ticket and task text to the "
            "configured embedding endpoint. The default "
            "is your local LM Studio server. Changing "
            "the model or prefixes creates a new "
            "embedding cache."
        )

        hint.setWordWrap(True)
        layout.addWidget(hint)

        buttons = QHBoxLayout()
        buttons.addStretch()

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)

        save = QPushButton("Save settings")
        save.clicked.connect(self.accept)

        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def accept(self):
        from urllib.parse import urlparse

        endpoint = self.endpoint.text().strip()
        model = self.model.text().strip()
        parsed = urlparse(endpoint)

        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or not model
        ):
            QMessageBox.warning(
                self,
                "Invalid configuration",
                "Enter an HTTP endpoint and model name."
            )
            return

        if (
            self.enabled.isChecked()
            and parsed.hostname not in (
                "127.0.0.1", "localhost", "::1"
            )
        ):
            answer = QMessageBox.question(
                self,
                "External embedding endpoint",
                "Your notebook text will be sent to "
                "this server. Continue?",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel
            )

            if answer != QMessageBox.StandardButton.Yes:
                return

        for key, value in (
            ("endpoint", endpoint),
            ("model", model),
            (
                "document_prefix",
                self.document_prefix.text()
            ),
            ("query_prefix", self.query_prefix.text()),
            (
                "semantic_enabled",
                self.enabled.isChecked()
            )
        ):
            self.settings.setValue(
                "forage/" + key, value
            )

        self.settings.sync()
        super().accept()


class ForageWorkspace(QWidget):

    def __init__(self, owner, database):
        super().__init__()

        self.owner = owner
        self.database = database
        self.settings = owner.settings
        self.worker = None
        self.pending_search = False
        self.closing = False

        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)

        self.setObjectName("forageWorkspace")
        self.setStyleSheet(STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()

        heading = QLabel("Forage")
        heading.setStyleSheet(
            "font-family: Georgia;"
            "font-size: 32px;"
            "font-weight: bold;"
            "color: #40583a;"
        )

        header.addWidget(heading, 1)

        settings_button = QPushButton("Settings")
        settings_button.clicked.connect(
            self.open_settings
        )

        header.addWidget(settings_button)

        back = QPushButton("Return to notebook")
        back.clicked.connect(owner.hide_forage)
        header.addWidget(back)

        layout.addLayout(header)

        subtitle = QLabel(
            "Find what you've tucked away."
        )

        subtitle.setStyleSheet(
            "color: #71896a; font-style: italic;"
        )

        layout.addWidget(subtitle)

        search_row = QHBoxLayout()

        self.query = QLineEdit()
        self.query.setPlaceholderText(
            "Search your ideas, tasks and projects..."
        )
        self.query.returnPressed.connect(
            self.start_search
        )

        search_row.addWidget(self.query, 1)

        self.search_button = QPushButton("Search")
        self.search_button.clicked.connect(
            lambda: self.start_search()
        )
        search_row.addWidget(self.search_button)

        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(
            self.cancel_search
        )
        self.cancel_button.hide()
        search_row.addWidget(self.cancel_button)

        layout.addLayout(search_row)

        filters = QHBoxLayout()

        self.mode = QComboBox()

        for name, value in (
            ("Hybrid search", "hybrid"),
            ("Keyword search", "keyword"),
            ("Semantic search", "semantic")
        ):
            self.mode.addItem(name, value)

        filters.addWidget(self.mode)

        self.project = QComboBox()
        self.project.addItem("All projects", None)
        filters.addWidget(self.project, 1)

        self.kind = QComboBox()

        for name, value in (
            ("All content", None),
            ("Tickets", "ticket"),
            ("Little List tasks", "task"),
            ("Notebook projects", "project"),
            ("Independent folders", "folder")
        ):
            self.kind.addItem(name, value)

        filters.addWidget(self.kind)

        self.status_filter = QComboBox()

        for name, value in (
            ("Any status", None),
            ("Open", "open"),
            ("Resolved tickets", "resolved"),
            ("Completed tasks", "completed")
        ):
            self.status_filter.addItem(name, value)

        filters.addWidget(self.status_filter)

        layout.addLayout(filters)

        discovery = QHBoxLayout()

        discovery.addWidget(
            QLabel("Semantic relevance:")
        )

        self.relevance = QComboBox()

        for label, value in (
            ("Broad", 0.30),
            ("Balanced", 0.45),
            ("Focused", 0.55),
            ("Strict", 0.65)
        ):
            self.relevance.addItem(label, value)

        self.relevance.setCurrentIndex(1)
        discovery.addWidget(self.relevance)

        discovery.addStretch()

        self.duplicate_threshold = QComboBox()

        for label, value in (
            ("Possible overlap", 0.75),
            ("Likely overlap", 0.85),
            ("Very similar", 0.92)
        ):
            self.duplicate_threshold.addItem(
                label, value
            )

        self.duplicate_threshold.setCurrentIndex(1)

        discovery.addWidget(
            self.duplicate_threshold
        )

        duplicates = QPushButton(
            "Find duplicates"
        )

        duplicates.clicked.connect(
            self.find_duplicates
        )

        discovery.addWidget(duplicates)
        layout.addLayout(discovery)

        self.progress = QProgressBar()
        self.progress.hide()
        layout.addWidget(self.progress)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(
            QFrame.Shape.NoFrame
        )

        self.content = QWidget()
        self.content.setStyleSheet(
            "background: #fcf9f0;"
        )

        self.results = QVBoxLayout(self.content)
        self.results.setContentsMargins(0, 4, 4, 4)
        self.results.setSpacing(9)

        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll, 1)

        footer = QHBoxLayout()

        self.status = QLabel(
            "Ready to explore your notebook."
        )
        self.status.setWordWrap(True)
        self.status.setStyleSheet(
            "color: #71896a;"
        )

        footer.addWidget(self.status, 1)

        rebuild = QPushButton("Rebuild index")
        rebuild.clicked.connect(self.rebuild_index)
        footer.addWidget(rebuild)

        layout.addLayout(footer)

        self.show_message(
            "What are we looking for today?"
        )

    def config(self):
        return EmbeddingConfig(
            endpoint=self.settings.value(
                "forage/endpoint",
                "http://127.0.0.1:1234/v1"
            ),
            model=self.settings.value(
                "forage/model",
                "text-embedding-nomic-embed-text-v1.5"
            ),
            document_prefix=self.settings.value(
                "forage/document_prefix",
                "search_document: "
            ),
            query_prefix=self.settings.value(
                "forage/query_prefix",
                "search_query: "
            ),
            timeout=15.0
        )

    def semantic_enabled(self):
        return self.settings.value(
            "forage/semantic_enabled",
            True,
            type=bool
        )

    def snapshot(self):
        self.owner.save(refresh=False)

        return acorn_documents(
            self.database,
            self.owner.tasks.tasks,
            getattr(
                self.owner.tasks,
                "folders",
                None
            )
        )

    def activate(self):
        documents = self.snapshot()

        selected = self.project.currentData()

        with QSignalBlocker(self.project):
            self.project.clear()
            self.project.addItem(
                "All projects", None
            )

            for name in sorted(
                {
                    doc.project
                    for doc in documents
                    if doc.project
                },
                key=str.casefold
            ):
                self.project.addItem(name, name)

            index = self.project.findData(selected)
            self.project.setCurrentIndex(
                max(0, index)
            )

        self.query.setFocus()

    def open_settings(self):
        if self.worker is not None:
            self.status.setText(
                "Cancel the current search first."
            )
            return

        dialog = ForageSettings(
            self, self.settings
        )

        if dialog.exec():
            self.status.setText(
                "Settings saved. Ready to search."
            )

    def clear_results(self):
        while self.results.count():
            item = self.results.takeAt(0)

            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

    def show_message(self, message):
        self.clear_results()

        label = QLabel(message)
        label.setWordWrap(True)
        label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        label.setStyleSheet(
            "color: #87937d;"
            "font-family: Georgia;"
            "font-style: italic;"
            "padding: 35px;"
        )

        self.results.addWidget(label)
        self.results.addStretch()

    def find_duplicates(self):
        self.start_search(operation="duplicates")

    def find_related(self, result):
        self.start_search(
            operation="related",
            source_uid=result["uid"]
        )

    def start_search(
        self, rebuild=False,
        operation="search",
        source_uid=None
    ):
        if self.closing:
            return

        if self.worker is not None:
            self.pending_search = True
            self.worker.cancel()
            return

        query = self.query.text().strip()

        if (
            not query
            and not rebuild
            and operation == "search"
        ):
            self.show_message(
                "Enter a word, phrase or idea to search."
            )
            return

        if operation != "search":
            if not self.semantic_enabled():
                self.status.setText(
                    "Enable semantic indexing first."
                )
                return

        documents = self.snapshot()

        filters = {
            "kind": self.kind.currentData(),
            "project": self.project.currentData(),
            "status": self.status_filter.currentData()
        }

        worker = SearchWorker(
            documents,
            self.config(),
            query,
            (
                self.mode.currentData()
                if operation == "search"
                else "semantic"
            ),
            filters,
            self.semantic_enabled(),
            rebuild=rebuild,
            operation=operation,
            source_uid=source_uid,
            threshold=(
                self.duplicate_threshold.currentData()
                if operation == "duplicates"
                else self.relevance.currentData()
            )
        )

        self.worker = worker

        worker.signals.progress.connect(
            self.update_progress
        )
        worker.signals.phase.connect(
            self.status.setText
        )
        worker.signals.result.connect(
            self.display_results
        )
        worker.signals.error.connect(
            self.display_error
        )
        worker.signals.finished.connect(
            self.worker_finished
        )

        self.search_button.setEnabled(False)
        self.cancel_button.show()

        self.progress.setRange(0, 0)
        self.progress.show()

        self.pool.start(worker)

    def update_progress(self, done, total):
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(done)

        self.status.setText(
            f"Embedding documents: {done}/{total}"
        )

    def cancel_search(self):
        self.pending_search = False

        if self.worker is not None:
            self.worker.cancel()

        self.status.setText(
            "Cancelling after the current request..."
        )

    def worker_finished(self):
        was_cancelled = (
            self.worker is not None
            and self.worker.cancelled.is_set()
        )

        self.worker = None
        self.progress.hide()
        self.cancel_button.hide()
        self.search_button.setEnabled(True)

        if was_cancelled:
            self.status.setText("Search cancelled.")

        if self.pending_search and not self.closing:
            self.pending_search = False
            QTimer.singleShot(0, self.start_search)

    def display_error(self, error):
        self.show_message(
            "Forage couldn't complete this search."
        )
        self.status.setText(error)

    def display_results(self, payload):
        if (
            self.worker is not None
            and self.worker.cancelled.is_set()
        ):
            return

        self.clear_results()

        self.result_query = payload.get(
            "query", ""
        )

        self.result_operation = payload.get(
            "operation", "search"
        )

        results = payload["results"]
        stats = payload["stats"]

        for result in results:
            self.add_result(result)

        if not results:
            label = QLabel(
                "No matching ideas found."
                if self.query.text().strip()
                else "Index updated. Ready to search."
            )

            label.setAlignment(
                Qt.AlignmentFlag.AlignCenter
            )

            self.results.addWidget(label)

        self.results.addStretch()

        message = (
            f"{len(results)} results · "
            f"{stats['documents']} indexed · "
            f"{stats['embedded_documents']} embedded"
        )

        if self.result_operation == "related":
            message = "Related ideas · " + message

        elif self.result_operation == "duplicates":
            message = (
                "Potential overlaps · " + message
            )

        QTimer.singleShot(
            0,
            lambda: self.scroll.verticalScrollBar()
                .setValue(0)
        )

        if payload["warning"]:
            message += " · " + payload["warning"]

        self.status.setText(message)

    def add_result(self, result):
        card = QFrame()
        card.setObjectName("forageResult")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(13, 11, 13, 11)
        layout.setSpacing(5)

        metadata = " · ".join(
            value for value in (
                result["project"],
                result["kind"].title(),
                result["status"].title()
            )
            if value
        )

        similarity = result.get(
            "semantic_score"
        )

        if similarity is not None:
            metadata += (
                f" · Similarity {similarity:.2f}"
            )

        if result.get("keyword_match"):
            metadata += " · Keyword match"

        caption = QLabel(metadata)
        caption.setTextFormat(
            Qt.TextFormat.PlainText
        )
        caption.setStyleSheet(
            "color: #71896a; font-size: 11px;"
        )

        layout.addWidget(caption)

        title = QLabel(result["title"])
        title.setTextFormat(
            Qt.TextFormat.PlainText
        )
        title.setWordWrap(True)
        title.setStyleSheet(
            "font-size: 16px;"
            "font-weight: bold;"
            "color: #40583a;"
        )

        layout.addWidget(title)

        body = result.get("body", "").strip()

        if body:
            snippet = relevant_snippet(
                body,
                getattr(self, "result_query", "")
            )

            preview = QLabel(snippet)
            preview.setTextFormat(
                Qt.TextFormat.PlainText
            )
            preview.setWordWrap(True)
            preview.setStyleSheet(
                "color: #64785d;"
            )

            layout.addWidget(preview)

        duplicate = result.get("duplicate_of")

        if duplicate:
            match = QLabel(
                "Potential overlap with: "
                + duplicate["title"]
            )

            match.setTextFormat(
                Qt.TextFormat.PlainText
            )
            match.setWordWrap(True)
            match.setStyleSheet(
                "background: #e8eddf;"
                "color: #40583a;"
                "padding: 9px;"
                "border-radius: 6px;"
            )
            layout.addWidget(match)

        actions = QHBoxLayout()

        if self.semantic_enabled():
            related = QPushButton("Find similar")

            related.clicked.connect(
                lambda checked=False, item=result:
                    self.find_related(item)
            )

            actions.addWidget(related)

        if duplicate:
            other = QPushButton("Open overlap")

            other.clicked.connect(
                lambda checked=False, item=duplicate:
                    self.open_result(item)
            )

            actions.addWidget(other)

        actions.addStretch()

        open_button = QPushButton(
            "Open ticket"
            if result["kind"] == "ticket"
            else "Open in Little List"
            if result["kind"] in ("task", "folder")
            else "Open project"
        )

        open_button.clicked.connect(
            lambda checked=False, item=result:
                self.open_result(item)
        )

        actions.addWidget(open_button)
        layout.addLayout(actions)

        self.results.addWidget(card)

    def open_result(self, result):
        kind = result["kind"]

        if kind == "ticket":
            ident = int(result["reference"])

            row = self.database.execute(
                "SELECT trashed, folder_id "
                "FROM tickets WHERE id=?",
                (ident,)
            ).fetchone()

            if row is None:
                self.status.setText(
                    "This ticket no longer exists."
                )
                return

            self.owner.save(refresh=False)
            self.owner.hide_forage()
            self.owner.trash = bool(row["trashed"])
            self.owner.current_folder = row["folder_id"]

            with QSignalBlocker(self.owner.search):
                self.owner.search.clear()

            self.owner.load(ident)
            self.owner.refresh()

        elif kind == "project":
            ident = int(result["reference"])

            if ident not in self.owner.task_projects():
                self.status.setText(
                    "This project no longer exists."
                )
                return

            self.owner.save(refresh=False)
            self.owner.hide_forage()
            self.owner.trash = False
            self.owner.current_folder = ident
            self.owner.clear_editor()

            with QSignalBlocker(self.owner.search):
                self.owner.search.clear()

            self.owner.refresh()
            self.owner.breadcrumb.setText(
                self.owner.folder_name(ident)
            )

        else:
            category = result["reference"]

            if kind == "task":
                task = next(
                    (
                        task
                        for task in self.owner.tasks.tasks
                        if task["id"] == result["reference"]
                    ),
                    None
                )

                if task is None:
                    self.status.setText(
                        "This task no longer exists."
                    )
                    return

                category = task.get("category") or ""

            self.owner.tasks.show_list()
            dialog = self.owner.tasks.list_dialog

            if dialog is not None:
                dialog.collapsed_categories.discard(
                    category
                )
                dialog.category_entry.setEditText(
                    category
                )
                dialog.refresh()

    def rebuild_index(self):
        if self.worker is not None:
            self.status.setText(
                "Cancel the current search first."
            )
            return

        answer = QMessageBox.question(
            self,
            "Rebuild Forage index?",
            "Rebuild the disposable search index? "
            "Your original tickets and tasks will "
            "not be changed.",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel
        )

        if answer == QMessageBox.StandardButton.Yes:
            self.start_search(rebuild=True)

    def shutdown(self):
        self.closing = True
        self.pending_search = False

        if self.worker is not None:
            self.worker.cancel()

        if not self.pool.waitForDone(100):
            self.closing = False
            self.status.setText(
                "Finishing the current embedding request. "
                "Please close Acorn again shortly."
            )
            return False

        return True
