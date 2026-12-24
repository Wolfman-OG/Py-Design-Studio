"""Full terminal: xterm.js (the terminal used by VS Code) + a real pseudo-terminal.

Linux / macOS: Python's pty module, so vim, nano, top, colours and Ctrl+C all work.
Windows:       ConPTY through the pywinpty package (installed from requirements.txt).
If either piece is missing, Py Design Studio falls back to the simpler line-based terminal.

Copy: Ctrl+Shift+C   Paste: Ctrl+Shift+V   Stop a program: Ctrl+C
"""
import codecs
import json
import os
import shlex
import signal
import struct
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QSocketNotifier, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

WEB_DIR = Path(__file__).resolve().parent / "terminal_web"
IS_WINDOWS = sys.platform.startswith("win")


# ---------------------------------------------------------------------------
# Pseudo-terminal back ends
# ---------------------------------------------------------------------------
class PosixPty(QObject):
    output = Signal(str)
    exited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fd = -1
        self.proc = None
        self.notifier = None
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")

    def start(self, cwd: str, env: dict, cols: int, rows: int):
        import fcntl
        import pty
        import termios

        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        shell = env.get("SHELL") or "/bin/bash"
        if not os.path.exists(shell):
            shell = "/bin/sh"

        def make_controlling_tty():
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        self.proc = subprocess.Popen([shell], stdin=slave, stdout=slave, stderr=slave, cwd=cwd, env=env,
                                     start_new_session=True, preexec_fn=make_controlling_tty, close_fds=True)
        os.close(slave)
        self.fd = master
        os.set_blocking(master, False)
        self.notifier = QSocketNotifier(master, QSocketNotifier.Read, self)
        self.notifier.activated.connect(self._read)

    def _read(self, *_):
        try:
            data = os.read(self.fd, 65536)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            self.notifier.setEnabled(False)
            self.exited.emit()
            return
        self.output.emit(self.decoder.decode(data))

    def write(self, text: str):
        if self.fd < 0:
            return
        data = text.encode()
        while data:
            try:
                n = os.write(self.fd, data)
                data = data[n:]
            except BlockingIOError:
                QThread.msleep(5)
            except OSError:
                return

    def resize(self, cols: int, rows: int):
        if self.fd >= 0:
            import fcntl
            import termios
            try:
                fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
            except OSError:
                pass

    def interrupt(self):
        self.write("\x03")

    def kill(self):
        if self.notifier:
            self.notifier.setEnabled(False)
        if self.proc and self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGHUP)
                self.proc.wait(timeout=1)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except OSError:
                    pass
        if self.fd >= 0:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = -1


class _WinReader(QThread):
    data = Signal(str)
    done = Signal()

    def __init__(self, proc, parent=None):
        super().__init__(parent)
        self.proc = proc

    def run(self):
        while True:
            try:
                chunk = self.proc.read(4096)
            except EOFError:
                break
            except Exception:  # pywinpty raises various errors when the shell closes
                break
            if chunk:
                self.data.emit(chunk)
        self.done.emit()


class WindowsPty(QObject):
    """ConPTY via pywinpty (not tested in the Linux build environment)."""
    output = Signal(str)
    exited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.proc = None
        self.reader = None

    def start(self, cwd: str, env: dict, cols: int, rows: int):
        from winpty import PtyProcess  # pip install pywinpty
        shell = env.get("COMSPEC", "cmd.exe")
        self.proc = PtyProcess.spawn(shell, cwd=cwd, env=env, dimensions=(rows, cols))
        self.reader = _WinReader(self.proc, self)
        self.reader.data.connect(self.output)
        self.reader.done.connect(self.exited)
        self.reader.start()

    def write(self, text: str):
        if self.proc and self.proc.isalive():
            self.proc.write(text)

    def resize(self, cols: int, rows: int):
        if self.proc and self.proc.isalive():
            try:
                self.proc.setwinsize(rows, cols)
            except Exception:
                pass

    def interrupt(self):
        self.write("\x03")

    def kill(self):
        if self.proc:
            try:
                self.proc.terminate(force=True)
            except Exception:
                pass
        if self.reader:
            self.reader.wait(1000)


def pty_available() -> bool:
    if IS_WINDOWS:
        try:
            import winpty  # noqa: F401
            return True
        except ImportError:
            return False
    try:
        import pty  # noqa: F401
        return True
    except ImportError:
        return False


# ---------------------------------------------------------------------------
# The terminal widget
# ---------------------------------------------------------------------------
class _Bridge(QObject):
    ready_sig = Signal(int, int)
    input_sig = Signal(str)
    resized_sig = Signal(int, int)

    @Slot(int, int)
    def ready(self, cols, rows):
        self.ready_sig.emit(cols, rows)

    @Slot(str)
    def input(self, data):
        self.input_sig.emit(data)

    @Slot(int, int)
    def resized(self, cols, rows):
        self.resized_sig.emit(cols, rows)

    @Slot(str)
    def copy(self, text):
        QGuiApplication.clipboard().setText(text)

    @Slot()
    def paste(self):
        self.input_sig.emit(QGuiApplication.clipboard().text().replace("\r\n", "\r").replace("\n", "\r"))


class XtermTerminal(QWebEngineView):
    """Same public API as the line-based Terminal: run, set_cwd, focus_terminal,
    send_interrupt, clear, restart, shutdown."""
    is_full_terminal = True

    def __init__(self, path_provider=None, parent=None):
        super().__init__(parent)
        self.path_provider = path_provider
        self.cwd = os.path.expanduser("~")
        self.pty = None
        self._ready = False
        self._pending: list[str] = []      # commands to send once the shell is up
        self._out: list[str] = []          # output waiting to be drawn (batched)
        self._size = (80, 24)
        self._theme = ("#1e1e1e", "#cccccc", "#aeafad", "#264f78")

        self.setContextMenuPolicy(Qt.NoContextMenu)
        self.page().setBackgroundColor(QColor("#1e1e1e"))
        self.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        self.bridge = _Bridge(self)
        self.bridge.ready_sig.connect(self._on_ready)
        self.bridge.input_sig.connect(self._send)   # typing after the shell exits restarts it
        self.bridge.resized_sig.connect(self._on_resize)
        self.channel = QWebChannel(self.page())
        self.channel.registerObject("bridge", self.bridge)
        self.page().setWebChannel(self.channel)

        self._flush_timer = QTimer(self)
        self._flush_timer.setInterval(16)
        self._flush_timer.timeout.connect(self._flush)
        self.load(QUrl.fromLocalFile(str(WEB_DIR / "terminal.html")))

    # ---- start-up ---------------------------------------------------------
    def _env(self) -> dict:
        env = dict(os.environ)
        env["TERM"] = "xterm-256color"
        env["COLORTERM"] = "truecolor"
        env["PYCODE_TERMINAL"] = "1"
        env.pop("QTWEBENGINE_CHROMIUM_FLAGS", None)
        extra = self.path_provider() if self.path_provider else []
        if extra:
            env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "")])
        return env

    def _on_ready(self, cols, rows):
        self._ready = True
        self._size = (cols, rows)
        self.set_theme(*self._theme)
        self._start_shell()

    def _start_shell(self):
        self.pty = WindowsPty(self) if IS_WINDOWS else PosixPty(self)
        self.pty.output.connect(self._on_output)
        self.pty.exited.connect(self._on_exit)
        cwd = self.cwd if os.path.isdir(self.cwd) else os.path.expanduser("~")
        try:
            self.pty.start(cwd, self._env(), *self._size)
        except Exception as exc:  # show the problem inside the terminal
            self._on_output(f"\r\nCould not start the shell: {exc}\r\n")
            self.pty = None
            return
        for cmd in self._pending:
            self.pty.write(cmd)
        self._pending.clear()

    def _on_output(self, text: str):
        self._out.append(text)
        if not self._flush_timer.isActive():
            self._flush_timer.start()

    def _flush(self):
        if not self._out:
            self._flush_timer.stop()
            return
        text = "".join(self._out)
        self._out.clear()
        self.page().runJavaScript(f"pyterm.write({json.dumps(text)})")

    def _on_exit(self):
        self._on_output("\r\n\x1b[90m[shell exited — press any key to start a new one]\x1b[0m\r\n")
        self.pty = None

    def _on_resize(self, cols, rows):
        self._size = (cols, rows)
        if self.pty:
            self.pty.resize(cols, rows)

    # ---- public API -------------------------------------------------------
    def _send(self, text: str):
        if self.pty:
            self.pty.write(text)
        elif self._ready:
            self._start_shell()
            self._send(text)
        else:
            self._pending.append(text)

    def run(self, command: str, echo: bool = True):
        self._send(command + "\r")

    def set_cwd(self, folder: str):
        if not folder or not os.path.isdir(folder):
            return
        self.cwd = folder
        if IS_WINDOWS:
            self._send(f'cd /d "{folder}"\r')
        else:
            self._send(f"cd {shlex.quote(folder)} && clear\r")

    def send_interrupt(self):
        if self.pty:
            self.pty.interrupt()

    def clear(self):
        self.page().runJavaScript("pyterm.clear()")

    def focus_terminal(self):
        self.setFocus()
        self.page().runJavaScript("pyterm.focus()")

    def set_theme(self, background: str, foreground: str, cursor: str = "#aeafad", selection: str = "#264f78"):
        self._theme = (background, foreground, cursor, selection)
        self.page().setBackgroundColor(QColor(background))
        if self._ready:
            self.page().runJavaScript(f"pyterm.setTheme({json.dumps(background)}, {json.dumps(foreground)}, "
                                      f"{json.dumps(cursor)}, {json.dumps(selection)})")

    def restart(self):
        if self.pty:
            self.pty.kill()
            self.pty = None
        self.clear()
        self._start_shell()

    def shutdown(self):
        if self.pty:
            self.pty.kill()
            self.pty = None

    def screen_text(self, callback):
        """Testing helper: callback(text currently in the terminal)."""
        self.page().runJavaScript("pyterm.text()", 0, callback)


def create_terminal(path_provider=None):
    """The full terminal when possible, otherwise the line-based one."""
    if not os.environ.get("PYCODE_SIMPLE_TERMINAL") and pty_available():
        return XtermTerminal(path_provider)
    from pycode.panels.terminal import Terminal
    return Terminal(path_provider)
