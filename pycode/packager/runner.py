"""Runs a list of packaging tasks one after another.

A task is either a program to run (argv) or a small Python function (func) for
file work such as building a .deb folder tree. Output goes to the Output panel.
"""
import os

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from pycode.build.problems import ProblemParser
from pycode.packager.tasks import PackagingError, Task  # noqa: F401  (re-exported)


class TaskRunner(QObject):
    finished = Signal(bool, str)        # ok, message

    def __init__(self, output, extra_paths=None, parent=None):
        super().__init__(parent)
        self.output = output
        self.extra_paths = extra_paths or (lambda: [])
        self.tasks: list[Task] = []
        self.proc: QProcess | None = None
        self._buffer = ""
        self._parser = None
        self._task: Task | None = None

    @property
    def running(self) -> bool:
        return bool(self.proc or self.tasks or self._task)

    def run(self, tasks: list[Task]):
        self.tasks = list(tasks)
        self._next()

    def cancel(self):
        self.tasks = []
        if self.proc:
            self.proc.kill()

    def _next(self):
        if not self.tasks:
            self._task = None
            self.finished.emit(True, "")
            return
        task = self._task = self.tasks.pop(0)
        self.output.build_line(f"• {task.title}", severity="info")
        if task.func:
            try:
                task.func()
            except PackagingError as exc:
                self._stop(str(exc))
                return
            except Exception as exc:          # unexpected: show it rather than crash Py Design Studio
                self._stop(f"{type(exc).__name__}: {exc}")
                return
            self._next()
            return
        self.output.build_line("  $ " + " ".join(a if " " not in a else f'"{a}"' for a in task.argv))
        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(task.cwd)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        extra = self.extra_paths()
        home_bins = [os.path.expanduser(p) for p in ("~/.local/bin", "~/.bun/bin", "~/.dotnet/tools")]
        env.insert("PATH", os.pathsep.join(extra + [env.value("PATH")] + [p for p in home_bins if os.path.isdir(p)]))
        for key, value in task.env.items():
            env.insert(key, value)
        self.proc.setProcessEnvironment(env)
        self._parser = ProblemParser(task.cwd)
        self._buffer = ""
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.finished.connect(self._done)
        self.proc.errorOccurred.connect(self._error)
        self.proc.start(task.argv[0], task.argv[1:])

    def _read(self):
        if not self.proc:
            return
        self._buffer += bytes(self.proc.readAllStandardOutput()).decode(errors="replace")
        lines = self._buffer.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        self._buffer = lines.pop()
        for line in lines:
            loc, problem = self._parser.feed(line)
            self.output.build_line("    " + line, loc, problem.severity if problem else None)

    def _error(self, error):
        if error == QProcess.FailedToStart and self.proc:
            program = self.proc.program()
            self.proc = None
            self._stop(f"Could not start '{program}'. Is it installed?")

    def _done(self, code, status):
        if not self.proc:
            return
        if self._buffer.strip():
            self.output.build_line("    " + self._buffer)
        self.proc = None
        if status != QProcess.NormalExit or code != 0:
            self._stop(f"'{self._task.title}' failed (exit code {code}). See the lines above.")
            return
        self._next()

    def _stop(self, message: str):
        self.tasks = []
        self._task = None
        self.proc = None
        self.finished.emit(False, message)
