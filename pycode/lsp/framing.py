"""A child process that speaks JSON messages framed with Content-Length headers over
stdin/stdout. Both the Language Server Protocol (LSP) and the Debug Adapter Protocol
(DAP) use this framing."""
import json
import os

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal


class FramedProcess(QObject):
    message = Signal(dict)
    stderr = Signal(str)
    exited = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.proc: QProcess | None = None
        self._buffer = b""

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.state() != QProcess.NotRunning

    def start(self, argv: list[str], cwd: str, extra_paths: list[str] | None = None, env: dict | None = None) -> bool:
        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(cwd if cwd and os.path.isdir(cwd) else os.path.expanduser("~"))
        environment = QProcessEnvironment.systemEnvironment()
        home_bins = [os.path.expanduser(p) for p in ("~/.local/bin", "~/.dotnet/tools", "~/go/bin", "~/.cargo/bin")]
        environment.insert("PATH", os.pathsep.join((extra_paths or []) + [environment.value("PATH")]
                                                   + [p for p in home_bins if os.path.isdir(p)]))
        for key, value in (env or {}).items():
            environment.insert(key, value)
        self.proc.setProcessEnvironment(environment)
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.readyReadStandardError.connect(
            lambda: self.stderr.emit(bytes(self.proc.readAllStandardError()).decode(errors="replace")))
        self.proc.finished.connect(self._finished)
        self.proc.start(argv[0], argv[1:])
        return self.proc.waitForStarted(5000)

    def _finished(self, code, _status):
        try:
            self.exited.emit(code)
        except RuntimeError:          # the owner was already deleted (app shutting down)
            pass

    def send(self, payload: dict):
        if not self.running:
            return
        body = json.dumps(payload).encode("utf-8")
        self.proc.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)

    def _read(self):
        self._buffer += bytes(self.proc.readAllStandardOutput())
        while True:
            header_end = self._buffer.find(b"\r\n\r\n")
            if header_end < 0:
                return
            length = None
            for line in self._buffer[:header_end].split(b"\r\n"):
                name, _, value = line.partition(b":")
                if name.strip().lower() == b"content-length":
                    length = int(value.strip())
            if length is None:                  # junk before a header: drop it
                self._buffer = self._buffer[header_end + 4:]
                continue
            start = header_end + 4
            if len(self._buffer) < start + length:
                return
            body = self._buffer[start:start + length]
            self._buffer = self._buffer[start + length:]
            try:
                self.message.emit(json.loads(body.decode("utf-8")))
            except ValueError:
                continue

    def stop(self):
        if self.proc and self.proc.state() != QProcess.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(2000)
