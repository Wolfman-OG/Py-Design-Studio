"""A debugging session over the Debug Adapter Protocol (DAP).

  Python                    debugpy          (python -m debugpy.adapter)
  C, C++, COBOL, Assembly   gdb 14+          (gdb -i dap)
  C#                        netcoredbg       (netcoredbg --interpreter=vscode)
"""
import glob
import json
import os
import re
import shlex

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QMessageBox

from pycode.build import providers as pv
from pycode.lsp.framing import FramedProcess
from pycode.packager import projectdir

LANG_FOR_PLAN = {"Python": "python", "C": "c", "C++": "cpp", "C++ (CMake)": "cpp", "COBOL": "cobol",
                 "Assembly": "assembly", "C#": "csharp"}


def load_launch(folder: str) -> dict:
    """Run configuration from the project's .py-design-studio/launch.json (.pycode/ in 1.0.0 projects): {"args": "…", "cwd": "…", "env": {…}}"""
    try:
        with open(projectdir.path(folder, "launch.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        return {"args": data.get("args", ""), "cwd": data.get("cwd", ""), "env": data.get("env") or {}}
    except (OSError, ValueError):
        return {"args": "", "cwd": "", "env": {}}


def save_launch(folder: str, data: dict):
    os.makedirs(projectdir.path(folder), exist_ok=True)
    with open(projectdir.path(folder, "launch.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")


class DebugSession(QObject):
    state_changed = Signal(str)          # idle | starting | running | stopped
    stopped = Signal(list, str)          # stack frames, reason
    output = Signal(str, str)            # category, text
    scopes_ready = Signal(list)          # [(scope name, variables)]
    watch_ready = Signal(list)           # [(expression, value)]

    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self.proc: FramedProcess | None = None
        self.state = "idle"
        self.thread_id = 0
        self.frames: list = []
        self.watches: list[str] = []
        self._seq = 0
        self._pending: dict[int, object] = {}
        self._launch_args: dict = {}
        self._configured = False
        self._kind = ""

    # ---- helpers ---------------------------------------------------------------------
    def _set_state(self, state: str):
        self.state = state
        self.state_changed.emit(state)

    @property
    def active(self) -> bool:
        return self.state != "idle"

    def request(self, command: str, args: dict | None = None, callback=None):
        if not self.proc:
            return
        self._seq += 1
        if callback:
            self._pending[self._seq] = callback
        self.proc.send({"seq": self._seq, "type": "request", "command": command, "arguments": args or {}})

    # ---- starting ----------------------------------------------------------------------
    def start(self):
        if self.active:
            self.cont()
            return
        doc = self.w.editor.current_doc()
        file = doc.path if doc and doc.path else None
        try:
            plan = pv.make_plan(self.w.folder, file, self.w.manager.extra_paths())
        except (pv.NotSupportedYet, pv.NothingToRun) as exc:
            QMessageBox.information(self.w, "Debug", str(exc))
            return
        lang = LANG_FOR_PLAN.get(plan.language)
        if not lang:
            QMessageBox.information(self.w, "Debug", f"Debugging {plan.language} isn't available yet. "
                                    "It's supported for Python, C, C++, C#, COBOL and Assembly.\n\nUse Run (Ctrl+F5) instead.")
            return
        adapter = self.w.manager.debugger_for(lang)
        if not adapter:
            ext = {"python": "lsp-python", "csharp": "debug-netcoredbg"}.get(lang, "debug-gdb")
            m = self.w.manager.manifest(ext)
            self.w.banner.show_message(
                f"🧩  Debugging {plan.language} needs the {m['name'] if m else ext} extension. Install it?",
                [("Install", lambda: self.w.manager.install([ext])), ("Not now", lambda: None)])
            return
        self._kind, argv = adapter
        launch = load_launch(plan.cwd)
        cwd = launch["cwd"] or plan.cwd
        if not os.path.isabs(cwd):
            cwd = os.path.join(plan.cwd, cwd)
        args = shlex.split(launch["args"], posix=not pv.IS_WINDOWS) if launch["args"] else []
        env = {k: str(v) for k, v in (launch.get("env") or {}).items()}
        self.w.save_all_then(lambda: self._after_save(plan, lang, argv, cwd, args, env))

    def _after_save(self, plan, lang, argv, cwd, args, env):
        if plan.compiled:
            self.w.output.log(f"Building {plan.language} with debug information before debugging…")
            self.w.builder.build(then=lambda: self._launch(plan, lang, argv, cwd, args, env))
        else:
            self._launch(plan, lang, argv, cwd, args, env)

    def _program_path(self, plan, lang) -> str | None:
        if lang == "csharp":
            project = os.path.join(plan.cwd, plan.target)
            name = os.path.splitext(os.path.basename(project))[0]
            text = open(project, encoding="utf-8", errors="ignore").read() if os.path.isfile(project) else ""
            m = re.search(r"<AssemblyName>([^<]+)</AssemblyName>", text)
            name = m.group(1) if m else name
            found = glob.glob(os.path.join(os.path.dirname(project), "bin", "Debug", "*", f"{name}.dll"))
            return max(found, key=os.path.getmtime) if found else None
        command = plan.run_resolver() if plan.run_resolver else plan.run
        exe = command.strip().strip("'\"")
        if exe.startswith("./"):
            exe = exe[2:]
        return os.path.join(plan.cwd, exe)

    def _launch(self, plan, lang, argv, cwd, args, env):
        if lang == "python":
            target = os.path.join(plan.cwd, plan.target)
            interp = pv.venv_python(plan.cwd) or pv.which("python3" if not pv.IS_WINDOWS else "python") or "python3"
            self._launch_args = {"name": "Py Design Studio", "type": "python", "request": "launch", "program": target, "cwd": cwd,
                                 "args": args, "env": env, "console": "internalConsole", "justMyCode": True,
                                 "python": [interp], "redirectOutput": True, "showReturnValue": True}
        else:
            program = self._program_path(plan, lang)
            if not program or not os.path.isfile(program):
                QMessageBox.warning(self.w, "Debug", f"The program to debug wasn't found ({program}). Build it first.")
                return
            if self._kind == "netcoredbg":
                self._launch_args = {"name": ".NET", "type": "coreclr", "request": "launch", "program": program,
                                     "cwd": cwd, "args": args, "env": env, "stopAtEntry": False, "console": "internalConsole"}
            else:
                self._launch_args = {"program": program, "cwd": cwd, "args": args, "env": env,
                                     "stopAtBeginningOfMainSubprogram": False}
        self.proc = FramedProcess(self)
        self.proc.message.connect(self._on_message)
        self.proc.stderr.connect(lambda t: self.output.emit("stderr", t))
        self.proc.exited.connect(lambda code: self._ended())
        self._configured = False
        self._pending.clear()
        self.w.show_panel_tab("debug")
        self.w.show_sidebar(3)
        self.output.emit("console", f"▶ Debugging {os.path.basename(self._launch_args['program'])} ({self._kind})\n")
        if not self.proc.start(argv, cwd, self.w.manager.extra_paths()):
            self.output.emit("stderr", f"Couldn't start the debugger: {' '.join(argv)}\n")
            self.proc = None
            return
        self._set_state("starting")
        self.request("initialize", {"clientID": "py-design-studio", "clientName": "Py Design Studio", "adapterID": self._kind or "pycode",
                                    "linesStartAt1": True, "columnsStartAt1": True, "pathFormat": "path",
                                    "supportsVariableType": True, "supportsRunInTerminalRequest": False,
                                    "locale": "en"}, self._initialized)

    def _initialized(self, ok, body, message):
        if not ok:
            self.output.emit("stderr", f"Debugger didn't start: {message}\n")
            self.stop()
            return
        self.request("launch", self._launch_args, self._launched)

    def _launched(self, ok, body, message):
        if not ok:
            self.output.emit("stderr", f"Couldn't launch the program: {message}\n")
            self.stop()
            return
        if self.state == "starting":
            self._set_state("running")

    def _configure(self):
        """Send all breakpoints, then configurationDone (after the adapter's 'initialized' event)."""
        if self._configured:
            return
        self._configured = True
        for path, lines in self.w.breakpoints.items():
            self.send_breakpoints(path, lines)
        self.request("setExceptionBreakpoints", {"filters": []})
        self.request("configurationDone")

    def send_breakpoints(self, path: str, lines: list[int]):
        if self.proc and self._configured:
            self.request("setBreakpoints", {"source": {"path": path, "name": os.path.basename(path)},
                                            "breakpoints": [{"line": n} for n in lines], "lines": lines})

    # ---- messages --------------------------------------------------------------------------
    def _on_message(self, msg: dict):
        kind = msg.get("type")
        if kind == "response":
            cb = self._pending.pop(msg.get("request_seq"), None)
            if cb:
                cb(msg.get("success", False), msg.get("body") or {}, msg.get("message", ""))
            return
        if kind == "request":                  # reverse requests (e.g. runInTerminal) aren't supported
            self.proc.send({"seq": 0, "type": "response", "request_seq": msg.get("seq"), "success": False,
                            "command": msg.get("command"), "message": "not supported"})
            return
        event = msg.get("event")
        body = msg.get("body") or {}
        if event == "initialized":
            self._configure()
        elif event == "stopped":
            self.thread_id = body.get("threadId") or self.thread_id or 1
            self._set_state("stopped")
            reason = body.get("reason", "")
            if reason == "exception":
                self.output.emit("stderr", f"Exception: {body.get('text') or body.get('description', '')}\n")
            self.request("stackTrace", {"threadId": self.thread_id, "startFrame": 0, "levels": 50},
                         lambda ok, b, m, r=reason: self._got_stack(b.get("stackFrames", []), r))
        elif event == "continued":
            self._set_state("running")
            self.w.editor.engine.clear_exec_line()
        elif event == "output":
            category = body.get("category", "console")
            if category != "telemetry":
                self.output.emit(category, body.get("output", ""))
        elif event == "exited":
            self.output.emit("console", f"\n■ Program exited with code {body.get('exitCode', '?')}\n")
        elif event == "terminated":
            self._ended()

    def _got_stack(self, frames: list, reason: str):
        self.frames = frames
        self.stopped.emit(frames, reason)
        top = next((f for f in frames if (f.get("source") or {}).get("path")), None)
        if top:
            self.select_frame(top)
        self.evaluate_watches()

    def select_frame(self, frame: dict):
        path = (frame.get("source") or {}).get("path")
        if path and os.path.isfile(path):
            doc = self.w.editor.goto(path, frame.get("line", 1), frame.get("column", 1) or 1)
            if doc:
                self.w.editor.engine.show_exec_line(doc.id, frame.get("line", 1))
        self._current_frame = frame.get("id")
        self.request("scopes", {"frameId": frame["id"]}, lambda ok, b, m: self._got_scopes(b.get("scopes", [])))

    def _got_scopes(self, scopes: list):
        results = []
        wanted = [s for s in scopes if not s.get("expensive")][:3]
        if not wanted:
            self.scopes_ready.emit([])
            return

        def collect(scope):
            def got(ok, body, message):
                results.append((scope["name"], body.get("variables", [])))
                if len(results) == len(wanted):
                    order = {s["name"]: i for i, s in enumerate(wanted)}
                    self.scopes_ready.emit(sorted(results, key=lambda r: order.get(r[0], 9)))
            self.request("variables", {"variablesReference": scope["variablesReference"]}, got)

        for scope in wanted:
            collect(scope)

    def variables(self, ref: int, callback):
        self.request("variables", {"variablesReference": ref}, lambda ok, b, m: callback(b.get("variables", [])))

    def evaluate(self, expression: str, callback, context: str = "repl"):
        args = {"expression": expression, "context": context}
        if getattr(self, "_current_frame", None) is not None:
            args["frameId"] = self._current_frame
        self.request("evaluate", args, lambda ok, b, m: callback(b.get("result", "") if ok else f"⚠ {m}", ok))

    def evaluate_watches(self):
        if self.state != "stopped" or not self.watches:
            self.watch_ready.emit([(w, "") for w in self.watches])
            return
        results = {}

        def got(expr):
            def done(value, ok):
                results[expr] = value
                if len(results) == len(self.watches):
                    self.watch_ready.emit([(w, results.get(w, "")) for w in self.watches])
            return done

        for expr in self.watches:
            self.evaluate(expr, got(expr), "watch")

    # ---- controls ------------------------------------------------------------------------------
    def _step(self, command: str):
        if self.state == "stopped":
            self.w.editor.engine.clear_exec_line()
            self._set_state("running")
            self.request(command, {"threadId": self.thread_id})

    def cont(self):
        self._step("continue")

    def step_over(self):
        self._step("next")

    def step_into(self):
        self._step("stepIn")

    def step_out(self):
        self._step("stepOut")

    def pause(self):
        if self.state == "running":
            self.request("pause", {"threadId": self.thread_id or 1})

    def stop(self):
        if not self.proc:
            self._ended()
            return
        self.request("disconnect", {"terminateDebuggee": True, "restart": False})
        proc = self.proc
        QTimer.singleShot(1500, lambda: proc.stop())

    def restart(self):
        self.stop()
        QTimer.singleShot(1800, self.start)

    def _ended(self):
        if self.state == "idle":
            return
        self.w.editor.engine.clear_exec_line()
        self.frames = []
        self.stopped.emit([], "")
        self.scopes_ready.emit([])
        self.output.emit("console", "■ Debugging ended\n")
        self._set_state("idle")
        if self.proc:
            proc, self.proc = self.proc, None
            QTimer.singleShot(500, proc.stop)
