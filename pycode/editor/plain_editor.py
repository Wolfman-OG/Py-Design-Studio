"""Simple fallback editor used when Qt WebEngine (needed for Monaco) is missing.

Same API as MonacoEditor, so the rest of Py Design Studio doesn't care which one runs.
Force it with the environment variable PYCODE_PLAIN_EDITOR=1.
"""
from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QFontDatabase, QTextCursor, QTextOption
from PySide6.QtWidgets import QInputDialog, QMessageBox, QPlainTextEdit, QStackedWidget


class PlainEditor(QStackedWidget):
    engine_name = "Basic editor (Qt WebEngine not available)"
    ready = Signal()
    cursor_changed = Signal(int, int)
    dirty_changed = Signal(str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._edits: dict[str, QPlainTextEdit] = {}
        self._font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        self._font.setPointSize(12)
        self._wrap = False
        self.is_ready = True
        QTimer.singleShot(0, self.ready.emit)

    def _current(self) -> QPlainTextEdit | None:
        w = self.currentWidget()
        return w if isinstance(w, QPlainTextEdit) else None

    def open_document(self, doc_id, text, language):
        if doc_id in self._edits:
            self.show_document(doc_id)
            return
        edit = QPlainTextEdit()
        edit.setFont(self._font)
        edit.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere if self._wrap else QTextOption.NoWrap)
        edit.setPlainText(text)
        edit.document().setModified(False)
        edit.document().modificationChanged.connect(lambda m, i=doc_id: self.dirty_changed.emit(i, m))
        edit.cursorPositionChanged.connect(lambda e=edit: self._emit_cursor(e))
        self._edits[doc_id] = edit
        self.addWidget(edit)
        self.show_document(doc_id)

    def _emit_cursor(self, edit):
        c = edit.textCursor()
        self.cursor_changed.emit(c.blockNumber() + 1, c.positionInBlock() + 1)

    def show_document(self, doc_id):
        edit = self._edits.get(doc_id)
        if edit:
            self.setCurrentWidget(edit)
            edit.setFocus()
            self._emit_cursor(edit)

    def close_document(self, doc_id):
        edit = self._edits.pop(doc_id, None)
        if edit:
            self.removeWidget(edit)
            edit.deleteLater()

    def get_value(self, doc_id, callback):
        edit = self._edits.get(doc_id)
        callback(edit.toPlainText() if edit else None)

    def replace_all(self, doc_id, text):
        edit = self._edits.get(doc_id)
        if edit and edit.toPlainText() != text:
            cur = edit.textCursor()
            cur.select(cur.SelectionType.Document)
            cur.insertText(text)

    def set_value(self, doc_id, text):
        edit = self._edits.get(doc_id)
        if edit and edit.toPlainText() != text:
            edit.setPlainText(text)
        if edit:
            edit.document().setModified(False)

    def mark_saved(self, doc_id):
        edit = self._edits.get(doc_id)
        if edit:
            edit.document().setModified(False)

    def set_language(self, doc_id, language):
        pass  # no syntax colouring in the fallback editor

    def set_theme(self, resolved, custom_name="", custom_monaco=None):
        pass  # follows the application palette

    def set_options(self, options):
        if "fontSize" in options:
            self._font.setPointSize(max(6, int(options["fontSize"]) - 2))
        if "wordWrap" in options:
            self._wrap = options["wordWrap"] == "on"
        for edit in self._edits.values():
            edit.setFont(self._font)
            edit.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere if self._wrap else QTextOption.NoWrap)

    def run_action(self, name):
        edit = self._current()
        if not edit:
            return
        simple = {"undo": edit.undo, "redo": edit.redo, "cut": edit.cut, "copy": edit.copy,
                  "paste": edit.paste, "selectAll": edit.selectAll}
        if name in simple:
            simple[name]()
        elif name == "find":
            text, ok = QInputDialog.getText(self, "Find", "Find:")
            if ok and text and not edit.find(text):
                edit.moveCursor(QTextCursor.Start)
                if not edit.find(text):
                    QMessageBox.information(self, "Find", f"'{text}' was not found.")
        elif name == "gotoLine":
            line, ok = QInputDialog.getInt(self, "Go to Line", "Line:", 1, 1, edit.blockCount())
            if ok:
                block = edit.document().findBlockByNumber(line - 1)
                edit.setTextCursor(QTextCursor(block))
        elif name == "replace":
            QMessageBox.information(self, "Replace", "Replace needs the Monaco editor (Qt WebEngine).")

    def reveal(self, doc_id, line, col=1):
        self.show_document(doc_id)
        edit = self._edits.get(doc_id)
        if edit:
            block = edit.document().findBlockByNumber(max(0, line - 1))
            cursor = QTextCursor(block)
            cursor.movePosition(QTextCursor.Right, n=max(0, min(col - 1, block.length() - 1)))
            edit.setTextCursor(cursor)
            edit.centerCursor()

    def set_markers(self, doc_id, markers, owner="pycode-build"):
        pass  # no squiggles in the basic editor

    # Smart features and debugging need the Monaco editor; these keep the API complete.
    def track_changes(self, doc_id, on): pass
    def enable_lsp(self, *args): pass
    def lsp_reply(self, *args): pass
    def apply_edits(self, *args): pass
    def toggle_breakpoint(self): pass
    def set_breakpoints(self, *args): pass
    def show_exec_line(self, doc_id, line): self.reveal(doc_id, line)
    def clear_exec_line(self): pass
    def set_ai_completion(self, *args): pass
    def ai_reply(self, *args): pass

    def get_selection(self, callback):
        edit = self._current()
        if not edit:
            callback(None)
            return
        cur = edit.textCursor()
        doc_id = next((k for k, v in self._edits.items() if v is edit), None)
        callback({"id": doc_id, "text": cur.selectedText().replace("\u2029", "\n"),
                  "startLine": edit.document().findBlock(cur.selectionStart()).blockNumber() + 1,
                  "endLine": edit.document().findBlock(cur.selectionEnd()).blockNumber() + 1,
                  "line": cur.blockNumber() + 1})

    def insert_text(self, text):
        edit = self._current()
        if edit:
            edit.insertPlainText(text)

    def focus_editor(self):
        edit = self._current()
        if edit:
            edit.setFocus()
