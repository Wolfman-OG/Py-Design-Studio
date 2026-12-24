"""File → New Project: pick a language and template, name the project, choose a folder."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout)

from pycode import __phase__, languages


class NewProjectDialog(QDialog):
    def __init__(self, default_location: str, preselect: str | None = None, manager=None, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("New Project")
        self.resize(560, 420)

        self.lang_list = QListWidget()
        for lang in languages.LANGUAGES:
            item = QListWidgetItem(lang.name)
            item.setData(Qt.UserRole, lang.id)
            self.lang_list.addItem(item)
        start_row = next((i for i, lang in enumerate(languages.LANGUAGES) if lang.id == preselect), 0)
        self.lang_list.setCurrentRow(start_row)
        self.lang_list.currentRowChanged.connect(self._update_info)

        self.template = QComboBox()
        self.template.addItem("Console App")
        self.template.addItem("Desktop GUI App — code only")
        self.template.addItem("Web App")
        self.template.addItem("Desktop GUI App — visual designer")
        self.template.currentIndexChanged.connect(self._update_info)

        self.name = QLineEdit("MyProject")
        self.location = QLineEdit(default_location)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        loc_row = QHBoxLayout()
        loc_row.addWidget(self.location, 1)
        loc_row.addWidget(browse)

        self.info = QLabel()
        self.info.setObjectName("PhaseNote")
        self.info.setWordWrap(True)
        self.ext_status = QLabel()
        self.ext_status.setWordWrap(True)
        self.ext_install = QPushButton("Install Extension")
        self.ext_install.clicked.connect(self._install_extension)
        if manager:
            manager.changed.connect(self._update_info)
            manager.install_finished.connect(lambda *_: self._update_info())

        form = QFormLayout()
        form.addRow("Template:", self.template)
        form.addRow("Project name:", self.name)
        form.addRow("Location:", loc_row)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Create")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        right = QVBoxLayout()
        right.addLayout(form)
        right.addWidget(self.info)
        ext_row = QHBoxLayout()
        ext_row.addWidget(self.ext_status, 1)
        ext_row.addWidget(self.ext_install)
        right.addLayout(ext_row)
        right.addStretch()
        body = QHBoxLayout()
        body.addWidget(self.lang_list, 1)
        body.addLayout(right, 2)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Language:"))
        layout.addLayout(body)
        layout.addWidget(buttons)
        self._update_info()

    def _update_info(self, *_):
        lang = self.language()
        model = self.template.model()
        model.item(1).setEnabled(bool(lang.gui_files))
        model.item(1).setText("Desktop GUI App — code only" if lang.gui_files
                              else "Desktop GUI App — code only (not available)")
        model.item(2).setEnabled(bool(lang.web_files))
        model.item(2).setText("Web App" if lang.web_files else "Web App (not available)")
        from pycode.designer.templates import TEMPLATES
        designer = TEMPLATES.get(lang.id)
        model.item(3).setEnabled(bool(designer))
        model.item(3).setText("Desktop GUI App — visual designer" if designer
                              else "Desktop GUI App — visual designer (not available)")
        index = self.template.currentIndex()
        if (index == 1 and not lang.gui_files) or (index == 2 and not lang.web_files) or (index == 3 and not designer):
            self.template.setCurrentIndex(0)
        index = self.template.currentIndex()
        chosen = lang.gui_files if index == 1 else lang.web_files if index == 2 else \
            designer[0] if index == 3 else lang.files
        files = ", ".join(f.replace("{ident}", "<name>") for f in chosen)
        when = ("Build & Run: ready (F5)." if lang.extension_phase <= __phase__
                else f"Build & Run for {lang.name} arrives in Phase {lang.extension_phase}.")
        note = lang.gui_note if index == 1 else lang.web_note if index == 2 else designer[1] if index == 3 else ""
        extra = f"\n\n{note}" if note else ""
        self.info.setText(f"Creates: {files}, README.md, .gitignore\n\n{when}{extra}")
        ext_id = self.manager.extension_for_language(lang.id) if self.manager else None
        if not ext_id:
            self.ext_status.setText("")
            self.ext_install.hide()
            return
        name = self.manager.names([ext_id])
        queued = ext_id == self.manager._current or ext_id in [i for i, _ in self.manager._queue]
        if self.manager.is_installed(ext_id):
            self.ext_status.setText(f"✓ {name} extension installed")
            self.ext_install.hide()
        else:
            self.ext_status.setText(f"{name} extension: {'installing…' if queued else 'not installed'}")
            self.ext_install.setVisible(not queued)

    def _install_extension(self):
        ext_id = self.manager.extension_for_language(self.language().id)
        if ext_id:
            self.manager.install([ext_id])
            self._update_info()

    def _browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Project location", self.location.text())
        if folder:
            self.location.setText(folder)

    def _accept(self):
        name = self.name.text().strip()
        if not name or any(ch in name for ch in '\\/:*?"<>|'):
            self.info.setText("Please enter a project name without \\ / : * ? \" < > |")
            return
        if not os.path.isdir(self.location.text()):
            self.info.setText("The location folder doesn't exist.")
            return
        self.accept()

    def language(self) -> languages.Language:
        lang_id = self.lang_list.currentItem().data(Qt.UserRole)
        return languages.by_id(lang_id)

    def values(self) -> tuple[languages.Language, str, str, str]:
        template = {1: "gui", 2: "web", 3: "designer"}.get(self.template.currentIndex(), "console")
        return self.language(), self.name.text().strip(), self.location.text(), template
