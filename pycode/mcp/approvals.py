"""Who may do what: AI access level, per-project "always allow", and the approval prompt.

Risk categories (each tool has one):
  read     look at the project, problems, output, git status           never asks
  edit     create/change files, git commit                              asks (or "always" for the project)
  delete   move files to the trash                                      asks (or "always")
  run      build, run, debug, package, install extensions               asks (or "always")
  command  run any shell command                                        asks, even in Trusted mode (or "always")
  publish  push to GitHub, Cloud Build                                  asks every time
  access   open another folder / create a project outside this one      asks every time
"""
from collections import deque

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QVBoxLayout)

LABELS = {"edit": "file changes", "delete": "deleting files", "run": "building and running",
          "command": "shell commands", "publish": "publishing", "access": "opening other folders"}
NEVER_ALWAYS = {"publish", "access"}
TRUSTED_SKIPS = {"edit", "delete", "run"}
TIMEOUT_MS = 5 * 60 * 1000


class ApprovalDialog(QDialog):
    def __init__(self, client: str, tool, details: dict, parent=None):
        super().__init__(parent)
        self.answer = "deny"
        self.setWindowTitle(f"{client} wants to {details.get('action', tool.title.lower())}")
        self.setMinimumWidth(620)
        title = QLabel(f"<b>{client}</b> wants to <b>{details.get('action', tool.title.lower())}</b>")
        title.setWordWrap(True)
        title.setTextFormat(Qt.RichText)
        layout = QVBoxLayout(self)
        layout.addWidget(title)
        if details.get("target"):
            target = QLabel(details["target"])
            target.setWordWrap(True)
            target.setTextInteractionFlags(Qt.TextSelectableByMouse)
            layout.addWidget(target)
        if details.get("preview"):
            box = QPlainTextEdit(details["preview"])
            box.setReadOnly(True)
            box.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
            box.setLineWrapMode(QPlainTextEdit.NoWrap)
            box.setMinimumHeight(220)
            layout.addWidget(box, 1)
        if details.get("note"):
            note = QLabel(details["note"])
            note.setWordWrap(True)
            note.setObjectName("PhaseNote")
            layout.addWidget(note)
        row = QHBoxLayout()
        row.addStretch()
        deny = QPushButton("Deny")
        deny.clicked.connect(lambda: self._done("deny"))
        row.addWidget(deny)
        if tool.risk not in NEVER_ALWAYS:
            always = QPushButton(f"Always Allow {LABELS.get(tool.risk, tool.risk).title()} in This Project")
            always.clicked.connect(lambda: self._done("always"))
            row.addWidget(always)
        allow = QPushButton("Allow")
        allow.setDefault(True)
        allow.clicked.connect(lambda: self._done("allow"))
        row.addWidget(allow)
        layout.addLayout(row)

    def _done(self, answer: str):
        self.answer = answer
        self.accept() if answer != "deny" else self.reject()


class Approvals(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self.queue: deque = deque()
        self.dialog: ApprovalDialog | None = None
        self.auto_answer = None          # tests: callable(tool, details) -> "allow" | "always" | "deny"

    def _project(self) -> str:
        return self.w.folder or ""

    def always_allowed(self, risk: str) -> bool:
        return risk in (self.w.settings.get("mcp.always_allowed", {}) or {}).get(self._project(), [])

    def _remember(self, risk: str):
        table = dict(self.w.settings.get("mcp.always_allowed", {}) or {})
        cats = set(table.get(self._project(), []))
        cats.add(risk)
        table[self._project()] = sorted(cats)
        self.w.settings.set("mcp.always_allowed", table)

    def forget_project(self, folder: str):
        table = dict(self.w.settings.get("mcp.always_allowed", {}) or {})
        table.pop(folder, None)
        self.w.settings.set("mcp.always_allowed", table)

    def request(self, client: str, tool, args: dict, details: dict, decided):
        access = self.w.settings.get("mcp.access", "ask")
        if access == "read":
            decided(False, "Py Design Studio is set to read-only for AI tools (Preferences → AI & MCP), so this can't be done. "
                           "Tell the user what you'd change instead.")
            return
        if tool.risk not in NEVER_ALWAYS:
            if (access == "trusted" and tool.risk in TRUSTED_SKIPS) or self.always_allowed(tool.risk):
                decided(True)
                return
        self.queue.append((client, tool, details, decided))
        self._next()

    def _next(self):
        if self.dialog or not self.queue:
            return
        client, tool, details, decided = self.queue.popleft()
        if self.auto_answer:
            answer = self.auto_answer(tool, details)
            self._apply(answer, tool, decided)
            QTimer.singleShot(0, self._next)
            return
        self.dialog = ApprovalDialog(client, tool, details, self.w)
        timer = QTimer(self.dialog)
        timer.setSingleShot(True)
        timer.timeout.connect(self.dialog.reject)
        timer.start(TIMEOUT_MS)

        def finished(_code, dlg=self.dialog):
            self._apply(dlg.answer, tool, decided)
            dlg.deleteLater()
            self.dialog = None
            QTimer.singleShot(0, self._next)
        self.dialog.finished.connect(finished)
        self.w.raise_()
        self.w.activateWindow()
        QApplication.alert(self.w)
        self.dialog.open()

    def _apply(self, answer: str, tool, decided):
        if answer == "always" and tool.risk not in NEVER_ALWAYS:
            self._remember(tool.risk)
        decided(answer in ("allow", "always"))
