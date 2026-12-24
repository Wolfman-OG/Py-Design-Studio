"""Built-in terminal panel.

Runs one persistent shell (bash/zsh on Linux and macOS, cmd on Windows) so
`cd`, environment variables and so on carry over between commands.
After each command a marker line reports the shell's current folder, which
Py Design Studio uses for the prompt.

Phase 1 limitation: this is a line-based terminal, not a full terminal
emulator, so full-screen programs (vim, nano, top) won't display properly.
"""
import os
import re
import sys

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt
from PySide6.QtGui import QFontDatabase, QTextCursor
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QToolButton,
                               QVBoxLayout, QWidget)

MARKER = "__PYCODE_CWD__"
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\x1b\[PYC\]")
IS_WINDOWS = sys.platform.startswith("win")


class Terminal(QWidget):
    MAX_BLOCKS = 5000
    is_full_terminal = False

    def __init__(self, path_provider=None, parent=None):
        super().__init__(parent)
        self.path_provider = path_provider   # returns extra folders to put on PATH
        self.cwd = os.path.expanduser("~")
        self.history: list[str] = []
        self.history_pos = 0
        self._buffer = ""
        self.process: QProcess | None = None

        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)

        self.output = QPlainTextEdit()
        self.output.setObjectName("Terminal")
        self.output.setReadOnly(True)
        self.output.setFont(font)
        self.output.setMaximumBlockCount(self.MAX_BLOCKS)

        self.prompt = QLabel()
        self.prompt.setFont(font)
        self.input = QLineEdit()
        self.input.setObjectName("TerminalInput")
        self.input.setFont(font)
        self.input.setPlaceholderText("Type a command and press Enter")
        self.input.returnPressed.connect(self._submit)
        self.input.installEventFilter(self)

        clear_btn = QToolButton(text="Clear", toolTip="Clear the terminal")
        clear_btn.clicked.connect(self.output.clear)
        stop_btn = QToolButton(text="Stop", toolTip="Stop the running command and restart the shell")
        stop_btn.clicked.connect(self.restart)

        row = QHBoxLayout()
        row.setContentsMargins(6, 0, 6, 0)
        row.addWidget(self.prompt)
        row.addWidget(self.input, 1)
        row.addWidget(clear_btn)
        row.addWidget(stop_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.output, 1)
        layout.addLayout(row)

        self.start()

    # ---- shell process --------------------------------------------------
    def _shell(self) -> tuple[str, list[str]]:
        if IS_WINDOWS:
            return os.environ.get("COMSPEC", "cmd.exe"), ["/Q", "/K"]
        shell = os.environ.get("SHELL") or "/bin/bash"
        if not os.path.exists(shell):
            shell = "/bin/sh"
        return shell, []

    def start(self):
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("TERM", "dumb")
        env.insert("PYCODE_TERMINAL", "1")
        extra = self.path_provider() if self.path_provider else []
        if extra:
            env.insert("PATH", os.pathsep.join(extra + [env.value("PATH")]))
        if IS_WINDOWS:
            env.insert("PROMPT", "$E[PYC]")  # stripped from output
        self.process.setProcessEnvironment(env)
        self.process.setWorkingDirectory(self.cwd if os.path.isdir(self.cwd) else os.path.expanduser("~"))
        self.process.readyReadStandardOutput.connect(self._read)
        self.process.finished.connect(self._finished)
        program, args = self._shell()
        self.process.start(program, args)
        self._update_prompt()
        self._send_marker()

    def restart(self):
        if self.process:
            self.process.finished.disconnect(self._finished)
            self.process.kill()
            self.process.waitForFinished(1000)
        self._append("\n[shell restarted]\n")
        self.start()

    def shutdown(self):
        if self.process and self.process.state() != QProcess.NotRunning:
            self.process.finished.disconnect(self._finished)
            self.process.kill()
            self.process.waitForFinished(1000)

    def _finished(self, *_):
        self._append("\n[shell exited — press Stop to restart]\n")

    def _send_marker(self):
        if IS_WINDOWS:
            self._write(f"echo {MARKER}%CD%")
        else:
            self._write(f'printf "\\n{MARKER}%s\\n" "$PWD"')

    def _write(self, line: str):
        if self.process and self.process.state() != QProcess.NotRunning:
            self.process.write((line + ("\r\n" if IS_WINDOWS else "\n")).encode())

    # ---- input / output -------------------------------------------------
    def run(self, command: str, echo: bool = True):
        """Run a command as if the user typed it (used by later phases too)."""
        if echo:
            self._append(f"{self._prompt_text()} {command}\n")
        if command.strip():
            self.history.append(command)
        self.history_pos = len(self.history)
        self._write(command)
        self._send_marker()

    def set_cwd(self, folder: str):
        if folder and os.path.isdir(folder):
            quoted = f'"{folder}"' if IS_WINDOWS else "'" + folder.replace("'", "'\\''") + "'"
            self.run(("cd /d " if IS_WINDOWS else "cd ") + quoted, echo=False)

    def _submit(self):
        command = self.input.text()
        self.input.clear()
        self.run(command)

    def _read(self):
        data = bytes(self.process.readAllStandardOutput()).decode(errors="replace")
        self._buffer += ANSI.sub("", data).replace("\r\n", "\n").replace("\r", "")
        lines = self._buffer.split("\n")
        self._buffer = lines.pop()  # keep any partial line for next time
        out = []
        for line in lines:
            if MARKER in line:
                self.cwd = line.split(MARKER, 1)[1].strip() or self.cwd
                self._update_prompt()
                if out and out[-1] == "":
                    out.pop()  # the blank line printf adds before the marker
            elif not (IS_WINDOWS and line.strip().lower().startswith(f"echo {MARKER.lower()}")):
                out.append(line)
        # flush a partial line (e.g. a program prompting for input) unless it's our marker
        if self._buffer and MARKER not in self._buffer and not self._buffer.startswith("__PYC"):
            out.append(self._buffer)
            self._buffer = ""
            self._append("\n".join(out))
        elif out:
            self._append("\n".join(out) + "\n")

    def _append(self, text: str):
        if not text:
            return
        cursor = self.output.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(text)
        self.output.setTextCursor(cursor)
        self.output.ensureCursorVisible()

    def _prompt_text(self) -> str:
        home = os.path.expanduser("~")
        shown = self.cwd
        if not IS_WINDOWS and shown.startswith(home):
            shown = "~" + shown[len(home):]
        return f"{shown} {'>' if IS_WINDOWS else '$'}"

    def _update_prompt(self):
        self.prompt.setText(self._prompt_text())

    # ---- same API as the full terminal ------------------------------------
    def focus_terminal(self):
        self.input.setFocus()

    def send_interrupt(self):
        self.restart()

    def clear(self):
        self.output.clear()

    def set_theme(self, *args):
        pass  # follows the application palette

    def eventFilter(self, obj, event):
        if obj is self.input and event.type() == event.Type.KeyPress and self.history:
            if event.key() == Qt.Key_Up:
                self.history_pos = max(0, self.history_pos - 1)
                self.input.setText(self.history[self.history_pos])
                return True
            if event.key() == Qt.Key_Down:
                self.history_pos = min(len(self.history), self.history_pos + 1)
                self.input.setText(self.history[self.history_pos] if self.history_pos < len(self.history) else "")
                return True
        return super().eventFilter(obj, event)
