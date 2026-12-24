"""Side-by-side diff of a changed file (Monaco's diff editor)."""
import json
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from pycode import languages

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "editor", "web", "diff.html")


class DiffDialog(QDialog):
    def __init__(self, title: str, original: str, modified: str, path: str, dark: bool, open_file=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(1100, 700)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self._args = [original, modified, languages.detect(path)[0], "vs-dark" if dark else "vs"]
        from PySide6.QtWebEngineCore import QWebEngineSettings
        from PySide6.QtWebEngineWidgets import QWebEngineView
        self.view = QWebEngineView()
        self.view.page().setBackgroundColor(QColor("#1e1e1e" if dark else "#ffffff"))
        self.view.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        self.view.loadFinished.connect(lambda ok: self._show(True))
        self.view.load(QUrl.fromLocalFile(WEB))

        legend = QLabel("Left: last committed version    ·    Right: your version")
        legend.setObjectName("PhaseNote")
        self.side = QCheckBox("Side by side")
        self.side.setChecked(True)
        self.side.toggled.connect(self._show)
        buttons = QHBoxLayout()
        buttons.addWidget(legend, 1)
        buttons.addWidget(self.side)
        if open_file and os.path.isfile(path):
            btn = QPushButton("Open File")
            btn.clicked.connect(lambda: (open_file(path), self.close()))
            buttons.addWidget(btn)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.view, 1)
        layout.addLayout(buttons)

    def set_legend(self, left: str, right: str):
        self.findChild(QLabel).setText(f"Left: {left}    ·    Right: {right}")

    def _show(self, *_):
        args = ", ".join(json.dumps(a) for a in self._args + [self.side.isChecked()])
        self.view.page().runJavaScript(f"pydiff.show({args})")
