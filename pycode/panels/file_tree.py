"""Explorer sidebar: shows the open folder as a tree, with a right-click menu."""
import os

from PySide6.QtCore import QDir, QFile, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QFileSystemModel, QInputDialog, QLabel,
                               QMenu, QMessageBox, QPushButton, QStackedWidget, QTreeView,
                               QVBoxLayout, QWidget)


class FileTree(QWidget):
    file_activated = Signal(str)
    form_action = Signal(str, str)          # Phase 12: ("designer" | "text" | "connect", form path)
    open_folder_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.root = ""

        self.title = QLabel("EXPLORER")
        self.title.setObjectName("SidebarTitle")

        self.model = QFileSystemModel(self)
        self.model.setFilter(QDir.AllEntries | QDir.NoDotAndDotDot | QDir.Hidden)
        self.model.setReadOnly(False)  # allows rename by F2 / double-slow-click

        self.view = QTreeView()
        self.view.setModel(self.model)
        self.view.setHeaderHidden(True)
        for col in (1, 2, 3):
            self.view.hideColumn(col)
        self.view.setAnimated(True)
        self.view.setIndentation(14)
        self.view.setEditTriggers(QAbstractItemView.EditKeyPressed)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._context_menu)
        self.view.activated.connect(self._on_activated)
        self.view.doubleClicked.connect(self._on_activated)

        empty = QWidget()
        el = QVBoxLayout(empty)
        note = QLabel("You have not opened a folder yet.")
        note.setWordWrap(True)
        btn = QPushButton("Open Folder")
        btn.clicked.connect(self.open_folder_requested)
        el.addWidget(note)
        el.addWidget(btn)
        el.addStretch()

        self.stack = QStackedWidget()
        self.stack.addWidget(empty)
        self.stack.addWidget(self.view)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.title)
        layout.addWidget(self.stack)

    def set_root(self, folder: str):
        self.root = folder
        if folder:
            index = self.model.setRootPath(folder)
            self.view.setRootIndex(index)
            self.title.setText("EXPLORER — " + os.path.basename(folder).upper())
            self.stack.setCurrentIndex(1)
        else:
            self.title.setText("EXPLORER")
            self.stack.setCurrentIndex(0)

    def _on_activated(self, index):
        path = self.model.filePath(index)
        if os.path.isfile(path):
            self.file_activated.emit(path)

    def _target_dir(self, index) -> str:
        if not index.isValid():
            return self.root
        path = self.model.filePath(index)
        return path if os.path.isdir(path) else os.path.dirname(path)

    def _context_menu(self, pos):
        if not self.root:
            return
        index = self.view.indexAt(pos)
        path = self.model.filePath(index) if index.isValid() else self.root
        menu = QMenu(self)
        menu.addAction("New File…", lambda: self._new_file(self._target_dir(index)))
        menu.addAction("New Folder…", lambda: self._new_folder(self._target_dir(index)))
        from pycode.designer import forms
        if index.isValid() and forms.is_form(path):
            menu.addSeparator()
            menu.addAction("Open in Py Design Studio Designer", lambda: self.form_action.emit("builtin", path))
            if not path.lower().endswith(".axaml"):
                menu.addAction("Open in External Designer", lambda: self.form_action.emit("designer", path))
            menu.addAction("Open as Text", lambda: self.form_action.emit("text", path))
            menu.addAction("Connect Widgets to Code…", lambda: self.form_action.emit("connect", path))
        if index.isValid():
            menu.addSeparator()
            menu.addAction("Rename", lambda: self.view.edit(index))
            menu.addAction("Move to Trash", lambda: self._trash(path))
        menu.addSeparator()
        menu.addAction("Copy Path", lambda: QGuiApplication.clipboard().setText(path))
        menu.exec(self.view.viewport().mapToGlobal(pos))

    def _ask_name(self, title: str) -> str:
        name, ok = QInputDialog.getText(self, title, "Name:")
        name = name.strip()
        if not ok or not name:
            return ""
        if any(ch in name for ch in '\\/:*?"<>|'):
            QMessageBox.warning(self, title, "That name contains characters that aren't allowed in file names.")
            return ""
        return name

    def _new_file(self, folder: str):
        name = self._ask_name("New File")
        if not name:
            return
        target = os.path.join(folder, name)
        if os.path.exists(target):
            QMessageBox.warning(self, "New File", f"{name} already exists.")
            return
        try:
            open(target, "x", encoding="utf-8").close()
        except OSError as exc:
            QMessageBox.critical(self, "New File", str(exc))
            return
        self.file_activated.emit(target)

    def _new_folder(self, folder: str):
        name = self._ask_name("New Folder")
        if name:
            try:
                os.makedirs(os.path.join(folder, name), exist_ok=False)
            except OSError as exc:
                QMessageBox.critical(self, "New Folder", str(exc))

    def _trash(self, path: str):
        name = os.path.basename(path)
        if QMessageBox.question(self, "Move to Trash", f"Move '{name}' to the trash?") != QMessageBox.Yes:
            return
        if not QFile.moveToTrash(path):
            QMessageBox.warning(self, "Move to Trash", f"Could not move '{name}' to the trash.")
