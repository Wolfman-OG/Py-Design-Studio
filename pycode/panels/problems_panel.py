"""Problems tab: errors and warnings from the last build. Click one to jump to it."""
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

ICONS = {"error": ("✖", "#f14c4c"), "warning": ("⚠", "#cca700"), "info": ("ℹ", "#3794ff")}


class ProblemsPanel(QTreeWidget):
    location_clicked = Signal(str, int, int)
    count_changed = Signal(int, int)    # errors, warnings

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderLabels(["", "Problem", "File", "Line"])
        self.setRootIsDecorated(False)
        self.setColumnWidth(0, 28)
        self.setColumnWidth(1, 520)
        self.setColumnWidth(2, 220)
        self.setUniformRowHeights(True)
        self.itemActivated.connect(self._open)
        self.itemClicked.connect(self._open)
        self.problems = []
        self.root_folder = ""

    def set_problems(self, problems, root_folder: str = ""):
        self.clear()
        self.problems = list(problems)
        self.root_folder = root_folder
        order = {"error": 0, "warning": 1, "info": 2}
        for p in sorted(self.problems, key=lambda p: (order.get(p.severity, 3), p.path, p.line)):
            icon, color = ICONS.get(p.severity, ("•", "#999999"))
            shown = os.path.relpath(p.path, root_folder) if root_folder and p.path.startswith(root_folder) else p.path
            item = QTreeWidgetItem(["", p.message, shown, str(p.line)])
            item.setText(0, icon)
            item.setForeground(0, QColor(color))
            item.setToolTip(1, p.message)
            item.setData(0, Qt.UserRole, (p.path, p.line, p.col))
            self.addTopLevelItem(item)
        errors = sum(1 for p in self.problems if p.severity == "error")
        warnings = sum(1 for p in self.problems if p.severity == "warning")
        self.count_changed.emit(errors, warnings)

    def for_file(self, path: str):
        norm = os.path.normcase(os.path.abspath(path))
        return [p for p in self.problems if os.path.normcase(os.path.abspath(p.path)) == norm]

    def _open(self, item, *_):
        loc = item.data(0, Qt.UserRole)
        if loc:
            self.location_clicked.emit(*loc)
