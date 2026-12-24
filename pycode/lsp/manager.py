"""Starts the right language server for each open file and connects it to the editor.

Servers come from installed extensions whose manifest has a "provides": {"lsp": …}
section. One server runs per language and project folder.
"""
import json
import os

from PySide6.QtCore import QObject

from pycode.lsp.client import LanguageServer, path_to_uri, uri_to_path

SEVERITY = {1: "error", 2: "warning", 3: "info", 4: "info"}


class LspManager(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self.servers: dict[tuple[str, str], LanguageServer] = {}     # (server name, root) -> server
        self.doc_server: dict[str, LanguageServer] = {}             # doc id -> server
        self.enabled_languages: set[str] = set()                    # Monaco languages with providers
        self.diag: dict[str, list] = {}                             # path -> last diagnostics
        engine = window.editor.engine
        if hasattr(engine, "lsp_request"):
            engine.lsp_request.connect(self._on_request)
            engine.doc_changed.connect(self._on_doc_changed)
            engine.open_location.connect(window.editor.goto)
        window.editor.document_opened.connect(self.attach)
        window.editor.file_saved.connect(self._on_saved)
        window.manager.changed.connect(self.attach_all)

    # ---- attaching documents --------------------------------------------------------
    def _root_for(self, path: str) -> str:
        folder = self.w.folder
        if folder and os.path.abspath(path).startswith(os.path.abspath(folder) + os.sep):
            return folder
        return os.path.dirname(path)

    def attach_all(self):
        for doc in list(self.w.editor.docs.values()):
            if doc.id not in self.doc_server:
                self.attach(doc)

    def attach(self, doc):
        engine = self.w.editor.engine
        if not doc.path or not hasattr(engine, "lsp_request"):
            return
        config = self.w.manager.lsp_for(doc.language)
        if not config:
            return
        name, argv = config
        root = self._root_for(doc.path)
        if any("{data}" in a for a in argv):          # per-project cache folder (Java's server needs one)
            import hashlib
            data = os.path.join(self.w.manager.tools_dir, "lsp-data", hashlib.sha1(root.encode()).hexdigest()[:12])
            os.makedirs(data, exist_ok=True)
            argv = [a.replace("{data}", data) for a in argv]
        key = (name, root)
        server = self.servers.get(key)
        if server is None or not server.proc.running:
            server = LanguageServer(name, argv, root, self.w.manager.extra_paths(), self)
            server.log.connect(self.w.output.log)
            server.diagnostics.connect(self._on_diagnostics)
            server.stopped.connect(lambda k=key: self._server_stopped(k))
            if not server.start():
                return
            self.servers[key] = server
            server.ready.connect(lambda s=server, lang=doc.language: self._enable_language(lang, s))
        elif server.is_ready:
            self._enable_language(doc.language, server)
        self.doc_server[doc.id] = server

        def got_text(text):
            if text is not None and not server.has_document(doc.path):
                server.open_document(doc.path, doc.language, text)
                engine.track_changes(doc.id, True)
        engine.get_value(doc.id, got_text)

    def _enable_language(self, language: str, server: LanguageServer):
        if language in self.enabled_languages:
            return
        self.enabled_languages.add(language)
        comp, sig = server.trigger_characters()
        caps = server.capabilities
        features = {"completion": bool(caps.get("completionProvider")), "hover": bool(caps.get("hoverProvider")),
                    "signature": bool(caps.get("signatureHelpProvider")), "definition": bool(caps.get("definitionProvider")),
                    "references": bool(caps.get("referencesProvider")), "rename": bool(caps.get("renameProvider")),
                    "format": bool(caps.get("documentFormattingProvider"))}
        self.w.editor.engine.enable_lsp(language, comp, sig, features)
        self.w.output.log(f"Smart features on for {language}: " + ", ".join(k for k, v in features.items() if v))

    def _server_stopped(self, key):
        server = self.servers.pop(key, None)
        for doc_id, s in list(self.doc_server.items()):
            if s is server:
                self.doc_server.pop(doc_id, None)

    def detach(self, doc):
        server = self.doc_server.pop(doc.id, None)
        if server and doc.path:
            server.close_document(doc.path)

    def shutdown(self):
        for server in list(self.servers.values()):
            server.stop()
        self.servers.clear()

    # ---- editor events --------------------------------------------------------------------
    def _on_doc_changed(self, doc_id: str, text: str):
        server = self.doc_server.get(doc_id)
        doc = self.w.editor.docs.get(doc_id)
        if server and doc and doc.path:
            server.change_document(doc.path, text)

    def _on_saved(self, path: str):
        for doc_id, server in self.doc_server.items():
            doc = self.w.editor.docs.get(doc_id)
            if doc and doc.path == path:
                server.save_document(path)

    def _on_diagnostics(self, path: str, diagnostics: list):
        self.diag[path] = diagnostics
        doc = self.w.editor.find_by_path(path)
        if not doc:
            return
        markers = []
        for d in diagnostics:
            r = d.get("range", {})
            s, e = r.get("start", {}), r.get("end", {})
            markers.append({"line": s.get("line", 0) + 1, "col": s.get("character", 0) + 1,
                            "endLine": e.get("line", 0) + 1, "endCol": e.get("character", 0) + 1,
                            "severity": SEVERITY.get(d.get("severity", 1), "info"), "message": d.get("message", ""),
                            "source": d.get("source", "")})
        self.w.editor.engine.set_markers(doc.id, markers, "lsp")

    # ---- requests from the editor --------------------------------------------------------------
    def _on_request(self, req_id: int, doc_id: str, method: str, params_json: str):
        engine = self.w.editor.engine
        server = self.doc_server.get(doc_id)
        doc = self.w.editor.docs.get(doc_id)
        if not server or not doc or not doc.path:
            engine.lsp_reply(req_id, None)
            return
        params = json.loads(params_json or "{}")
        params["textDocument"] = {"uri": path_to_uri(doc.path)}

        if method == "textDocument/definition":
            def done(result, error):
                locations = result if isinstance(result, list) else ([result] if result else [])
                if locations:
                    loc = locations[0]
                    uri = loc.get("uri") or loc.get("targetUri")
                    rng = loc.get("range") or loc.get("targetSelectionRange") or {}
                    start = rng.get("start", {})
                    target = uri_to_path(uri)
                    if os.path.normcase(target) == os.path.normcase(os.path.abspath(doc.path)):
                        engine.lsp_reply(req_id, {"range": rng})       # same file: Monaco jumps itself
                        return
                    self.w.editor.goto(target, start.get("line", 0) + 1, start.get("character", 0) + 1)
                else:
                    self.w.statusBar().showMessage("No definition found.", 3000)
                engine.lsp_reply(req_id, None)
            server.request(method, params, done)
        elif method == "textDocument/references":
            params["context"] = {"includeDeclaration": True}

            def done(result, error):
                self._show_references(result or [], params)
                engine.lsp_reply(req_id, [l for l in (result or []) if l.get("uri") == path_to_uri(doc.path)])
            server.request(method, params, done)
        elif method == "textDocument/rename":
            def done(result, error):
                if error:
                    self.w.statusBar().showMessage(f"Rename failed: {error}", 5000)
                count = self._apply_workspace_edit(result or {})
                if count:
                    self.w.statusBar().showMessage(f"Renamed in {count} file{'s' if count != 1 else ''}.", 5000)
                engine.lsp_reply(req_id, None)
            server.request(method, params, done)
        else:
            server.request(method, params, lambda result, error: engine.lsp_reply(req_id, result))

    def _show_references(self, locations: list, params: dict):
        if not locations:
            self.w.statusBar().showMessage("No references found.", 3000)
            return
        self.w.output.header(f"References ({len(locations)}) — click a line to go there")
        for loc in locations:
            path = uri_to_path(loc.get("uri", ""))
            start = loc.get("range", {}).get("start", {})
            line, col = start.get("line", 0) + 1, start.get("character", 0) + 1
            text = ""
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    text = fh.read().splitlines()[line - 1].strip()
            except (OSError, IndexError):
                pass
            shown = os.path.relpath(path, self.w.folder) if self.w.folder and path.startswith(self.w.folder) else path
            self.w.output.build_line(f"  {shown}:{line}:{col}   {text}", (path, line, col))
        self.w.show_panel_tab("output")

    def _apply_workspace_edit(self, edit: dict) -> int:
        """Apply a rename across files: open files are edited in the editor, closed files on disk."""
        changes = dict(edit.get("changes") or {})
        for dc in edit.get("documentChanges") or []:
            if "textDocument" in dc:
                changes.setdefault(dc["textDocument"]["uri"], []).extend(dc.get("edits", []))
        for uri, edits in changes.items():
            path = uri_to_path(uri)
            doc = self.w.editor.find_by_path(path)
            if doc:
                self.w.editor.engine.apply_edits(doc.id, edits)
            else:
                try:
                    with open(path, encoding="utf-8") as fh:
                        lines = fh.read().split("\n")
                except OSError:
                    continue
                for e in sorted(edits, key=lambda e: (e["range"]["start"]["line"], e["range"]["start"]["character"]), reverse=True):
                    s, en = e["range"]["start"], e["range"]["end"]
                    before = lines[s["line"]][:s["character"]]
                    after = lines[en["line"]][en["character"]:]
                    lines[s["line"]:en["line"] + 1] = (before + e["newText"] + after).split("\n")
                with open(path, "w", encoding="utf-8", newline="") as fh:
                    fh.write("\n".join(lines))
        return len(changes)
