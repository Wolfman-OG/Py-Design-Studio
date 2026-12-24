"""Welcome page shown when no files are open."""
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from pycode import __version__


class WelcomePage(QWidget):
    new_project = Signal()
    new_file = Signal()
    open_file = Signal()
    open_folder = Signal()
    open_recent = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Welcome")
        self.setAttribute(Qt.WA_StyledBackground, True)

        title = QLabel("Py Design Studio")
        title.setObjectName("WelcomeTitle")
        sub = QLabel(f"Multi-language IDE · version {__version__}")
        sub.setObjectName("WelcomeSub")

        start = QVBoxLayout()
        start.addWidget(self._heading("Start"))
        for text, signal in (("New Project…", self.new_project), ("New File", self.new_file),
                             ("Open File…", self.open_file), ("Open Folder…", self.open_folder)):
            start.addWidget(self._link(text, signal.emit))
        start.addStretch()

        self.recent_box = QVBoxLayout()
        recent = QVBoxLayout()
        recent.addWidget(self._heading("Recent"))
        recent.addLayout(self.recent_box)
        recent.addStretch()

        columns = QHBoxLayout()
        columns.addLayout(start, 1)
        columns.addSpacing(40)
        columns.addLayout(recent, 2)

        note = QLabel("Build & Run (F5) works for Python, C, C++, C#, Java, JavaScript, PHP, Assembly and COBOL. Install languages from the Extensions panel.")
        note.setObjectName("PhaseNote")
        note.setWordWrap(True)

        inner = QVBoxLayout()
        inner.addWidget(title)
        inner.addWidget(sub)
        inner.addSpacing(30)
        inner.addLayout(columns)
        inner.addStretch()
        inner.addWidget(note)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(60, 50, 60, 30)
        outer.addLayout(inner)
        outer.addStretch()

    @staticmethod
    def _heading(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet("font-size: 15px; font-weight: bold;")
        return label

    @staticmethod
    def _link(text: str, slot) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName("WelcomeLink")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFlat(True)
        btn.clicked.connect(slot)
        return btn

    def set_recent(self, folders: list[str]):
        while self.recent_box.count():
            item = self.recent_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        shown = [f for f in folders if os.path.isdir(f)][:8]
        if not shown:
            self.recent_box.addWidget(QLabel("No recent folders"))
        for folder in shown:
            btn = self._link(f"{os.path.basename(folder) or folder}    {folder}",
                             lambda _=False, f=folder: self.open_recent.emit(f))
            btn.setToolTip(folder)
            self.recent_box.addWidget(btn)
