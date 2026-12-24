"""Git → Publish to GitHub…: create a new GitHub repository for the open folder and push it."""
import os
import re

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout)


class PublishDialog(QDialog):
    def __init__(self, folder: str, username: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Publish to GitHub")
        self.resize(520, 260)
        default = re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.basename(folder)).strip("-") or "my-project"
        self.name = QLineEdit(default)
        self.description = QLineEdit()
        self.description.setPlaceholderText("(optional)")
        self.private = QCheckBox("Private repository (only you and people you invite can see it)")
        self.private.setChecked(True)
        self.note = QLabel(f"Creates github.com/{username}/<name>, makes a first commit if needed, and pushes "
                           "this folder to it. Files listed in .gitignore are not uploaded.")
        self.note.setWordWrap(True)
        self.note.setObjectName("PhaseNote")
        form = QFormLayout()
        form.addRow("Repository name:", self.name)
        form.addRow("Description:", self.description)
        form.addRow(self.private)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Publish")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.note)
        layout.addStretch()
        layout.addWidget(buttons)

    def _accept(self):
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", self.name.text().strip()):
            self.note.setText("Use only letters, numbers, dots, dashes and underscores in the name.")
            return
        self.accept()

    def values(self) -> tuple[str, str, bool]:
        return self.name.text().strip(), self.description.text().strip(), self.private.isChecked()
