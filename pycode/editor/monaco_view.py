"""Monaco (the VS Code editor) hosted inside a Qt WebEngine view.

Python -> JavaScript: window.pycode.<function>(...) via runJavaScript.
JavaScript -> Python: the "bridge" QObject exposed over QWebChannel.
Calls made before the page has loaded are queued and replayed once ready.
"""
import json
import os
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

WEB_DIR = Path(__file__).resolve().parent / "web"


class _Bridge(QObject):
    ready = Signal()
    cursor = Signal(int, int)
    dirty = Signal(str, bool)
    lsp_request = Signal(int, str, str, str)
    doc_changed = Signal(str, str)
    breakpoints = Signal(str, list)
    ai_complete = Signal(int, str, str, str)
    ai_cancel = Signal(int)

    @Slot(int, str, str, str)
    def aiComplete(self, req_id, doc_id, prefix, suffix):
        self.ai_complete.emit(req_id, doc_id, prefix, suffix)

    @Slot(int)
    def aiCancel(self, req_id):
        self.ai_cancel.emit(req_id)

    @Slot()
    def editorReady(self):
        self.ready.emit()

    @Slot(int, int)
    def cursorMoved(self, line, col):
        self.cursor.emit(line, col)

    @Slot(str, bool)
    def dirtyChanged(self, doc_id, dirty):
        self.dirty.emit(doc_id, dirty)

    @Slot(int, str, str, str)
    def lspRequest(self, req_id, doc_id, method, params):
        self.lsp_request.emit(req_id, doc_id, method, params)

    @Slot(str, str)
    def docChanged(self, doc_id, text):
        self.doc_changed.emit(doc_id, text)

    @Slot(str, str)
    def breakpointsChanged(self, doc_id, lines_json):
        try:
            self.breakpoints.emit(doc_id, [int(x) for x in json.loads(lines_json)])
        except (ValueError, TypeError):
            pass


class _Page(QWebEnginePage):
    """Prints editor JavaScript console output when PYCODE_DEBUG=1."""

    def javaScriptConsoleMessage(self, level, message, line, source):
        if os.environ.get("PYCODE_DEBUG"):
            print(f"[editor] {message} ({os.path.basename(source)}:{line})")


class MonacoEditor(QWebEngineView):
    engine_name = "Monaco"
    ready = Signal()
    cursor_changed = Signal(int, int)
    dirty_changed = Signal(str, bool)
    lsp_request = Signal(int, str, str, str)     # request id, doc id, LSP method, params JSON
    doc_changed = Signal(str, str)               # doc id, full text (only for docs with a language server)
    open_location = Signal(str, int, int)
    breakpoints_changed = Signal(str, list)      # doc id, line numbers
    ai_complete_request = Signal(int, str, str, str)   # request id, doc id, text before cursor, text after
    ai_cancel_request = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ready = False
        self._queue: list[str] = []
        self._pending_gets: list[tuple[str, object]] = []

        self.setPage(_Page(self))
        self.page().setBackgroundColor(QColor("#1e1e1e"))
        self.setContextMenuPolicy(Qt.NoContextMenu)  # Monaco draws its own menu
        s = self.settings()
        s.setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        s.setAttribute(QWebEngineSettings.JavascriptCanAccessClipboard, True)
        s.setAttribute(QWebEngineSettings.JavascriptCanPaste, True)

        self.bridge = _Bridge(self)
        self.bridge.ready.connect(self._on_ready)
        self.bridge.cursor.connect(self.cursor_changed)
        self.bridge.dirty.connect(self.dirty_changed)
        self.bridge.lsp_request.connect(self.lsp_request)
        self.bridge.doc_changed.connect(self.doc_changed)
        self.bridge.breakpoints.connect(self.breakpoints_changed)
        self.bridge.ai_complete.connect(self.ai_complete_request)
        self.bridge.ai_cancel.connect(self.ai_cancel_request)
        self.channel = QWebChannel(self.page())
        self.channel.registerObject("bridge", self.bridge)
        self.page().setWebChannel(self.channel)
        self.load(QUrl.fromLocalFile(str(WEB_DIR / "editor.html")))

    # ---- plumbing -------------------------------------------------------
    @property
    def is_ready(self) -> bool:
        return self._ready

    def _on_ready(self):
        self._ready = True
        for code in self._queue:
            self.page().runJavaScript(code)
        self._queue.clear()
        for doc_id, callback in self._pending_gets:
            self.get_value(doc_id, callback)
        self._pending_gets.clear()
        self.ready.emit()

    def _js(self, code: str):
        if self._ready:
            self.page().runJavaScript(code)
        else:
            self._queue.append(code)

    def _call(self, fn: str, *args):
        self._js(f"pycode.{fn}({', '.join(json.dumps(a) for a in args)});")

    # ---- editor API (same as PlainEditor) -------------------------------
    def open_document(self, doc_id: str, text: str, language: str):
        self._call("open", doc_id, text, language)

    def show_document(self, doc_id: str):
        self._call("show", doc_id)

    def close_document(self, doc_id: str):
        self._call("close", doc_id)

    # ---- AI (Phase 10) ----
    def set_ai_completion(self, enabled: bool, delay_ms: int = 400):
        self._call("setAi", bool(enabled), int(delay_ms))

    def ai_reply(self, req_id: int, text: str):
        self._call("aiReply", req_id, text)

    def get_selection(self, callback):
        """callback(dict | None): {"id", "text", "startLine", "endLine", "line"}"""
        if not self._ready:
            callback(None)
            return
        self.page().runJavaScript("pycode.selectionInfo()", 0, callback)

    def insert_text(self, text: str):
        self._call("insertText", text)

    def get_value(self, doc_id: str, callback):
        """callback(text) — text is None if the document is unknown."""
        if not self._ready:
            self._pending_gets.append((doc_id, callback))
            return
        self.page().runJavaScript(f"pycode.getValue({json.dumps(doc_id)})", 0, callback)

    def set_value(self, doc_id: str, text: str):
        """Replace a document's text (e.g. after git changed the file) and mark it saved."""
        self._call("setValue", doc_id, text)

    def replace_all(self, doc_id: str, text: str):
        """Replace the whole text as an edit (undoable, marks the document unsaved)."""
        self._call("replaceAll", doc_id, text)

    def mark_saved(self, doc_id: str):
        self._call("markSaved", doc_id)

    def set_language(self, doc_id: str, language: str):
        self._call("setLanguage", doc_id, language)

    def set_theme(self, resolved: str, custom_name: str = "", custom_monaco: dict | None = None):
        """resolved = 'light'/'dark'. custom_* = a theme extension's Monaco theme."""
        if custom_name and custom_monaco:
            data = {"base": "vs-dark" if resolved == "dark" else "vs", "inherit": True,
                    "rules": [], "colors": {}, **custom_monaco}
            background = data["colors"].get("editor.background") or ("#000000" if data["base"] == "hc-black"
                                                                      else "#1e1e1e" if resolved == "dark" else "#ffffff")
            self.page().setBackgroundColor(QColor(background))
            self._call("defineTheme", custom_name, data)
            self._call("setTheme", custom_name, background)
            return
        background = "#1e1e1e" if resolved == "dark" else "#ffffff"
        self.page().setBackgroundColor(QColor(background))
        self._call("setTheme", "vs-dark" if resolved == "dark" else "vs", background)

    def set_options(self, options: dict):
        self._call("setOptions", options)

    def run_action(self, name: str):
        self.setFocus()
        web_actions = {
            "cut": QWebEnginePage.WebAction.Cut,
            "copy": QWebEnginePage.WebAction.Copy,
            "paste": QWebEnginePage.WebAction.Paste,
        }
        if name in web_actions:
            self.page().triggerAction(web_actions[name])
        else:
            self._call("action", name)

    def reveal(self, doc_id: str, line: int, col: int = 1):
        self.setFocus()
        self._call("reveal", doc_id, line, col)

    def set_markers(self, doc_id: str, markers: list[dict], owner: str = "pycode-build"):
        self._call("setMarkers", doc_id, markers, owner)

    # ---- language servers -------------------------------------------------
    def track_changes(self, doc_id: str, on: bool):
        self._call("trackChanges", doc_id, on)

    def enable_lsp(self, language: str, completion_triggers, signature_triggers, features: dict):
        self._call("enableLsp", language, list(completion_triggers), list(signature_triggers), features)

    def lsp_reply(self, req_id: int, result):
        self._call("lspReply", req_id, result)

    def apply_edits(self, doc_id: str, edits: list):
        self._call("applyEdits", doc_id, edits)

    # ---- debugging --------------------------------------------------------
    def toggle_breakpoint(self):
        self._call("toggleBreakpoint")

    def set_breakpoints(self, doc_id: str, lines: list[int]):
        self._call("setBreakpoints", doc_id, lines)

    def show_exec_line(self, doc_id: str, line: int):
        self._call("showExecLine", doc_id, line)

    def clear_exec_line(self):
        self._call("clearExecLine")

    def focus_editor(self):
        self.setFocus()
        self._call("focus")
