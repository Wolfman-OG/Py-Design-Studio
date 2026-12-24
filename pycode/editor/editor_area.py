"""Tabbed editor area: tab bar + one shared editor engine (Monaco or fallback).

Handles opening, saving, Save As, dirty markers and "save changes?" prompts.
"""
import itertools
import os

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QMessageBox, QStackedWidget, QTabBar,
                               QToolButton, QVBoxLayout, QWidget)

from pycode import languages

MAX_FILE_MB = 20


def create_engine(parent=None):
    """Monaco if Qt WebEngine is installed, otherwise the basic editor."""
    if not os.environ.get("PYCODE_PLAIN_EDITOR"):
        try:
            from pycode.editor.monaco_view import MonacoEditor
            return MonacoEditor(parent)
        except ImportError:
            pass
    from pycode.editor.plain_editor import PlainEditor
    return PlainEditor(parent)


class Document:
    _untitled = itertools.count(1)

    def __init__(self, doc_id: str, path: str | None, language: str):
        self.id = doc_id
        self.path = path
        self.language = language
        self.dirty = False
        self.view = "code"            # Phase 13: "design" for forms shown in Py Design Studio's designer
        self.untitled_name = None if path else f"Untitled-{next(Document._untitled)}"

    @property
    def title(self) -> str:
        return os.path.basename(self.path) if self.path else self.untitled_name


class EditorArea(QWidget):
    current_changed = Signal(object)   # Document | None
    cursor_changed = Signal(int, int)
    file_saved = Signal(str)
    message = Signal(str)
    run_clicked = Signal()
    document_opened = Signal(object)   # Document
    document_closed = Signal(object)   # Document
    designer_created = Signal(object, object)   # Document, FormDesignerView (Phase 13)

    def __init__(self, welcome: QWidget, parent=None):
        super().__init__(parent)
        self._ids = itertools.count(1)
        self.docs: dict[str, Document] = {}
        self.designers: dict = {}          # doc id -> FormDesignerView

        self.tabs = QTabBar()
        self.tabs.setObjectName("EditorTabs")
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.tabs.tabCloseRequested.connect(self.close_tab)

        self.engine = create_engine(self)
        self.engine.cursor_changed.connect(self.cursor_changed)
        self.engine.dirty_changed.connect(self._on_dirty)

        self.stack = QStackedWidget()
        self.stack.addWidget(welcome)
        self.stack.addWidget(self.engine)

        self.run_button = QToolButton(text="▶  Run", toolTip="Run (F5). With breakpoints set, F5 starts debugging.")
        self.run_button.setObjectName("RunButton")
        self.run_button.clicked.connect(self.run_clicked)
        self.tab_row = QWidget()
        row = QHBoxLayout(self.tab_row)
        row.setContentsMargins(0, 0, 4, 0)
        row.setSpacing(0)
        row.addWidget(self.tabs, 1)
        self.design_button = QToolButton(text="◧  Design", toolTip="Show this form in Py Design Studio's designer")
        self.design_button.setObjectName("RunButton")
        self.design_button.clicked.connect(lambda: self.current_doc() and self.set_view(self.current_doc(), "design"))
        self.design_button.hide()
        row.addWidget(self.design_button)
        row.addWidget(self.run_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.tab_row)
        layout.addWidget(self.stack)
        self._update_visibility()

    # ---- helpers --------------------------------------------------------
    def _index_of(self, doc_id: str) -> int:
        for i in range(self.tabs.count()):
            if self.tabs.tabData(i) == doc_id:
                return i
        return -1

    def _refresh_tab(self, doc: Document):
        i = self._index_of(doc.id)
        if i >= 0:
            self.tabs.setTabText(i, doc.title + ("  ●" if doc.dirty else ""))
            self.tabs.setTabToolTip(i, doc.path or doc.title)

    def _update_visibility(self):
        has_tabs = self.tabs.count() > 0
        self.tab_row.setVisible(has_tabs)
        doc = self.current_doc()
        if not has_tabs:
            self.stack.setCurrentIndex(0)
        elif doc is not None and doc.view == "design" and doc.id in self.designers:
            self.stack.setCurrentWidget(self.designers[doc.id])
        else:
            self.stack.setCurrentWidget(self.engine)
        from pycode.designer.builtin.model import detect_format
        self.design_button.setVisible(bool(doc and doc.path and detect_format(doc.path) and doc.view != "design"))

    def current_doc(self) -> Document | None:
        i = self.tabs.currentIndex()
        return self.docs.get(self.tabs.tabData(i)) if i >= 0 else None

    def dirty_docs(self) -> list[Document]:
        return [d for d in self.docs.values() if d.dirty]

    def find_by_path(self, path: str) -> Document | None:
        norm = os.path.normcase(os.path.abspath(path))
        return next((d for d in self.docs.values()
                     if d.path and os.path.normcase(os.path.abspath(d.path)) == norm), None)

    # ---- opening --------------------------------------------------------
    def _add(self, path: str | None, text: str, language: str) -> Document:
        doc = Document(f"doc{next(self._ids)}", path, language)
        self.docs[doc.id] = doc
        self.engine.open_document(doc.id, text, language)
        self.tabs.blockSignals(True)
        i = self.tabs.addTab(doc.title)
        self.tabs.setTabData(i, doc.id)
        self.tabs.blockSignals(False)
        self._refresh_tab(doc)
        self._update_visibility()
        if self.tabs.currentIndex() == i:
            self._on_tab_changed(i)
        else:
            self.tabs.setCurrentIndex(i)
        return doc

    def new_document(self, language: str = "plaintext", text: str = "") -> Document:
        return self._add(None, text, language)

    def open_file(self, path: str) -> Document | None:
        existing = self.find_by_path(path)
        if existing:
            self.tabs.setCurrentIndex(self._index_of(existing.id))
            return existing
        try:
            size_mb = os.path.getsize(path) / (1024 * 1024)
            if size_mb > MAX_FILE_MB:
                answer = QMessageBox.question(self, "Large file",
                                              f"{os.path.basename(path)} is {size_mb:.0f} MB. Open it anyway?")
                if answer != QMessageBox.Yes:
                    return None
            with open(path, "rb") as fh:
                raw = fh.read()
        except OSError as exc:
            QMessageBox.critical(self, "Cannot open file", f"{path}\n\n{exc}")
            return None
        if b"\x00" in raw[:8192]:
            QMessageBox.information(self, "Binary file",
                                    f"{os.path.basename(path)} looks like a binary file and can't be edited as text.")
            return None
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
        language, _ = languages.detect(path)
        doc = self._add(os.path.abspath(path), text, language)
        self.message.emit(f"Opened {path}")
        self.document_opened.emit(doc)
        return doc

    def goto(self, path: str, line: int, col: int = 1) -> Document | None:
        """Open a file (if needed) and put the cursor on line:col."""
        doc = self.open_file(path)
        if doc:
            self.engine.reveal(doc.id, line, col)
        return doc

    def reload_from_disk(self) -> list[str]:
        """Reload open files that changed on disk (after git pull/switch/discard).
        Files with unsaved edits are left alone; their names are returned."""
        skipped = []
        for doc in list(self.docs.values()):
            if not doc.path:
                continue
            if not os.path.isfile(doc.path):
                continue
            if doc.dirty:
                skipped.append(doc.title)
                continue
            try:
                with open(doc.path, "rb") as fh:
                    raw = fh.read()
                text = raw.decode("utf-8-sig")
            except (OSError, UnicodeDecodeError):
                continue
            self.engine.set_value(doc.id, text)
            if doc.view == "design" and doc.id in self.designers:
                self.designers[doc.id].load(text)
        return skipped

    def set_markers(self, doc: Document, problems):
        self.engine.set_markers(doc.id, [{"line": p.line, "col": p.col, "severity": p.severity,
                                          "message": p.message, "source": p.source} for p in problems])

    # ---- saving ---------------------------------------------------------
    def save(self, doc: Document | None = None, then=None, save_as: bool = False):
        """Save a document. then(ok: bool) is called when finished."""
        doc = doc or self.current_doc()
        done = then or (lambda ok: None)
        if doc is None:
            done(False)
            return
        if save_as or not doc.path:
            start = doc.path or os.path.join(os.getcwd(), doc.title)
            path, _ = QFileDialog.getSaveFileName(self, "Save As", start)
            if not path:
                done(False)
                return
            doc.path = os.path.abspath(path)
            new_lang, _ = languages.detect(path)
            if new_lang != "plaintext" or doc.language == "plaintext":
                doc.language = new_lang
                self.engine.set_language(doc.id, new_lang)

        def write(text):
            if text is None:  # editor doesn't know this document — never write an empty file
                QMessageBox.critical(self, "Save failed", f"Could not read the editor contents for {doc.title}.")
                done(False)
                return
            try:
                with open(doc.path, "w", encoding="utf-8", newline="") as fh:
                    fh.write(text)
            except OSError as exc:
                QMessageBox.critical(self, "Save failed", f"{doc.path}\n\n{exc}")
                done(False)
                return
            self.engine.mark_saved(doc.id)
            doc.dirty = False
            self._refresh_tab(doc)
            self.file_saved.emit(doc.path)
            self.message.emit(f"Saved {doc.path}")
            if doc is self.current_doc():
                self.current_changed.emit(doc)
            done(True)

        self.engine.get_value(doc.id, write)

    def save_all(self, then=None):
        pending = self.dirty_docs()
        done = then or (lambda ok: None)

        def step(ok=True):
            if not ok:
                done(False)
            elif pending:
                self.save(pending.pop(0), step)
            else:
                done(True)

        step()

    # ---- closing --------------------------------------------------------
    def _remove(self, doc: Document):
        self.document_closed.emit(doc)
        view = self.designers.pop(doc.id, None)
        if view is not None:
            self.stack.removeWidget(view)
            view.deleteLater()
        i = self._index_of(doc.id)
        self.engine.close_document(doc.id)
        self.docs.pop(doc.id, None)
        if i >= 0:
            self.tabs.removeTab(i)
        self._update_visibility()
        if not self.docs:
            self.current_changed.emit(None)

    def close_tab(self, index: int):
        doc = self.docs.get(self.tabs.tabData(index))
        if doc:
            self.close_document(doc)

    def close_document(self, doc: Document):
        if doc.dirty:
            self.tabs.setCurrentIndex(self._index_of(doc.id))
            answer = QMessageBox.question(
                self, "Unsaved changes", f"Save changes to {doc.title}?",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
            if answer == QMessageBox.Cancel:
                return
            if answer == QMessageBox.Save:
                self.save(doc, lambda ok: ok and self._remove(doc))
                return
        self._remove(doc)

    def close_current(self):
        doc = self.current_doc()
        if doc:
            self.close_document(doc)

    def discard_all(self):
        for doc in list(self.docs.values()):
            self._remove(doc)

    # ---- language mode --------------------------------------------------
    def set_current_language(self, language: str):
        doc = self.current_doc()
        if doc:
            doc.language = language
            self.engine.set_language(doc.id, language)
            self.current_changed.emit(doc)

    # ---- signals from the engine / tab bar ------------------------------
    def _on_dirty(self, doc_id: str, dirty: bool):
        doc = self.docs.get(doc_id)
        if doc and doc.dirty != dirty:
            doc.dirty = dirty
            self._refresh_tab(doc)
            if doc is self.current_doc():
                self.current_changed.emit(doc)

    def _on_tab_changed(self, index: int):
        doc = self.docs.get(self.tabs.tabData(index)) if index >= 0 else None
        if doc:
            self.engine.show_document(doc.id)
        self._update_visibility()
        self.current_changed.emit(doc)

    # ---- Py Design Studio's designer (Phase 13) -------------------------------------
    def open_design(self, path: str) -> Document | None:
        """Open a form (.ui / .fxml / .axaml) in the Design view."""
        doc = self.open_file(path)
        if doc:
            self.set_view(doc, "design")
        return doc

    def set_view(self, doc: Document, view: str):
        from pycode.designer.builtin.model import detect_format
        fmt = detect_format(doc.path or "")
        if view == "design" and fmt:
            designer = self.designers.get(doc.id)
            if designer is None:
                from pycode.designer.builtin.view import FormDesignerView
                designer = FormDesignerView(fmt, self)
                designer.text_changed.connect(lambda text, d=doc: self.engine.replace_all(d.id, text))
                designer.code_view_requested.connect(lambda d=doc: self.set_view(d, "code"))
                self.designers[doc.id] = designer
                self.stack.addWidget(designer)
                self.designer_created.emit(doc, designer)

            def got(text):
                if text is None or not designer.load(text):
                    doc.view = "code"
                    self.message.emit(f"{doc.title} can't be shown in the designer: {designer.error}")
                else:
                    doc.view = "design"
                self._update_visibility()
                self.current_changed.emit(doc)
            self.engine.get_value(doc.id, got)
        else:
            doc.view = "code"
            self._update_visibility()
            self.current_changed.emit(doc)
