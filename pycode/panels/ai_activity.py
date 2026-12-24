"""AI ACTIVITY tab: every request AI tools made through Py Design Studio's MCP server."""
import json
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

COLORS = {"ok": "#4caf50", "error": "#e51400", "denied": "#ff9800"}
MAX_ROWS = 2000


class AiActivityPanel(QWidget):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.w = window
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Time", "AI tool", "Action", "Details", "Result", "Took"])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        for col, width in enumerate((70, 120, 150, 420, 70, 60)):
            self.tree.setColumnWidth(col, width)
        self.tree.itemDoubleClicked.connect(self._details)
        self.summary = QLabel()
        self.summary.setObjectName("PhaseNote")
        connect = QPushButton("Connect AI Tools…")
        connect.clicked.connect(window.open_connect_dialog)
        clear = QPushButton("Clear")
        clear.clicked.connect(self.tree.clear)
        row = QHBoxLayout()
        row.addWidget(self.summary, 1)
        row.addWidget(connect)
        row.addWidget(clear)
        from pycode.help.viewer import help_button
        row.addWidget(help_button(self, "11-ai-tools-and-permissions.md", anchor="ai-activity"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(row)
        layout.addWidget(self.tree, 1)
        self.update_summary()

    def update_summary(self):
        server = getattr(self.w, "mcp", None)
        if not server or not server.running:
            self.summary.setText("MCP server is off: AI tools can't use Py Design Studio. Turn it on in Connect AI Tools…")
            return
        clients = sorted({c["client"] for c in server.connected_clients()})
        self.summary.setText(f"MCP server on ({server.url}) · connected: {', '.join(clients) or 'none yet'} · "
                             "double-click a row for details")

    def add(self, entry: dict):
        item = QTreeWidgetItem([time.strftime("%H:%M:%S", time.localtime(entry["time"])), entry.get("client", ""),
                                entry.get("tool", ""), entry.get("summary", ""), entry.get("result", ""),
                                f"{entry.get('ms', 0) / 1000:.1f}s" if entry.get("ms") else ""])
        item.setForeground(4, QColor(COLORS.get(entry.get("result"), "#999999")))
        item.setToolTip(3, entry.get("summary", ""))
        item.setData(0, Qt.UserRole, entry)
        self.tree.addTopLevelItem(item)
        while self.tree.topLevelItemCount() > MAX_ROWS:
            self.tree.takeTopLevelItem(0)
        self.tree.scrollToBottom()
        self.update_summary()

    def _details(self, item, _col):
        entry = item.data(0, Qt.UserRole) or {}
        dlg = QDialog(self)
        dlg.setWindowTitle(f"{entry.get('client', '')}: {entry.get('tool', '')}")
        dlg.resize(700, 500)
        text = QPlainTextEdit(f"Arguments:\n{json.dumps(entry.get('args', {}), indent=2, ensure_ascii=False)}\n\n"
                              f"Result ({entry.get('result', '')}):\n{entry.get('detail', '')}")
        text.setReadOnly(True)
        text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dlg.accept)
        lay = QVBoxLayout(dlg)
        lay.addWidget(text)
        lay.addWidget(buttons)
        dlg.exec()
