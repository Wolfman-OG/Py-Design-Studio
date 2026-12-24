"""AI → Connect AI Tools…: turn the MCP server on, see who's connected, and connect Claude Desktop,
Claude Code or any other MCP-capable tool with one click or a copy-paste."""
import json
import os
import shutil
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout)

from pycode.mcp.server import info_path
from pycode.mcp.tools import launcher


def claude_desktop_config() -> str:
    if sys.platform.startswith("win"):
        return os.path.join(os.environ.get("APPDATA", os.path.expanduser("~\\AppData\\Roaming")), "Claude",
                            "claude_desktop_config.json")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Claude/claude_desktop_config.json")
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "Claude",
                        "claude_desktop_config.json")


def bridge_command(config_dir: str) -> list[str]:
    return launcher(cli=True) + ["--mcp-bridge", "--info", info_path(config_dir)]


SERVER_NAME = "py-design-studio"
OLD_SERVER_NAME = "pycode"          # PyCode 1.0.0


def server_entry(config_dir: str) -> dict:
    argv = bridge_command(config_dir)
    return {"command": argv[0], "args": argv[1:]}


def add_to_claude_desktop(config_dir: str, path: str | None = None) -> tuple[bool, str]:
    """Add (or update) the "py-design-studio" entry in Claude Desktop's config (replacing PyCode 1.0.0's
    "pycode" entry). Returns (ok, message)."""
    path = path or claude_desktop_config()
    data = {}
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            data = json.loads(text) if text.strip() else {}
        except (OSError, ValueError) as exc:
            return False, f"Claude Desktop's settings file couldn't be read, so it wasn't changed:\n{path}\n\n{exc}"
        if not isinstance(data, dict):
            return False, f"Claude Desktop's settings file has an unexpected format, so it wasn't changed:\n{path}"
        shutil.copy2(path, path + ".bak")
    servers = data.setdefault("mcpServers", {})
    servers.pop(OLD_SERVER_NAME, None)
    servers[SERVER_NAME] = server_entry(config_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    return True, path


def claude_code_command(config_dir: str) -> str:
    argv = bridge_command(config_dir)
    q = (lambda a: f'"{a}"' if " " in a else a)
    return f"claude mcp add {SERVER_NAME} --scope user -- " + " ".join(q(a) for a in argv)


class ConnectDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self.server = window.mcp
        self.cfg = self.server.config_dir
        self.setWindowTitle("Connect AI Tools")
        self.resize(720, 640)
        mono = QFontDatabase.systemFont(QFontDatabase.FixedFont)

        # ---- server ----
        top = QGroupBox("Py Design Studio's MCP server")
        t = QVBoxLayout(top)
        self.enabled = QCheckBox("Turn on the MCP server (AI tools can only connect while Py Design Studio is open)")
        self.enabled.setChecked(bool(window.settings.get("mcp.enabled")))
        self.enabled.toggled.connect(lambda v: window.settings.set("mcp.enabled", v))
        t.addWidget(self.enabled)
        row = QHBoxLayout()
        row.addWidget(QLabel("AI tools may:"))
        self.access = QComboBox()
        self.access.addItems(["Only read (no changes)", "Ask me before changes and runs (recommended)",
                              "Change, build and run without asking (trusted)"])
        values = ["read", "ask", "trusted"]
        self.access.setCurrentIndex(values.index(window.settings.get("mcp.access", "ask"))
                                    if window.settings.get("mcp.access", "ask") in values else 1)
        self.access.currentIndexChanged.connect(lambda i: window.settings.set("mcp.access", values[i]))
        row.addWidget(self.access, 1)
        t.addLayout(row)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        t.addWidget(self.status)

        # ---- Claude Desktop ----
        desk = QGroupBox("Claude Desktop")
        d = QVBoxLayout(desk)
        d.addWidget(QLabel("Adds Py Design Studio to Claude Desktop's MCP servers. Restart Claude Desktop afterwards; "
                           "Py Design Studio then shows up in Claude's tools."))
        drow = QHBoxLayout()
        add_desktop = QPushButton("Add Py Design Studio to Claude Desktop")
        add_desktop.clicked.connect(self._add_desktop)
        drow.addWidget(add_desktop)
        drow.addStretch()
        d.addLayout(drow)

        # ---- Claude Code ----
        code = QGroupBox("Claude Code")
        c = QVBoxLayout(code)
        c.addWidget(QLabel("Run this once in a terminal (it adds Py Design Studio for all your projects):"))
        self.cc_cmd = QLineEdit(claude_code_command(self.cfg))
        self.cc_cmd.setReadOnly(True)
        self.cc_cmd.setFont(mono)
        self.cc_cmd.setCursorPosition(0)
        c.addWidget(self.cc_cmd)
        renamed = QLabel("Connected Claude Code before, when the app was called PyCode? Remove the old entry "
                         f"once with <code>claude mcp remove {OLD_SERVER_NAME} --scope user</code>.")
        renamed.setObjectName("PhaseNote")
        renamed.setWordWrap(True)
        c.addWidget(renamed)
        crow = QHBoxLayout()
        copy_cc = QPushButton("Copy")
        copy_cc.clicked.connect(lambda: self._copy(self.cc_cmd.text()))
        run_cc = QPushButton("Run in Py Design Studio's Terminal")
        run_cc.setEnabled(shutil.which("claude") is not None)
        run_cc.setToolTip("" if run_cc.isEnabled() else "The claude command wasn't found on this computer.")
        run_cc.clicked.connect(self._run_cc)
        crow.addWidget(copy_cc)
        crow.addWidget(run_cc)
        crow.addStretch()
        c.addLayout(crow)

        # ---- others ----
        other = QGroupBox("Other AI tools (local models, editors, agents)")
        o = QVBoxLayout(other)
        o.addWidget(QLabel("Tools that start a command: paste this into their MCP settings (\"mcpServers\")."))
        self.json_box = QPlainTextEdit(json.dumps({"mcpServers": {SERVER_NAME: server_entry(self.cfg)}}, indent=2))
        self.json_box.setReadOnly(True)
        self.json_box.setFont(mono)
        self.json_box.setMaximumHeight(120)
        o.addWidget(self.json_box)
        orow = QHBoxLayout()
        copy_json = QPushButton("Copy")
        copy_json.clicked.connect(lambda: self._copy(self.json_box.toPlainText()))
        orow.addWidget(copy_json)
        orow.addStretch()
        o.addLayout(orow)
        o.addWidget(QLabel("Tools that connect by address (Streamable HTTP):"))
        hrow = QHBoxLayout()
        self.url = QLineEdit()
        self.url.setReadOnly(True)
        self.url.setFont(mono)
        self.token = QLineEdit()
        self.token.setReadOnly(True)
        self.token.setEchoMode(QLineEdit.Password)
        self.token.setFont(mono)
        show = QPushButton("Show")
        show.setCheckable(True)
        show.toggled.connect(lambda on: self.token.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        copy_tok = QPushButton("Copy Token")
        copy_tok.clicked.connect(lambda: self._copy(self.token.text()))
        new_tok = QPushButton("New Token")
        new_tok.setToolTip("Disconnects tools that use the old token. Command-based tools reconnect by themselves.")
        new_tok.clicked.connect(self._new_token)
        hrow.addWidget(self.url, 2)
        hrow.addWidget(QLabel("Token:"))
        hrow.addWidget(self.token, 2)
        hrow.addWidget(show)
        hrow.addWidget(copy_tok)
        hrow.addWidget(new_tok)
        o.addLayout(hrow)
        o.addWidget(QLabel("Send the token as the header  Authorization: Bearer <token>. The server only accepts "
                           "connections from this computer."))

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.accept)
        from pycode.help.viewer import add_help_to_buttons
        add_help_to_buttons(self, buttons, "11-ai-tools-and-permissions.md")
        layout = QVBoxLayout(self)
        for wdg in (top, desk, code, other):
            layout.addWidget(wdg)
        layout.addStretch()
        layout.addWidget(buttons)
        for lbl in self.findChildren(QLabel):
            lbl.setWordWrap(True)

        self.server.state_changed.connect(self._refresh)
        self.server.clients_changed.connect(self._refresh)
        self._refresh()

    def _refresh(self, *_):
        if self.server.running:
            clients = self.server.connected_clients()
            who = ", ".join(sorted({c["client"] for c in clients})) or "none yet"
            self.status.setText(f"● Running at {self.server.url}   ·   Connected: {who}")
            self.url.setText(self.server.url)
            self.url.setCursorPosition(0)
            self.token.setText(self.server.token)
        else:
            self.status.setText("○ Off. Tick the box above to let AI tools connect.")
            self.url.setText("")
            self.token.setText("")

    def _copy(self, text: str):
        QGuiApplication.clipboard().setText(text)
        self.w.statusBar().showMessage("Copied.", 2000)

    def _add_desktop(self):
        if not self.enabled.isChecked():
            self.enabled.setChecked(True)
        ok, message = add_to_claude_desktop(self.cfg)
        if ok:
            QMessageBox.information(self, "Claude Desktop", f"Py Design Studio was added to Claude Desktop:\n{message}\n\n"
                                    "Restart Claude Desktop (quit it fully, then open it again).")
        else:
            QMessageBox.warning(self, "Claude Desktop", message)

    def _run_cc(self):
        if not self.enabled.isChecked():
            self.enabled.setChecked(True)
        self.w.show_panel_tab("terminal")
        self.w.terminal.run(self.cc_cmd.text())

    def _new_token(self):
        self.server.regenerate_token()
        self._refresh()
