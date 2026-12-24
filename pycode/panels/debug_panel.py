"""RUN AND DEBUG sidebar (Ctrl+Shift+D) and the DEBUG CONSOLE tab."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFontDatabase, QTextCursor
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
                               QPushButton, QSplitter, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)


def _section(title: str) -> QLabel:
    label = QLabel(title)
    label.setObjectName("SidebarTitle")
    return label


class DebugPanel(QWidget):
    def __init__(self, session, window, parent=None):
        super().__init__(parent)
        self.session = session
        self.w = window

        title = _section("RUN AND DEBUG")
        self.status = QLabel("Not debugging. Click in the margin left of a line number to add a breakpoint, then press F5.")
        self.status.setWordWrap(True)
        self.status.setObjectName("PhaseNote")

        self.buttons = {}
        bar = QHBoxLayout()
        for key, text, tip, slot in (("start", "▶", "Start / Continue (F5)", session.start),
                                     ("pause", "⏸", "Pause", session.pause),
                                     ("over", "⤼", "Step Over (F10)", session.step_over),
                                     ("into", "⤓", "Step Into (F11)", session.step_into),
                                     ("out", "⤒", "Step Out (Shift+F11)", session.step_out),
                                     ("restart", "⟲", "Restart", session.restart),
                                     ("stop", "■", "Stop (Shift+F5)", session.stop)):
            btn = QToolButton(text=text, toolTip=tip)
            btn.setMinimumWidth(34)
            btn.clicked.connect(slot)
            bar.addWidget(btn)
            self.buttons[key] = btn
        bar.addStretch()
        from pycode.help.viewer import help_button
        bar.addWidget(help_button(self, "05-debugging.md"))

        self.variables = QTreeWidget()
        self.variables.setHeaderLabels(["Variable", "Value", "Type"])
        self.variables.setColumnWidth(0, 120)
        self.variables.setColumnWidth(1, 140)
        self.variables.itemExpanded.connect(self._expand)

        self.watch_input = QLineEdit()
        self.watch_input.setPlaceholderText("Add a watch expression and press Enter")
        self.watch_input.returnPressed.connect(self._add_watch)
        self.watch = QTreeWidget()
        self.watch.setHeaderLabels(["Expression", "Value"])
        self.watch.setRootIsDecorated(False)
        self.watch.itemDoubleClicked.connect(self._remove_watch)
        self.watch.setToolTip("Double-click an expression to remove it")

        self.stack = QListWidget()
        self.stack.itemClicked.connect(self._frame_clicked)

        self.bps = QListWidget()
        self.bps.itemDoubleClicked.connect(self._bp_clicked)
        clear_bps = QPushButton("Remove All Breakpoints")
        clear_bps.clicked.connect(window.clear_breakpoints)

        def box(*widgets):
            wdg = QWidget()
            lay = QVBoxLayout(wdg)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(2)
            for x in widgets:
                lay.addWidget(x)
            return wdg

        split = QSplitter(Qt.Vertical)
        split.addWidget(box(_section("VARIABLES"), self.variables))
        split.addWidget(box(_section("WATCH"), self.watch_input, self.watch))
        split.addWidget(box(_section("CALL STACK"), self.stack))
        split.addWidget(box(_section("BREAKPOINTS"), self.bps, clear_bps))
        split.setSizes([260, 120, 120, 120])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 4)
        layout.addWidget(title)
        layout.addLayout(bar)
        layout.addWidget(self.status)
        layout.addWidget(split, 1)

        session.state_changed.connect(self._state)
        session.stopped.connect(self._show_stack)
        session.scopes_ready.connect(self._show_scopes)
        session.watch_ready.connect(self._show_watch)
        self._state("idle")

    # ---- display ----------------------------------------------------------------------
    def _state(self, state: str):
        texts = {"idle": "Not debugging. Click in the margin left of a line number to add a breakpoint, then press F5.",
                 "starting": "Starting the debugger…", "running": "Running… (paused at the next breakpoint)",
                 "stopped": "Paused. Step with F10 / F11, continue with F5."}
        self.status.setText(texts.get(state, state))
        stopped, active = state == "stopped", state != "idle"
        self.buttons["start"].setToolTip("Continue (F5)" if stopped else "Start Debugging (F5)")
        self.buttons["start"].setEnabled(not active or stopped)
        self.buttons["pause"].setEnabled(state == "running")
        for key in ("over", "into", "out"):
            self.buttons[key].setEnabled(stopped)
        self.buttons["restart"].setEnabled(active)
        self.buttons["stop"].setEnabled(active)
        if not active:
            self.variables.clear()
            self.stack.clear()

    def _show_stack(self, frames: list, reason: str):
        self.stack.clear()
        for f in frames:
            src = f.get("source") or {}
            where = f"{os.path.basename(src.get('path') or src.get('name') or '?')}:{f.get('line', 0)}"
            item = QListWidgetItem(f"{f.get('name', '?')}    {where}")
            item.setData(Qt.UserRole, f)
            if not src.get("path"):
                item.setForeground(self.palette().placeholderText())
            self.stack.addItem(item)
        if frames:
            self.stack.setCurrentRow(0)
            self.status.setText(f"Paused ({reason or 'stopped'}) in {frames[0].get('name', '?')}. "
                                "Step with F10 / F11, continue with F5.")

    def _var_item(self, var: dict) -> QTreeWidgetItem:
        item = QTreeWidgetItem([var.get("name", ""), var.get("value", ""), var.get("type", "") or ""])
        item.setToolTip(1, var.get("value", ""))
        ref = var.get("variablesReference", 0)
        item.setData(0, Qt.UserRole, ref)
        if ref:
            item.addChild(QTreeWidgetItem(["…"]))
        return item

    def _show_scopes(self, scopes: list):
        self.variables.clear()
        for name, variables in scopes:
            group = QTreeWidgetItem([name])
            font = group.font(0)
            font.setBold(True)
            group.setFont(0, font)
            self.variables.addTopLevelItem(group)
            for var in variables:
                if var.get("name", "").startswith(("special variables", "function variables")):
                    continue
                group.addChild(self._var_item(var))
            group.setExpanded(name.lower() not in ("registers", "globals"))

    def _expand(self, item: QTreeWidgetItem):
        ref = item.data(0, Qt.UserRole)
        if not ref or item.childCount() != 1 or item.child(0).text(0) != "…":
            return

        def got(variables):
            item.takeChildren()
            for var in variables:
                item.addChild(self._var_item(var))
        self.session.variables(ref, got)

    def _show_watch(self, results: list):
        self.watch.clear()
        for expr, value in results:
            self.watch.addTopLevelItem(QTreeWidgetItem([expr, value]))

    def refresh_breakpoints(self, breakpoints: dict):
        self.bps.clear()
        for path, lines in sorted(breakpoints.items()):
            for line in lines:
                item = QListWidgetItem(f"● {os.path.basename(path)}:{line}")
                item.setForeground(QColor("#e51400"))
                item.setToolTip(path)
                item.setData(Qt.UserRole, (path, line))
                self.bps.addItem(item)

    # ---- actions ---------------------------------------------------------------------------
    def _add_watch(self):
        expr = self.watch_input.text().strip()
        if expr and expr not in self.session.watches:
            self.session.watches.append(expr)
            self.session.evaluate_watches()
        self.watch_input.clear()

    def _remove_watch(self, item, _col):
        if item.text(0) in self.session.watches:
            self.session.watches.remove(item.text(0))
        self.session.evaluate_watches()

    def _frame_clicked(self, item):
        frame = item.data(Qt.UserRole)
        if frame:
            self.session.select_frame(frame)

    def _bp_clicked(self, item):
        path, line = item.data(Qt.UserRole)
        self.w.editor.goto(path, line)


class DebugConsole(QWidget):
    """Program output while debugging, plus an input line to evaluate expressions when paused."""

    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setFont(font)
        self.text.setObjectName("Output")
        self.text.setMaximumBlockCount(10000)
        self.input = QLineEdit()
        self.input.setFont(font)
        self.input.setPlaceholderText("Evaluate an expression while paused (e.g. a variable name) and press Enter")
        self.input.returnPressed.connect(self._evaluate)
        clear = QToolButton(text="Clear")
        clear.clicked.connect(self.text.clear)
        row = QHBoxLayout()
        row.addWidget(self.input, 1)
        row.addWidget(clear)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.text, 1)
        layout.addLayout(row)
        session.output.connect(self.append)

    def append(self, category: str, text: str):
        cursor = self.text.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(text)
        self.text.setTextCursor(cursor)
        self.text.ensureCursorVisible()

    def _evaluate(self):
        expr = self.input.text().strip()
        self.input.clear()
        if not expr:
            return
        if self.session.state != "stopped":
            self.append("console", "(pause at a breakpoint to evaluate expressions)\n")
            return
        self.append("console", f"> {expr}\n")
        self.session.evaluate(expr, lambda value, ok: self.append("console", f"{value}\n"))
