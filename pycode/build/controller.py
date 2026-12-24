"""Build & Run controller.

Build (Ctrl+Shift+B): runs the build steps here, output in the Output panel with
clickable errors and a Problems list.
Run (F5): builds first for compiled languages, then runs the program in the
terminal so it can take keyboard input.
Stop (Shift+F5): stops a build, or sends Ctrl+C to the running program.
"""
import os
import shutil
import time

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from pycode.build import providers
from pycode.build.problems import ProblemParser


class BuildController(QObject):
    state_changed = Signal(bool, str)      # building?, status text
    finished = Signal(bool, int, int)      # ok, errors, warnings

    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self.proc: QProcess | None = None
        self.plan: providers.Plan | None = None
        self.steps: list[providers.Step] = []
        self.problems = []
        self.parser: ProblemParser | None = None
        self._buffer = ""
        self._then_run = False
        self._started = 0.0

    @property
    def building(self) -> bool:
        return self.proc is not None

    # ---- planning -----------------------------------------------------------
    def _plan(self) -> providers.Plan | None:
        doc = self.w.editor.current_doc()
        file = doc.path if doc and doc.path else None
        if not self.w.folder and not file:
            QMessageBox.information(self.w, "Build & Run", "Open a project folder or a saved file first.")
            return None
        try:
            return providers.make_plan(self.w.folder, file, self.w.manager.extra_paths())
        except providers.NotSupportedYet as exc:
            self.w.output.log(str(exc))
            QMessageBox.information(self.w, "Build & Run", str(exc))
        except providers.NothingToRun as exc:
            QMessageBox.information(self.w, "Build & Run", str(exc))
        return None

    def _tools_ready(self, plan: providers.Plan) -> bool:
        extra = self.w.manager.extra_paths()
        missing = [n for n in plan.needs if not (os.path.isfile(n) or providers.which(n, extra))]
        if not missing:
            return True
        names = ", ".join(missing)
        self.w.output.log(f"Can't {plan.language}: {names} isn't installed.")
        ext = self.w.manager.manifest(plan.ext_id)
        if ext and not self.w.manager.is_installed(plan.ext_id):
            self.w.banner.show_message(
                f"🧩 {plan.language} needs {names}. Install the {ext['name']} extension?",
                [("Install", lambda: self.w.manager.install([plan.ext_id])), ("Not now", lambda: None)])
        else:
            QMessageBox.warning(self.w, "Build & Run",
                                f"{names} wasn't found on this computer.\n\n"
                                f"Open the Extensions panel and click Repair on {ext['name'] if ext else 'the extension'}, "
                                "or install it yourself and restart Py Design Studio.")
        return False

    def _save_then(self, callback):
        docs = [d for d in self.w.editor.dirty_docs() if d.path]

        def step(ok=True):
            if not ok:
                return
            if docs:
                self.w.editor.save(docs.pop(0), step)
            else:
                callback()

        step()

    # ---- public actions -------------------------------------------------------
    def build(self, then_run: bool = False, then=None):
        """then: called after a successful build (used by the debugger)."""
        if self.building:
            self.w.statusBar().showMessage("A build is already running.", 3000)
            return
        plan = self._plan()
        if not plan or not self._tools_ready(plan):
            return
        self._then = then
        self._save_then(lambda: self._start_build(plan, then_run))

    def run(self):
        if self.building:
            return
        plan = self._plan()
        if not plan or not self._tools_ready(plan):
            return
        if plan.compiled:
            self._save_then(lambda: self._start_build(plan, then_run=True))
        else:
            self._save_then(lambda: self._run_in_terminal(plan))

    def stop(self):
        if self.proc:
            self.proc.kill()
            self.w.output.result("■ Build stopped", False)
        else:
            self.w.terminal.send_interrupt()

    def clean(self):
        plan = self._plan()
        if not plan:
            return
        dirs = plan.clean_dirs or ([plan.clean_dir] if plan.clean_dir else [])
        if not dirs:
            QMessageBox.information(self.w, "Clean", f"{plan.language} projects have no build folder to clean.")
            return
        targets = [os.path.join(plan.cwd, d) for d in dirs if os.path.isdir(os.path.join(plan.cwd, d))]
        if not targets:
            self.w.statusBar().showMessage("Already clean.", 3000)
            return
        listing = "\n".join(targets)
        if QMessageBox.question(self.w, "Clean", f"Delete these build folders?\n\n{listing}") == QMessageBox.Yes:
            for target in targets:
                shutil.rmtree(target, ignore_errors=True)
                self.w.output.log(f"Deleted {target}")

    def setup_python_env(self):
        folder = self.w.folder
        if not folder:
            QMessageBox.information(self.w, "Python Environment", "Open a project folder first.")
            return
        base = "python" if providers.IS_WINDOWS else "python3"
        venv_py = providers.venv_python(folder)
        parts = []
        if not venv_py:
            parts.append(f"{providers.quote(base)} -m venv .venv")
            venv_py = os.path.join(".venv", "Scripts", "python.exe") if providers.IS_WINDOWS else os.path.join(".venv", "bin", "python")
        if os.path.isfile(os.path.join(folder, "requirements.txt")):
            parts.append(f"{providers.quote(venv_py)} -m pip install -r requirements.txt")
        if not parts:
            QMessageBox.information(self.w, "Python Environment", "The virtual environment exists and there's no requirements.txt to install.")
            return
        plan = providers.Plan("Python", "python", folder)
        self._terminal(providers.with_cd(plan, " && ".join(parts)))

    def npm_install(self):
        folder = self.w.folder
        if not folder or not os.path.isfile(os.path.join(folder, "package.json")):
            QMessageBox.information(self.w, "Install Dependencies", "Open a folder with a package.json first.")
            return
        plan = providers.Plan("JavaScript", "nodejs", folder)
        self._terminal(providers.with_cd(plan, "npm install"))

    # ---- building -------------------------------------------------------------
    def _start_build(self, plan: providers.Plan, then_run: bool):
        self.plan = plan
        self.steps = list(plan.build)
        self.problems = []
        self.parser = ProblemParser(plan.cwd)
        self._then_run = then_run
        self._started = time.monotonic()
        self.w.show_panel_tab("output")
        target = f" — {plan.target}" if plan.target else ""
        self.w.output.header(f"▶ Build: {plan.language}{target}   ({plan.cwd})")
        self.state_changed.emit(True, f"Building {plan.language}…")
        self._next_step()

    def _next_step(self):
        if not self.steps:
            self._build_done(True)
            return
        step = self.steps.pop(0)
        if step.mkdir:
            os.makedirs(step.mkdir, exist_ok=True)
        if getattr(step, "func", None):                  # a quick built-in step (Phase 12)
            self.w.output.build_line(f"• {step.title}")
            try:
                step.func()
            except Exception as exc:
                for line in str(exc).strip().splitlines() or [f"error: {step.title} failed"]:
                    self._line(line)                     # "file:line: error: …" becomes a clickable Problem
                self._build_done(False)
                return
            QTimer.singleShot(0, self._next_step)
            return
        self.w.output.build_line(f"$ {providers.shell_join(step.argv)}")
        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(step.cwd)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        extra = self.w.manager.extra_paths()
        if extra:
            env.insert("PATH", os.pathsep.join(extra + [env.value("PATH")]))
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONDONTWRITEBYTECODE", "1")
        self.proc.setProcessEnvironment(env)
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.finished.connect(self._step_finished)
        self.proc.errorOccurred.connect(self._error)
        self._buffer = ""
        self.proc.start(step.argv[0], step.argv[1:])

    def _read(self):
        if not self.proc:
            return
        self._buffer += bytes(self.proc.readAllStandardOutput()).decode(errors="replace")
        lines = self._buffer.replace("\r\n", "\n").split("\n")
        self._buffer = lines.pop()
        for line in lines:
            self._line(line)

    def _line(self, line: str):
        loc, problem = self.parser.feed(line)
        if problem:
            key = (problem.path, problem.line, problem.col, problem.message)
            if any((p.path, p.line, p.col, p.message) == key for p in self.problems):
                problem = None          # .NET prints each error twice (once more in the summary)
            else:
                self.problems.append(problem)
        self.w.output.build_line(line, loc, problem.severity if problem else None)

    def _error(self, error):
        if error == QProcess.FailedToStart and self.proc:
            program = self.proc.program()
            self.proc = None
            self.w.output.result(f"✖ Could not start '{program}'.", False)
            self._build_done(False)

    def _step_finished(self, code, status):
        if not self.proc:
            return
        if self._buffer:
            self._line(self._buffer)
            self._buffer = ""
        self.proc = None
        if status != QProcess.NormalExit or code != 0:
            self._build_done(False)
        else:
            self._next_step()

    def _build_done(self, ok: bool):
        self.proc = None
        self.steps = []
        seconds = time.monotonic() - self._started
        errors = sum(1 for p in self.problems if p.severity == "error")
        warnings = sum(1 for p in self.problems if p.severity == "warning")
        if ok and errors:
            ok = False
        counts = f"{errors} error{'s' if errors != 1 else ''}, {warnings} warning{'s' if warnings != 1 else ''}"
        self.w.output.result(f"{'✔ Build succeeded' if ok else '✖ Build failed'} ({counts}) in {seconds:.1f}s", ok)
        self.w.problems.set_problems(self.problems, self.plan.cwd if self.plan else "")
        self.w.apply_problem_markers()
        self.state_changed.emit(False, "")
        self.finished.emit(ok, errors, warnings)
        if not ok and self.problems:
            self.w.show_panel_tab("problems")
        then, self._then = getattr(self, "_then", None), None
        if ok and then:
            then()
        elif ok and self._then_run and self.plan:
            self._run_in_terminal(self.plan)

    # ---- running ----------------------------------------------------------------
    def _run_in_terminal(self, plan: providers.Plan):
        command = plan.run_resolver() if plan.run_resolver else plan.run
        if not command:
            QMessageBox.warning(self.w, "Run", "The build finished but no program was found to run.")
            return
        from pycode.debug.session import load_launch          # Build → Run Configuration…
        launch = load_launch(plan.cwd)
        if launch["args"]:
            command = f"{command} {launch['args']}"
        if launch["env"]:
            if providers.IS_WINDOWS:
                command = " && ".join(f"set {k}={v}" for k, v in launch["env"].items()) + " && " + command
            else:
                command = " ".join(f"{k}={providers.quote(str(v))}" for k, v in launch["env"].items()) + " " + command
        if launch["cwd"]:
            cwd = launch["cwd"] if os.path.isabs(launch["cwd"]) else os.path.join(plan.cwd, launch["cwd"])
            plan = providers.Plan(plan.language, plan.ext_id, cwd, setup_prompt=plan.setup_prompt,
                                  setup_command=plan.setup_command, setup_run=plan.setup_run, open_url=plan.open_url)
        if plan.setup_prompt:
            answer = QMessageBox.question(self.w, "Before running", plan.setup_prompt,
                                          QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.Yes)
            if answer == QMessageBox.Cancel:
                return
            if answer == QMessageBox.Yes:
                command = f"{plan.setup_command} && {plan.setup_run or command}"
        self._terminal(providers.with_cd(plan, command))
        self.w.output.log(f"Running in the terminal: {command}")
        if plan.open_url:
            self.w.output.log(f"Opening {plan.open_url} in your browser (Stop with Shift+F5)")
            QTimer.singleShot(1500, lambda: QDesktopServices.openUrl(QUrl(plan.open_url)))

    def _terminal(self, command: str):
        self.w.show_panel_tab("terminal")
        self.w.terminal.run(command)
        self.w.terminal.focus_terminal()
