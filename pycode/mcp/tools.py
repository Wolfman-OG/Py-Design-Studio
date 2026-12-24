"""The tools Py Design Studio offers over MCP. Every tool has a risk category (see approvals.py).

Handlers are called on the GUI thread as handler(args, done); done(text_or_data, is_error=False)
may be called later (builds, runs and debugging are asynchronous).
"""
import difflib
import fnmatch
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QFile, QObject, QProcess, QProcessEnvironment, QTimer

from pycode.build import providers as pv

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "build", "dist", "bin", "obj", "target",
             ".idea", ".vs", ".gradle", ".mypy_cache", ".pytest_cache"}
MAX_READ_BYTES = 2 * 1024 * 1024


class ToolError(Exception):
    pass


@dataclass
class Tool:
    name: str
    title: str
    description: str
    risk: str
    schema: dict
    handler: object = None
    details: object = None          # async approval details: details(args, cb)
    annotations: dict = field(default_factory=dict)


def _schema(props: dict, required: list | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or [], "additionalProperties": False}


S = {"type": "string"}
I = {"type": "integer"}
B = {"type": "boolean"}


def launcher(cli: bool = False) -> list[str]:
    """How to start Py Design Studio itself: the installed app (Phase 11) or a source checkout.
    cli=True: for helper modes that talk over stdin/stdout (on Windows the py-design-studio-cli.exe twin)."""
    if getattr(sys, "frozen", False):
        if cli and sys.platform.startswith("win"):
            twin = os.path.join(os.path.dirname(sys.executable), "py-design-studio-cli.exe")
            if os.path.isfile(twin):
                return [twin]
        return [sys.executable]
    return [sys.executable, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                         "run.py")]


class ToolBox(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self._tools: dict[str, Tool] = {}
        self._define()

    # ---- registry ------------------------------------------------------------------------
    def add(self, name, title, description, risk, props=None, required=None, details=None):
        handler = getattr(self, "t_" + name)
        ann = {"title": title, "readOnlyHint": risk == "read",
               "destructiveHint": risk in ("delete", "command", "publish"),
               "openWorldHint": risk in ("publish", "command")}
        self._tools[name] = Tool(name, title, description, risk, _schema(props or {}, required), handler, details, ann)

    def get(self, name: str) -> Tool | None:
        tool = self._tools.get(name)
        if not tool:
            return None
        raw = tool.handler

        def safe(args, done):
            try:
                raw(args, done)
            except ToolError as exc:
                done(str(exc), True)
        return Tool(tool.name, tool.title, tool.description, tool.risk, tool.schema, safe, tool.details,
                    tool.annotations)

    def definitions(self) -> list[dict]:
        return [{"name": t.name, "title": t.title, "description": t.description, "inputSchema": t.schema,
                 "annotations": t.annotations} for t in self._tools.values()]

    def summarize(self, name: str, args: dict) -> str:
        for key in ("path", "command", "query", "message", "expression", "action", "ids", "systems", "target", "name"):
            if key in args:
                value = args[key]
                return f"{key}: {', '.join(value) if isinstance(value, list) else value}"[:160]
        return ""

    def approval_details(self, name: str, args: dict, callback):
        tool = self._tools[name]
        try:
            if tool.details:
                tool.details(args, callback)
            else:
                callback({"action": tool.title.lower()})
        except ToolError as exc:
            callback({"error": str(exc)})

    def _define(self):
        p_path = {"type": "string", "description": "File path, relative to the project folder"}
        self.add("get_project_info", "Get project info",
                 "The open project: folder, languages, files open in Py Design Studio, Git branch, installed extensions and "
                 "Py Design Studio's settings for AI tools. Call this first.", "read")
        self.add("list_files", "List files",
                 "List files and folders in the project (skips .git, node_modules, build output and similar).",
                 "read", {"path": {**S, "description": "Folder relative to the project (default: the project)"},
                          "recursive": {**B, "description": "Include subfolders (default true)"},
                          "max_entries": {**I, "description": "Default 500"}})
        self.add("read_file", "Read file",
                 "Read a text file. Includes unsaved changes from Py Design Studio's editor. Each returned line starts with its "
                 "line number and a tab, which are not part of the file.", "read",
                 {"path": p_path, "start_line": I, "end_line": I}, ["path"])
        self.add("search_files", "Search in files",
                 "Search the project's text files for a word or regular expression.", "read",
                 {"query": S, "regex": B, "case_sensitive": B,
                  "glob": {**S, "description": "Only files matching this pattern, e.g. *.py"},
                  "max_results": {**I, "description": "Default 100"}}, ["query"])
        self.add("get_problems", "Get problems",
                 "Errors and warnings: from the last build and live from the language servers.", "read",
                 {"path": {**S, "description": "Only this file"}})
        self.add("get_output", "Get output panel", "The last lines of Py Design Studio's Output panel (build logs).", "read",
                 {"lines": {**I, "description": "Default 200"}})
        self.add("get_editor_state", "Get editor state",
                 "Files open in Py Design Studio's editor, which one the user is looking at, and which have unsaved changes.",
                 "read")
        self.add("open_file", "Show file to the user",
                 "Open a file in Py Design Studio's editor (optionally at a line) so the user can see it.", "read",
                 {"path": p_path, "line": I}, ["path"])
        self.add("code_navigation", "Code navigation (language server)",
                 "Ask the language server about a symbol: its definition, all references, or its documentation. "
                 "Lines and columns start at 1.", "read",
                 {"action": {"type": "string", "enum": ["definition", "references", "hover"]},
                  "path": p_path, "line": I, "column": I}, ["action", "path", "line", "column"])
        self.add("git_status", "Git status", "Branch, ahead/behind counts and changed files.", "read")
        self.add("git_diff", "Git diff", "Uncommitted changes as a diff.", "read",
                 {"path": {**S, "description": "Only this file"}, "staged": B})
        self.add("list_extensions", "List extensions",
                 "Py Design Studio extensions: installed ones and what's available (languages, tools, language servers).",
                 "read", {"installed_only": B})
        self.add("debug_state", "Debugger state",
                 "Whether a debug session is running; when paused: call stack, variables and recent output.", "read")
        self.add("cloud_build_status", "Cloud Build status", "Progress of the latest Cloud Build (GitHub Actions).",
                 "read")

        self.add("write_file", "Write file",
                 "Create a file or replace its whole content. Use edit_file to change part of an existing file.",
                 "edit", {"path": p_path, "content": S}, ["path", "content"], details=self.d_write)
        self.add("edit_file", "Edit file",
                 "Replace exact text in a file. old_text must match exactly once (including spaces and indentation) "
                 "unless replace_all is true. Include enough surrounding lines to make it unique.", "edit",
                 {"path": p_path, "old_text": S, "new_text": S, "replace_all": B},
                 ["path", "old_text", "new_text"], details=self.d_edit)
        self.add("create_folder", "Create folder", "Create a folder (and any missing parent folders).", "edit",
                 {"path": p_path}, ["path"], details=lambda a, cb: cb(
                     {"action": "create a folder", "target": self._rel(self.resolve(a["path"], write=True))}))
        self.add("git_commit", "Git commit",
                 "Commit changes. Without paths, all changes are committed.", "edit",
                 {"message": S, "paths": {"type": "array", "items": S}}, ["message"], details=self.d_commit)
        self.add("delete_file", "Delete file", "Move a file or folder to the trash.", "delete",
                 {"path": p_path}, ["path"], details=lambda a, cb: cb(
                     {"action": "move a file to the trash", "target": self._rel(self.resolve(a["path"], must_exist=True,
                                                                                            write=True))}))
        self.add("build", "Build",
                 "Build the project (or the given file's project) like Build → Build, and return the result, "
                 "errors and warnings.", "run", {"path": {**S, "description": "File to build (default: project)"}},
                 details=lambda a, cb: cb({"action": "build the project", "target": self._target_label(a)}))
        self.add("run_program", "Run program",
                 "Build if needed, run the program without the terminal and return its output and exit code. "
                 "Programs are stopped after timeout_seconds.", "run",
                 {"path": {**S, "description": "File to run (default: project)"}, "args": {**S, "description":
                  "Command-line arguments"}, "stdin": {**S, "description": "Text sent to the program's input"},
                  "timeout_seconds": {**I, "description": "Default 30, max 600"}},
                 details=lambda a, cb: cb({"action": "run the program", "target": self._target_label(a) +
                                           (f"\nArguments: {a['args']}" if a.get("args") else "")}))
        self.add("debug_start", "Start debugging",
                 "Set breakpoints and start the debugger. Returns when the program pauses or ends.", "run",
                 {"path": {**S, "description": "File to debug (default: project)"},
                  "breakpoints": {"type": "array", "items": {"type": "object", "properties": {"path": S, "line": I},
                                  "required": ["path", "line"]}}},
                 details=lambda a, cb: cb({"action": "start the debugger", "target": self._target_label(a)}))
        self.add("debug_control", "Debugger control",
                 "Continue, step or stop the paused debug session. Returns the new state.", "run",
                 {"action": {"type": "string", "enum": ["continue", "step_over", "step_into", "step_out", "pause",
                                                        "stop"]}}, ["action"],
                 details=lambda a, cb: cb({"action": f"control the debugger ({a.get('action')})"}))
        self.add("debug_evaluate", "Evaluate expression",
                 "Evaluate an expression in the paused program (it can run code).", "run", {"expression": S},
                 ["expression"], details=lambda a, cb: cb({"action": "evaluate an expression in the debugger",
                                                          "target": a.get("expression", "")}))
        self.add("install_extensions", "Install extensions",
                 "Install Py Design Studio extensions by id (see list_extensions). Dependencies come along.", "run",
                 {"ids": {"type": "array", "items": S}}, ["ids"], details=self.d_install)
        self.add("package", "Package",
                 "Build installers like Build → Package…. target: linux (formats deb, appimage), windows (nsis) "
                 "or macos (dmg, needs a Mac — use cloud_build instead).", "run",
                 {"target": {"type": "string", "enum": ["linux", "windows", "macos"]},
                  "formats": {"type": "array", "items": S}}, ["target", "formats"],
                 details=lambda a, cb: cb({"action": "package the app",
                                           "target": f"{a.get('target')}: {', '.join(a.get('formats', []))}"}))
        self.add("run_command", "Run command",
                 "Run a shell command in the project folder and return its output. Prefer build / run_program.",
                 "command", {"command": S, "cwd": {**S, "description": "Folder relative to the project"},
                             "timeout_seconds": {**I, "description": "Default 60, max 600"}}, ["command"],
                 details=self.d_command)
        self.add("git_push", "Git push", "Push commits to GitHub.", "publish",
                 details=lambda a, cb: cb({"action": "push your commits to GitHub",
                                           "target": self.w.scm.status.remote_url or "(no remote)"}))
        self.add("cloud_build", "Cloud Build",
                 "Push and start a Cloud Build on GitHub Actions for windows, macos and/or linux. "
                 "Follow it with cloud_build_status.", "publish",
                 {"systems": {"type": "array", "items": {"type": "string", "enum": ["windows", "macos", "linux"]}}},
                 ["systems"], details=lambda a, cb: cb({"action": "push and start a Cloud Build on GitHub",
                                                        "target": ", ".join(a.get("systems", []))}))
        self.add("open_project", "Open project", "Open another folder as the project in Py Design Studio.", "access",
                 {"path": {**S, "description": "Absolute folder path"}}, ["path"],
                 details=lambda a, cb: cb({"action": "open another folder in Py Design Studio", "target": a.get("path", ""),
                                           "note": "The AI tool will then be able to read files in that folder."}))
        self.add("create_project", "Create project",
                 "Create a new starter project and open it. language: python, c, cpp, csharp, java, javascript, php, "
                 "assembly or cobol. template: console, gui or web.", "access",
                 {"language": S, "name": S, "location": {**S, "description": "Absolute parent folder"},
                  "template": {**S, "description": "console (default), gui or web"}},
                 ["language", "name", "location"],
                 details=lambda a, cb: cb({"action": f"create a new {a.get('language')} project",
                                           "target": os.path.join(a.get("location", ""), a.get("name", ""))}))

    # ---- helpers -------------------------------------------------------------------------------
    def roots(self) -> list[str]:
        if not self.w.folder:
            raise ToolError("No project folder is open in Py Design Studio. Ask the user to open one (File → Open Folder…), "
                            "or use open_project / create_project.")
        extra = self.w.settings.get("mcp.extra_folders", []) or []
        return [os.path.realpath(r) for r in [self.w.folder, *extra] if r]

    def resolve(self, path: str, must_exist: bool = False, write: bool = False) -> str:
        roots = self.roots()
        path = os.path.expanduser(str(path or "").strip()) or "."
        full = os.path.realpath(path if os.path.isabs(path) else os.path.join(self.w.folder, path))
        if not any(full == r or full.startswith(r + os.sep) for r in roots):
            raise ToolError(f"'{path}' is outside the project folder. AI tools can only use files in "
                            f"{self.w.folder} (more folders can be allowed in Preferences → AI & MCP).")
        if write:
            rel = os.path.relpath(full, next(r for r in roots if full == r or full.startswith(r + os.sep)))
            if ".git" in rel.split(os.sep):
                raise ToolError("Files inside .git can't be changed by AI tools.")
        if must_exist and not os.path.exists(full):
            raise ToolError(f"Not found: {path}")
        return full

    def _rel(self, full: str) -> str:
        try:
            rel = os.path.relpath(full, self.w.folder)
            return full if rel.startswith("..") else rel
        except ValueError:
            return full

    def _target_label(self, args) -> str:
        return self._rel(self.resolve(args["path"])) if args.get("path") else (self.w.folder or "")

    def read_text(self, full: str, callback):
        """Current text of a file: the editor's version when it's open, else the file on disk."""
        doc = self.w.editor.find_by_path(full)
        if doc is not None and doc.dirty:
            self.w.editor.engine.get_value(doc.id, lambda text: callback(text if text is not None else self._disk(full)))
            return
        callback(self._disk(full))

    def _disk(self, full: str) -> str:
        if not os.path.isfile(full):
            raise ToolError(f"Not a file: {self._rel(full)}")
        if os.path.getsize(full) > MAX_READ_BYTES:
            raise ToolError(f"{self._rel(full)} is larger than 2 MB; read part of it with start_line/end_line "
                            "after narrowing it down with search_files.")
        with open(full, "rb") as fh:
            raw = fh.read()
        if b"\0" in raw[:8000]:
            raise ToolError(f"{self._rel(full)} is a binary file.")
        return raw.decode("utf-8-sig", errors="replace")

    def write_text(self, full: str, text: str, done):
        os.makedirs(os.path.dirname(full), exist_ok=True)
        doc = self.w.editor.find_by_path(full)
        if doc is None:
            with open(full, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
            if self.w.settings.get("mcp.show_changes", True):
                self.w.open_path(full)
            done()
            return
        self.w.editor.engine.set_value(doc.id, text)
        QTimer.singleShot(50, lambda: self.w.editor.save(doc, lambda ok: done() if ok else done("save failed")))

    def wait(self, cond, then, timeout_ms: int):
        start = time.monotonic()

        def tick():
            if cond() or (time.monotonic() - start) * 1000 > timeout_ms:
                then()
            else:
                QTimer.singleShot(100, tick)
        tick()

    def process(self, argv: list[str], cwd: str, done, stdin: str = "", timeout_s: int = 60, env: dict | None = None,
                echo: str = ""):
        """Run a program, capture output, stop it after timeout_s. done(code, output, timed_out)."""
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        proc.setWorkingDirectory(cwd)
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("PATH", os.pathsep.join(self.w.manager.extra_paths() + [environment.value("PATH")]))
        for k, v in (env or {}).items():
            environment.insert(k, str(v))
        proc.setProcessEnvironment(environment)
        chunks: list[str] = []
        state = {"timed_out": False, "finished": False}
        if echo:
            self.w.output.header(echo)

        def read():
            text = bytes(proc.readAllStandardOutput()).decode(errors="replace")
            chunks.append(text)
            if echo:
                for line in text.splitlines():
                    self.w.output.log(line)

        def finished(code, _status):
            if state["finished"]:
                return
            state["finished"] = True
            read()
            done(code, "".join(chunks), state["timed_out"])
            proc.deleteLater()

        def kill():
            if proc.state() != QProcess.NotRunning:
                state["timed_out"] = True
                proc.kill()

        def failed(error):
            if error == QProcess.FailedToStart and not state["finished"]:
                state["finished"] = True
                done(-1, f"Couldn't start {argv[0]}: {proc.errorString()}", False)
        proc.readyReadStandardOutput.connect(read)
        proc.finished.connect(finished)
        proc.errorOccurred.connect(failed)
        proc.start(argv[0], argv[1:])
        if stdin:
            proc.write(stdin.encode())
        proc.closeWriteChannel()
        QTimer.singleShot(max(1, timeout_s) * 1000, kill)

    def shell(self, command: str) -> list[str]:
        return ["cmd", "/c", command] if pv.IS_WINDOWS else ["/bin/sh", "-c", command]

    def plan_for(self, args) -> "pv.Plan":
        file = self.resolve(args["path"], must_exist=True) if args.get("path") else None
        if not file:
            doc = self.w.editor.current_doc()
            file = doc.path if doc and doc.path and doc.path.startswith(self.w.folder or "\0") else None
        try:
            plan = pv.make_plan(self.w.folder, file, self.w.manager.extra_paths())
        except (pv.NotSupportedYet, pv.NothingToRun) as exc:
            raise ToolError(str(exc))
        missing = [n for n in plan.needs if not (os.path.isfile(n) or pv.which(n, self.w.manager.extra_paths()))]
        if missing:
            raise ToolError(f"Can't build {plan.language}: {', '.join(missing)} isn't installed. "
                            f"Install the '{plan.ext_id}' extension (install_extensions) or ask the user.")
        return plan

    # ---- read tools -----------------------------------------------------------------------------
    def t_get_project_info(self, args, done):
        w = self.w
        info = {"project_folder": w.folder or None, "app_version": __import__("pycode").__version__, "app": "Py Design Studio",
                "operating_system": {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux"),
                "ai_access": w.settings.get("mcp.access", "ask"),
                "always_allowed_here": (w.settings.get("mcp.always_allowed", {}) or {}).get(w.folder or "", [])}
        if w.folder:
            from pycode.extensions import detect
            try:
                info["extensions_this_project_uses"] = detect.detect_needed(w.folder, w.manager.available())
            except Exception:
                info["extensions_this_project_uses"] = []
            counts: dict[str, int] = {}
            for _, _, files in self._walk(w.folder, 4000):
                for f in files:
                    ext = os.path.splitext(f)[1].lower() or f
                    counts[ext] = counts.get(ext, 0) + 1
            info["file_types"] = dict(sorted(counts.items(), key=lambda kv: -kv[1])[:12])
            st = w.scm.status
            info["git"] = {"is_repo": st.is_repo, "branch": st.branch, "changes": len(st.changes),
                           "remote": st.remote_url} if st.is_repo else {"is_repo": False}
            try:
                plan = pv.make_plan(w.folder, None, w.manager.extra_paths())
                info["build"] = {"language": plan.language, "target": plan.target, "compiled": plan.compiled}
            except Exception as exc:
                info["build"] = {"note": str(exc)}
        info["open_files"] = [self._rel(d.path) for d in w.editor.docs.values() if d.path]
        cur = w.editor.current_doc()
        info["current_file"] = self._rel(cur.path) if cur and cur.path else None
        info["installed_extensions"] = sorted(w.manager.installed_ids())
        done(info)

    def _walk(self, top: str, limit: int):
        count = 0
        for root, dirs, files in os.walk(top):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") or d in (".pycode", ".py-design-studio", ".github"))
            files = sorted(files)
            count += len(files)
            yield root, dirs, files
            if count > limit:
                return

    def t_list_files(self, args, done):
        top = self.resolve(args.get("path") or ".", must_exist=True)
        limit = int(args.get("max_entries") or 500)
        out = []
        if not args.get("recursive", True):
            for name in sorted(os.listdir(top)):
                out.append(name + ("/" if os.path.isdir(os.path.join(top, name)) else ""))
        else:
            for root, dirs, files in self._walk(top, limit * 4):
                rel = os.path.relpath(root, top)
                for d in dirs:
                    out.append(os.path.normpath(os.path.join(rel, d)) + "/")
                for f in files:
                    out.append(os.path.normpath(os.path.join(rel, f)))
                if len(out) >= limit:
                    break
        more = len(out) > limit
        out = sorted(out[:limit])
        done("\n".join(out) + (f"\n… (more than {limit} entries; list a subfolder)" if more else "") or "(empty)")

    def t_read_file(self, args, done):
        full = self.resolve(args["path"], must_exist=True)

        def got(text):
            lines = text.splitlines()
            start = max(1, int(args.get("start_line") or 1))
            end = min(len(lines), int(args.get("end_line") or len(lines)))
            body = "\n".join(f"{n}\t{lines[n - 1]}" for n in range(start, end + 1))
            done(f"{self._rel(full)} (lines {start}-{end} of {len(lines)})\n{body}" if lines else
                 f"{self._rel(full)} is empty.")
        self.read_text(full, got)

    def t_search_files(self, args, done):
        roots = self.roots()
        query = args["query"]
        flags = 0 if args.get("case_sensitive") else re.IGNORECASE
        try:
            pattern = re.compile(query if args.get("regex") else re.escape(query), flags)
        except re.error as exc:
            raise ToolError(f"Bad regular expression: {exc}")
        glob = args.get("glob") or ""
        limit = int(args.get("max_results") or 100)
        hits = []
        for root, _, files in self._walk(roots[0], 20000):
            for f in files:
                if glob and not fnmatch.fnmatch(f, glob):
                    continue
                full = os.path.join(root, f)
                try:
                    if os.path.getsize(full) > MAX_READ_BYTES:
                        continue
                    with open(full, "rb") as fh:
                        raw = fh.read()
                except OSError:
                    continue
                if b"\0" in raw[:4000]:
                    continue
                for n, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
                    if pattern.search(line):
                        hits.append(f"{self._rel(full)}:{n}: {line.strip()[:200]}")
                        if len(hits) >= limit:
                            done("\n".join(hits) + f"\n… (stopped at {limit} results)")
                            return
        done("\n".join(hits) if hits else "No matches.")

    def t_get_problems(self, args, done):
        only = self.resolve(args["path"]) if args.get("path") else None
        items = []
        for p in self.w.problems.problems:
            if only and os.path.normcase(os.path.abspath(p.path)) != os.path.normcase(only):
                continue
            items.append({"source": "build", "file": self._rel(p.path), "line": p.line, "column": p.col,
                          "severity": p.severity, "message": p.message})
        sev = {1: "error", 2: "warning", 3: "info", 4: "hint"}
        for path, diags in getattr(self.w.lsp, "diag", {}).items():
            if only and os.path.normcase(path) != os.path.normcase(only):
                continue
            for d in diags:
                s = d.get("range", {}).get("start", {})
                items.append({"source": d.get("source") or "language server", "file": self._rel(path),
                              "line": s.get("line", 0) + 1, "column": s.get("character", 0) + 1,
                              "severity": sev.get(d.get("severity", 1), "info"), "message": d.get("message", "")})
        done({"count": len(items), "problems": items} if items else
             "No problems reported. (Language servers only check files open in the editor; build to check everything.)")

    def t_get_output(self, args, done):
        lines = self.w.output.toPlainText().splitlines()
        n = int(args.get("lines") or 200)
        done("\n".join(lines[-n:]) or "(the Output panel is empty)")

    def t_get_editor_state(self, args, done):
        cur = self.w.editor.current_doc()
        done({"current_file": self._rel(cur.path) if cur and cur.path else (cur.title if cur else None),
              "open_files": [{"file": self._rel(d.path) if d.path else d.title, "unsaved_changes": d.dirty}
                             for d in self.w.editor.docs.values()]})

    def t_open_file(self, args, done):
        full = self.resolve(args["path"], must_exist=True)
        if args.get("line"):
            self.w.editor.goto(full, int(args["line"]))
        else:
            self.w.open_path(full)
        done(f"Opened {self._rel(full)} in the editor.")

    def t_code_navigation(self, args, done):
        full = self.resolve(args["path"], must_exist=True)
        if not self.w.manager.lsp_for((self.w.editor.find_by_path(full) or self.w.editor.open_file(full)).language):
            raise ToolError("No language server is installed for this file type. Install one with "
                            "install_extensions (see list_extensions, category Tools).")
        doc = self.w.editor.find_by_path(full)
        lsp = self.w.lsp
        method = {"definition": "textDocument/definition", "references": "textDocument/references",
                  "hover": "textDocument/hover"}.get(args["action"])
        if not method:
            raise ToolError("action must be definition, references or hover")
        from pycode.lsp.client import path_to_uri, uri_to_path

        def ready():
            server = lsp.doc_server.get(doc.id)
            return server is not None and server.is_ready and server.has_document(full)

        def go():
            server = lsp.doc_server.get(doc.id)
            if not server:
                done("The language server didn't start in time; try again in a few seconds.", True)
                return
            params = {"textDocument": {"uri": path_to_uri(full)},
                      "position": {"line": int(args["line"]) - 1, "character": int(args["column"]) - 1}}
            if args["action"] == "references":
                params["context"] = {"includeDeclaration": True}

            def answer(result, error):
                if error:
                    done(f"Language server error: {error}", True)
                    return
                if args["action"] == "hover":
                    contents = (result or {}).get("contents") if result else None
                    if isinstance(contents, dict):
                        contents = contents.get("value", "")
                    elif isinstance(contents, list):
                        contents = "\n".join(c if isinstance(c, str) else c.get("value", "") for c in contents)
                    done(contents or "No information.")
                    return
                locs = result if isinstance(result, list) else ([result] if result else [])
                out = []
                for loc in locs:
                    uri = loc.get("uri") or loc.get("targetUri")
                    rng = loc.get("range") or loc.get("targetSelectionRange") or {}
                    s = rng.get("start", {})
                    path = uri_to_path(uri)
                    line_text = ""
                    try:
                        with open(path, encoding="utf-8", errors="replace") as fh:
                            line_text = fh.read().splitlines()[s.get("line", 0)].strip()
                    except (OSError, IndexError):
                        pass
                    out.append(f"{self._rel(path)}:{s.get('line', 0) + 1}:{s.get('character', 0) + 1}: {line_text}")
                done("\n".join(out) if out else "Nothing found.")
            server.request(method, params, answer)
        self.wait(ready, lambda: QTimer.singleShot(300, go), 30000)

    def t_git_status(self, args, done):
        self.roots()
        if not self.w.scm.available:
            raise ToolError("Git isn't installed.")

        def got(code, out, err):
            done(out.strip() if code == 0 else f"Not a Git repository (or git failed): {err.strip()}", code != 0)
        self.w.scm.git.run(["status", "--short", "--branch"], self.w.folder, got)

    def t_git_diff(self, args, done):
        self.roots()
        argv = ["diff"] + (["--staged"] if args.get("staged") else [])
        if args.get("path"):
            argv += ["--", self.resolve(args["path"])]
        self.w.scm.git.run(argv, self.w.folder, lambda code, out, err: done(out or ("No changes." if code == 0 else err),
                                                                             code != 0))

    def t_list_extensions(self, args, done):
        m = self.w.manager
        rows = []
        for ext in m.available():
            installed = m.is_installed(ext["id"])
            if args.get("installed_only") and not installed:
                continue
            rows.append({"id": ext["id"], "name": ext["name"], "category": ext.get("category"),
                         "installed": installed, "description": ext.get("description", "")[:160]})
        done(rows)

    def t_debug_state(self, args, done):
        self.snapshot(done)

    def t_cloud_build_status(self, args, done):
        c = self.w.cloud
        if not c.run:
            done("No Cloud Build has run in this session. Start one with cloud_build.")
            return
        done({"status": c.run.get("status"), "conclusion": c.run.get("conclusion"), "url": c.run.get("html_url"),
              "jobs": [{"name": j.get("name"), "status": j.get("status"), "conclusion": j.get("conclusion")}
                       for j in c.jobs],
              "downloads": os.path.join(self.w.folder or "", "dist", "cloud")})

    # ---- approval details ------------------------------------------------------------------------
    def _diff(self, rel: str, old: str, new: str) -> str:
        diff = "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{rel}", f"b/{rel}", n=3))
        return diff if len(diff) < 60000 else diff[:60000] + "\n… (diff cut)"

    def _dirty_note(self, full: str) -> str:
        doc = self.w.editor.find_by_path(full)
        return "This file has unsaved changes in the editor; they'll be saved too." if doc and doc.dirty else ""

    def d_write(self, args, cb):
        full = self.resolve(args["path"], write=True)
        rel = self._rel(full)
        if os.path.isfile(full):
            self.read_text(full, lambda old: cb({"action": "replace a file", "target": rel,
                                                 "preview": self._diff(rel, old, args["content"]),
                                                 "note": self._dirty_note(full)}))
        else:
            cb({"action": "create a file", "target": rel, "preview": args["content"][:60000]})

    def d_edit(self, args, cb):
        full = self.resolve(args["path"], must_exist=True, write=True)
        rel = self._rel(full)

        def got(old):
            count = old.count(args["old_text"]) if args["old_text"] else 0
            if count == 0:
                cb({"error": f"old_text wasn't found in {rel}. Read the file again (read_file) and copy the text "
                             "exactly, including indentation."})
            elif count > 1 and not args.get("replace_all"):
                cb({"error": f"old_text appears {count} times in {rel}. Add surrounding lines to make it unique, "
                             "or set replace_all."})
            else:
                new = old.replace(args["old_text"], args["new_text"]) if args.get("replace_all") else \
                    old.replace(args["old_text"], args["new_text"], 1)
                cb({"action": "edit a file", "target": rel, "preview": self._diff(rel, old, new),
                    "note": self._dirty_note(full)})
        self.read_text(full, got)

    def d_commit(self, args, cb):
        self.roots()
        argv = ["status", "--short"] + (["--"] + [self.resolve(p) for p in args["paths"]] if args.get("paths") else [])
        self.w.scm.git.run(argv, self.w.folder, lambda code, out, err: cb(
            {"action": "commit changes", "target": f"Message: {args['message']}", "preview": out or "(no changes)"}))

    def d_install(self, args, cb):
        ids = args.get("ids") or []
        unknown = [i for i in ids if not self.w.manager.manifest(i)]
        if unknown:
            cb({"error": f"Unknown extension id(s): {', '.join(unknown)}. See list_extensions."})
            return
        todo, _ = self.w.manager.resolve(ids)
        cb({"action": "install extensions", "target": self.w.manager.names(todo) if todo else "(already installed)",
            "note": "Installing can download software and may ask for your password."})

    def d_command(self, args, cb):
        cwd = self.resolve(args.get("cwd") or ".", must_exist=True)
        cb({"action": "run a shell command", "target": f"in {self._rel(cwd) if cwd != self.w.folder else 'the project folder'}",
            "preview": args["command"], "note": "Only allow commands you understand."})

    # ---- edit / delete tools -------------------------------------------------------------------------
    def t_write_file(self, args, done):
        full = self.resolve(args["path"], write=True)
        existed = os.path.exists(full)
        if os.path.isdir(full):
            raise ToolError(f"{args['path']} is a folder.")
        self.write_text(full, args["content"], lambda err=None: done(
            err or f"{'Replaced' if existed else 'Created'} {self._rel(full)} ({len(args['content'].splitlines())} lines).",
            bool(err)))

    def t_edit_file(self, args, done):
        full = self.resolve(args["path"], must_exist=True, write=True)

        def got(old):
            count = old.count(args["old_text"]) if args["old_text"] else 0
            if count == 0 or (count > 1 and not args.get("replace_all")):
                done(f"old_text matched {count} times in {self._rel(full)}; nothing changed.", True)
                return
            new = old.replace(args["old_text"], args["new_text"], -1 if args.get("replace_all") else 1)
            self.write_text(full, new, lambda err=None: done(
                err or f"Edited {self._rel(full)}: {count if args.get('replace_all') else 1} replacement(s); "
                       f"now {len(new.splitlines())} lines.", bool(err)))
        self.read_text(full, got)

    def t_create_folder(self, args, done):
        full = self.resolve(args["path"], write=True)
        os.makedirs(full, exist_ok=True)
        done(f"Created {self._rel(full)}/")

    def t_delete_file(self, args, done):
        full = self.resolve(args["path"], must_exist=True, write=True)
        if any(full == r for r in self.roots()):
            raise ToolError("The project folder itself can't be deleted.")
        for doc in list(self.w.editor.docs.values()):
            if doc.path and (doc.path == full or doc.path.startswith(full + os.sep)):
                if doc.dirty:
                    raise ToolError(f"{doc.title} has unsaved changes in the editor; ask the user first.")
                self.w.editor.close_document(doc)
        if not QFile.moveToTrash(full):
            raise ToolError(f"Couldn't move {self._rel(full)} to the trash.")
        done(f"Moved {self._rel(full)} to the trash (the user can restore it).")

    def t_git_commit(self, args, done):
        self.roots()
        git, root = self.w.scm.git, self.w.folder

        def identity(code, out, err):
            if "user.name" not in out or "user.email" not in out:
                done("Git doesn't know the user's name and email yet. Ask the user to commit once from the Source "
                     "Control panel (Py Design Studio will ask for them).", True)
                return
            paths = [self.resolve(p) for p in args.get("paths") or []]
            git.run(["add", "--all", "--", *paths] if paths else ["add", "--all"], root, lambda *_: git.run(
                ["commit", "-m", args["message"]], root, committed, log=True))

        def committed(code, out, err):
            self.w.scm.refresh_soon()
            done(out.strip() if code == 0 else f"Commit failed: {(err or out).strip()}", code != 0)
        git.run(["config", "--get-regexp", r"^user\.(name|email)$"], root, identity)

    # ---- run tools ---------------------------------------------------------------------------------
    def t_build(self, args, done):
        plan = self.plan_for(args)
        b = self.w.builder
        if b.building:
            raise ToolError("A build is already running in Py Design Studio.")
        if not plan.build:
            done(f"{plan.language} doesn't need building; use run_program to run it. "
                 "Live errors are in get_problems.")
            return
        start = len(self.w.output.toPlainText())

        def finished(ok, errors, warnings):
            b.finished.disconnect(finished)
            log = self.w.output.toPlainText()[start:]
            probs = [{"file": self._rel(p.path), "line": p.line, "severity": p.severity, "message": p.message}
                     for p in b.problems]
            done({"success": ok, "errors": errors, "warnings": warnings, "problems": probs[:100],
                  "log": "\n".join(log.splitlines()[-80:])}, not ok)

        def go(ok=True):
            b.finished.connect(finished)
            b._then = None
            b._start_build(plan, False)
        self.w.editor.save_all(go)

    def t_run_program(self, args, done):
        plan = self.plan_for(args)
        timeout = min(600, max(1, int(args.get("timeout_seconds") or 30)))
        from pycode.debug.session import load_launch
        launch = load_launch(plan.cwd)

        def run():
            command = plan.run_resolver() if plan.run_resolver else plan.run
            if not command:
                done("The build finished but no program was found to run.", True)
                return
            extra = " ".join(x for x in (launch["args"], args.get("args") or "") if x)
            if extra:
                command += " " + extra
            cwd = plan.cwd
            if launch["cwd"]:
                cwd = launch["cwd"] if os.path.isabs(launch["cwd"]) else os.path.join(plan.cwd, launch["cwd"])

            def finished(code, output, timed_out):
                note = f"\n(stopped after {timeout} s)" if timed_out else ""
                if plan.open_url:
                    note += f"\n(this is a web app served at {plan.open_url})"
                done(f"$ {command}\n{output.rstrip()}\n[exit code {code}]{note}", code not in (0,) and not timed_out)
            self.process(self.shell(command), cwd, finished, args.get("stdin") or "", timeout, launch["env"],
                         echo=f"▶ AI tool ran: {command}")

        def after_save(ok=True):
            if plan.compiled:
                b = self.w.builder
                if b.building:
                    done("A build is already running in Py Design Studio.", True)
                    return

                def built(ok, errors, warnings):
                    b.finished.disconnect(built)
                    if ok:
                        run()
                    else:
                        probs = [f"{self._rel(p.path)}:{p.line}: {p.severity}: {p.message}" for p in b.problems]
                        done("Build failed, so the program wasn't run:\n" + "\n".join(probs[:50]), True)
                b.finished.connect(built)
                b._then = None
                b._start_build(plan, False)
            else:
                run()
        self.w.editor.save_all(after_save)

    def t_run_command(self, args, done):
        cwd = self.resolve(args.get("cwd") or ".", must_exist=True)
        timeout = min(600, max(1, int(args.get("timeout_seconds") or 60)))
        self.process(self.shell(args["command"]), cwd, lambda code, out, timed_out: done(
            f"{out.rstrip()}\n[exit code {code}]" + (f"\n(stopped after {timeout} s)" if timed_out else ""),
            code != 0), timeout_s=timeout, echo=f"▶ AI tool ran: {args['command']}")

    def t_install_extensions(self, args, done):
        m = self.w.manager
        ids = args["ids"]
        queued = m.install(ids)
        if not queued:
            done("Already installed: " + m.names(ids))
            return

        def finished(ok, bad):
            m.queue_finished.disconnect(finished)
            done({"installed": ok, "failed": bad} if bad else f"Installed: {m.names(ok)}", bool(bad))
        m.queue_finished.connect(finished)

    def t_package(self, args, done):
        self.roots()
        fmts = [f.strip().lower() for f in args["formats"] if f.strip()]
        argv = launcher(cli=True) + ["--package-cli", "--project", self.w.folder, "--target", args["target"],
                             "--formats", ",".join(fmts)]
        self.w.editor.save_all(lambda ok=True: self.process(
            argv, self.w.folder, lambda code, out, t: done(out.strip() + ("" if code == 0 else f"\n[exit code {code}]"),
                                                            code != 0),
            timeout_s=1800, echo=f"▶ AI tool: Package for {args['target']} ({', '.join(fmts)})"))

    # ---- debugging -------------------------------------------------------------------------------------
    def snapshot(self, done):
        s = self.w.debug
        console = [l for l in self.w.debug_console.text.toPlainText().splitlines() if l.strip()][-30:]
        if s.state != "stopped":
            done({"state": s.state, "recent_output": console})
            return
        frames = [{"function": f.get("name"), "file": self._rel((f.get("source") or {}).get("path") or "?"),
                   "line": f.get("line")} for f in s.frames[:12]]
        top = next((f for f in s.frames if (f.get("source") or {}).get("path")), s.frames[0] if s.frames else None)
        result = {"state": "paused", "call_stack": frames, "variables": {}, "recent_output": console}
        if not top:
            done(result)
            return

        def got_scopes(ok, body, msg):
            scopes = [sc for sc in body.get("scopes", []) if not sc.get("expensive")
                      and sc.get("name", "").lower() not in ("registers",)][:2]
            if not scopes:
                done(result)
                return
            left = {"n": len(scopes)}
            for sc in scopes:
                def got_vars(ok, b, m, name=sc["name"]):
                    result["variables"][name] = {v["name"]: v.get("value", "") for v in b.get("variables", [])[:60]
                                                 if not v["name"].startswith(("special variables", "function variables"))}
                    left["n"] -= 1
                    if left["n"] == 0:
                        done(result)
                s.request("variables", {"variablesReference": sc["variablesReference"]}, got_vars)
        s.request("scopes", {"frameId": top["id"]}, got_scopes)

    def _wait_debug(self, done, timeout_ms=60000):
        s = self.w.debug
        self.wait(lambda: s.state in ("stopped", "idle"), lambda: QTimer.singleShot(400, lambda: self.snapshot(done)),
                  timeout_ms)

    def t_debug_start(self, args, done):
        from pycode.debug.session import LANG_FOR_PLAN
        s = self.w.debug
        if s.active:
            raise ToolError("A debug session is already running; use debug_control.")
        plan = self.plan_for(args)
        lang = LANG_FOR_PLAN.get(plan.language)
        if not lang:
            raise ToolError(f"Debugging {plan.language} isn't supported yet (Python, C, C++, C#, COBOL, Assembly).")
        if not self.w.manager.debugger_for(lang):
            ext = {"python": "lsp-python", "csharp": "debug-netcoredbg"}.get(lang, "debug-gdb")
            raise ToolError(f"No debugger installed for {plan.language}. Install the '{ext}' extension first.")
        for bp in args.get("breakpoints") or []:
            full = self.resolve(bp["path"], must_exist=True)
            lines = sorted(set(self.w.breakpoints.get(full, []) + [int(bp["line"])]))
            self.w.breakpoints[full] = lines
            doc = self.w.editor.find_by_path(full) or self.w.editor.open_file(full)
            if doc:
                self.w.editor.engine.set_breakpoints(doc.id, lines)
        self.w.debug_panel.refresh_breakpoints(self.w.breakpoints)
        if args.get("path"):
            self.w.open_path(self.resolve(args["path"]))
        s.start()
        self.wait(lambda: s.state != "idle", lambda: self._wait_debug(done) if s.state != "idle" else
                  self.snapshot(done), 120000)

    def t_debug_control(self, args, done):
        s = self.w.debug
        if not s.active:
            raise ToolError("No debug session is running. Start one with debug_start.")
        action = args["action"]
        if action == "stop":
            s.stop()
            self.wait(lambda: s.state == "idle", lambda: self.snapshot(done), 10000)
            return
        if action == "pause":
            s.pause()
        else:
            if s.state != "stopped":
                raise ToolError("The program is running, not paused. Use pause, or debug_state to check.")
            {"continue": s.cont, "step_over": s.step_over, "step_into": s.step_into, "step_out": s.step_out}[action]()
        QTimer.singleShot(200, lambda: self._wait_debug(done, 60000))

    def t_debug_evaluate(self, args, done):
        s = self.w.debug
        if s.state != "stopped":
            raise ToolError("The program must be paused at a breakpoint to evaluate expressions.")
        s.evaluate(args["expression"], lambda value, ok: done(value, not ok))

    # ---- publish / access ------------------------------------------------------------------------------
    def t_git_push(self, args, done):
        self.roots()
        st = self.w.scm.status
        if not st.is_repo or not st.remote_url:
            raise ToolError("This project isn't connected to GitHub. Ask the user to publish it (Git → Publish to "
                            "GitHub…).")
        argv = ["push"] if st.upstream else ["push", "-u", "origin", st.branch or "HEAD"]
        self.w.scm.git.run(argv, self.w.folder, lambda code, out, err: (
            self.w.scm.refresh_soon(), done((err or out).strip() or "Pushed.", code != 0)), log=True)

    def t_cloud_build(self, args, done):
        from pycode.git.gitcli import parse_github
        w = self.w
        self.roots()
        st = w.scm.status
        if not st.is_repo or not parse_github(st.remote_url):
            raise ToolError("Cloud Build needs the project on GitHub. Ask the user to publish it first.")
        if not w.account.signed_in:
            raise ToolError("The user isn't signed in to GitHub in Py Design Studio (Git → Sign in to GitHub…).")
        if w.editor.dirty_docs():
            raise ToolError("There are unsaved files in the editor. Ask the user to save them first.")
        systems = [s for s in args["systems"] if s in ("windows", "macos", "linux")]
        if not systems:
            raise ToolError("Choose at least one of windows, macos, linux.")
        w.cloud.owner, w.cloud.repo = parse_github(st.remote_url)
        w.cloud.start(systems)
        done(f"Cloud Build started for {', '.join(systems)}. It takes about 5–10 minutes; check with "
             "cloud_build_status. Installers download to dist/cloud/.")

    def t_open_project(self, args, done):
        path = os.path.realpath(os.path.expanduser(args["path"]))
        if not os.path.isdir(path):
            raise ToolError(f"Not a folder: {path}")
        self.w.open_folder(path)
        done(f"Opened {path} in Py Design Studio.")

    def t_create_project(self, args, done):
        from pycode import languages
        lang = languages.by_id(args["language"].lower())
        if not lang:
            raise ToolError("Unknown language. Use python, c, cpp, csharp, java, javascript, php, assembly or cobol.")
        location = os.path.realpath(os.path.expanduser(args["location"]))
        if not os.path.isdir(location):
            raise ToolError(f"Not a folder: {location}")
        try:
            folder, main = languages.create_project(lang, args["name"], location, args.get("template") or "console")
        except (OSError, FileExistsError) as exc:
            raise ToolError(str(exc))
        self.w.open_folder(folder)
        if main:
            self.w.open_path(main)
        files = sorted(os.listdir(folder))
        done(f"Created and opened {folder}\nFiles: {', '.join(files)}")


def as_json(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False)
