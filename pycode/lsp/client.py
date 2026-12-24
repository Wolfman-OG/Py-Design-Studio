"""One running language server (LSP over stdio)."""
import os
from pathlib import Path
from urllib.parse import unquote, urlparse

from PySide6.QtCore import QObject, Signal

from pycode.lsp.framing import FramedProcess

LSP_LANGUAGE_IDS = {"python": "python", "c": "c", "cpp": "cpp", "csharp": "csharp", "java": "java",
                    "php": "php", "go": "go", "rust": "rust", "nasm": "asm", "cobol": "cobol"}


def path_to_uri(path: str) -> str:
    return Path(os.path.abspath(path)).as_uri()


def uri_to_path(uri: str) -> str:
    parsed = urlparse(uri)
    path = unquote(parsed.path)
    if os.name == "nt" and path.startswith("/") and len(path) > 2 and path[2] == ":":
        path = path[1:]
    return os.path.normpath(path)


class LanguageServer(QObject):
    ready = Signal()
    diagnostics = Signal(str, list)        # path, diagnostics
    log = Signal(str)
    stopped = Signal()

    def __init__(self, name: str, argv: list[str], root: str, extra_paths=None, parent=None):
        super().__init__(parent)
        self.name = name
        self.argv = argv
        self.root = root
        self.extra_paths = extra_paths or []
        self.proc = FramedProcess(self)
        self.proc.message.connect(self._on_message)
        self.proc.stderr.connect(lambda t: None)       # servers are chatty on stderr; ignore
        self.proc.exited.connect(self._on_exit)
        self.capabilities: dict = {}
        self.is_ready = False
        self._next_id = 0
        self._pending: dict[int, object] = {}
        self._queue: list[dict] = []                  # messages waiting for initialize to finish
        self.versions: dict[str, int] = {}            # uri -> version

    # ---- lifecycle --------------------------------------------------------------
    def start(self) -> bool:
        if not self.proc.start(self.argv, self.root, self.extra_paths):
            self.log.emit(f"Couldn't start the {self.name} language server ({self.argv[0]}).")
            return False
        params = {
            "processId": os.getpid(),
            "clientInfo": {"name": "Py Design Studio"},
            "rootUri": path_to_uri(self.root),
            "workspaceFolders": [{"uri": path_to_uri(self.root), "name": os.path.basename(self.root) or self.root}],
            "capabilities": {
                "textDocument": {
                    "synchronization": {"didSave": True, "dynamicRegistration": False},
                    "completion": {"completionItem": {"snippetSupport": True, "documentationFormat": ["markdown", "plaintext"],
                                                      "labelDetailsSupport": True}, "contextSupport": True},
                    "hover": {"contentFormat": ["markdown", "plaintext"]},
                    "signatureHelp": {"signatureInformation": {"documentationFormat": ["markdown", "plaintext"],
                                                               "parameterInformation": {"labelOffsetSupport": True}}},
                    "definition": {"linkSupport": False},
                    "references": {},
                    "rename": {"prepareSupport": False},
                    "formatting": {},
                    "publishDiagnostics": {"relatedInformation": False},
                },
                "workspace": {"workspaceFolders": True, "configuration": True, "applyEdit": False},
                "window": {"workDoneProgress": False},
            },
            "initializationOptions": {},
        }
        self.request("initialize", params, self._initialized, force=True)
        return True

    def _initialized(self, result, error):
        if error:
            self.log.emit(f"{self.name} language server failed to start: {error}")
            return
        self.capabilities = (result or {}).get("capabilities", {})
        self.notify("initialized", {}, force=True)
        self.is_ready = True
        for msg in self._queue:
            self.proc.send(msg)
        self._queue.clear()
        self.log.emit(f"{self.name} language server ready")
        self.ready.emit()

    def stop(self):
        if self.proc.running:
            self.request("shutdown", None, lambda *_: (self.notify("exit", None), self.proc.stop()), force=True)

    def _on_exit(self, code):
        self.is_ready = False
        for cb in self._pending.values():
            cb(None, "the language server stopped")
        self._pending.clear()
        self.stopped.emit()

    # ---- JSON-RPC ------------------------------------------------------------------
    def _send(self, msg: dict, force: bool):
        if self.is_ready or force:
            self.proc.send(msg)
        else:
            self._queue.append(msg)

    def request(self, method: str, params, callback, force: bool = False):
        self._next_id += 1
        self._pending[self._next_id] = callback
        self._send({"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params}, force)
        return self._next_id

    def notify(self, method: str, params, force: bool = False):
        self._send({"jsonrpc": "2.0", "method": method, "params": params}, force)

    def _on_message(self, msg: dict):
        if "id" in msg and ("result" in msg or "error" in msg) and "method" not in msg:
            cb = self._pending.pop(msg["id"], None)
            if cb:
                err = msg.get("error")
                cb(msg.get("result"), (err or {}).get("message") if err else "")
            return
        method = msg.get("method", "")
        if "id" in msg:              # a request from the server: answer the common ones
            result = None
            if method == "workspace/configuration":
                result = [None for _ in (msg.get("params") or {}).get("items", [])]
            elif method == "workspace/workspaceFolders":
                result = [{"uri": path_to_uri(self.root), "name": os.path.basename(self.root)}]
            self.proc.send({"jsonrpc": "2.0", "id": msg["id"], "result": result})
            return
        if method == "textDocument/publishDiagnostics":
            params = msg.get("params") or {}
            self.diagnostics.emit(uri_to_path(params.get("uri", "")), params.get("diagnostics", []))
        elif method == "window/showMessage":
            text = (msg.get("params") or {}).get("message", "")
            if (msg.get("params") or {}).get("type", 4) <= 2:
                self.log.emit(f"{self.name}: {text}")

    # ---- documents ------------------------------------------------------------------
    def open_document(self, path: str, language: str, text: str):
        uri = path_to_uri(path)
        self.versions[uri] = 1
        self.notify("textDocument/didOpen", {"textDocument": {"uri": uri, "languageId": LSP_LANGUAGE_IDS.get(language, language),
                                                              "version": 1, "text": text}})

    def change_document(self, path: str, text: str):
        uri = path_to_uri(path)
        if uri not in self.versions:
            return
        self.versions[uri] += 1
        self.notify("textDocument/didChange", {"textDocument": {"uri": uri, "version": self.versions[uri]},
                                                "contentChanges": [{"text": text}]})

    def save_document(self, path: str):
        uri = path_to_uri(path)
        if uri in self.versions:
            self.notify("textDocument/didSave", {"textDocument": {"uri": uri}})

    def close_document(self, path: str):
        uri = path_to_uri(path)
        if self.versions.pop(uri, None) is not None:
            self.notify("textDocument/didClose", {"textDocument": {"uri": uri}})

    def has_document(self, path: str) -> bool:
        return path_to_uri(path) in self.versions

    def trigger_characters(self) -> tuple[list[str], list[str]]:
        comp = (self.capabilities.get("completionProvider") or {}).get("triggerCharacters") or []
        sig = (self.capabilities.get("signatureHelpProvider") or {}).get("triggerCharacters") or []
        return comp, sig
