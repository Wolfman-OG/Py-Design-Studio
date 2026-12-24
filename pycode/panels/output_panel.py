"""Output panel — Py Design Studio's log and build output.

Build output lines that point at a file (compiler errors, tracebacks) are
coloured and clickable: click one to jump to that file and line.
"""
import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit

COLORS = {"error": "#f14c4c", "warning": "#cca700", "info": "#3794ff", "success": "#23d18b", "header": "#3794ff"}


class OutputPanel(QPlainTextEdit):
    location_clicked = Signal(str, int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Output")
        self.setReadOnly(True)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.setMaximumBlockCount(10000)
        self.setMouseTracking(True)
        self._locations: list[tuple[str, int, int]] = []

    def _append(self, text: str, color: str | None = None, location=None, underline=False):
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        if color:
            fmt.setForeground(QColor(color))
        if underline:
            fmt.setFontUnderline(True)
        cursor.insertText(text, fmt)
        if location:
            self._locations.append(location)
            cursor.block().setUserState(len(self._locations) - 1)
        cursor.insertText("\n", QTextCharFormat())
        cursor.block().setUserState(-1)
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def log(self, text: str):
        """Timestamped Py Design Studio message."""
        self._append(f"[{time.strftime('%H:%M:%S')}] {text}")

    def header(self, text: str):
        self._append(text, COLORS["header"])

    def build_line(self, text: str, location=None, severity: str | None = None):
        color = COLORS.get(severity) if severity else (COLORS["info"] if location else None)
        self._append(text, color, location, underline=bool(location))

    def result(self, text: str, ok: bool):
        self._append(text, COLORS["success" if ok else "error"])

    # ---- clicking -----------------------------------------------------------
    def _location_at(self, pos):
        block = self.cursorForPosition(pos).block()
        index = block.userState()
        if 0 <= index < len(self._locations):
            return self._locations[index]
        return None

    def mouseMoveEvent(self, event):
        self.viewport().setCursor(Qt.PointingHandCursor if self._location_at(event.position().toPoint())
                                  else Qt.IBeamCursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() == Qt.LeftButton and not self.textCursor().hasSelection():
            loc = self._location_at(event.position().toPoint())
            if loc:
                self.location_clicked.emit(*loc)
