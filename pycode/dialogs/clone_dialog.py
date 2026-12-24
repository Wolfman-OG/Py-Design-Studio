"""Git → Clone Repository…: from a URL or from your GitHub repositories."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout)


class CloneDialog(QDialog):
    def __init__(self, account, default_folder: str, parent=None):
        super().__init__(parent)
        self.account = account
        self.setWindowTitle("Clone Repository")
        self.resize(640, 520)

        self.url = QLineEdit()
        self.url.setPlaceholderText("https://github.com/user/repo.git")
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter your repositories")
        self.filter.textChanged.connect(self._apply_filter)
        self.repos = QListWidget()
        self.repos.currentItemChanged.connect(self._picked)
        self.repos.itemDoubleClicked.connect(lambda *_: self._accept())
        self.note = QLabel()
        self.note.setObjectName("PhaseNote")
        self.note.setWordWrap(True)

        self.folder = QLineEdit(default_folder)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        frow = QHBoxLayout()
        frow.addWidget(self.folder, 1)
        frow.addWidget(browse)

        form = QFormLayout()
        form.addRow("Repository URL:", self.url)
        form.addRow("Clone into:", frow)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Clone")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(QLabel("Or pick one of your GitHub repositories:"))
        layout.addWidget(self.filter)
        layout.addWidget(self.repos, 1)
        layout.addWidget(self.note)
        layout.addWidget(buttons)

        if account.signed_in:
            self.note.setText("Loading your repositories…")
            account.api.list_repos(self._got_repos)
        else:
            self.note.setText("Sign in to GitHub (Git menu) to see your repositories here. "
                              "Public repositories can be cloned by URL without signing in.")

    def _got_repos(self, repos, error):
        if error:
            self.note.setText(f"Couldn't load your repositories: {error}")
            return
        for repo in repos:
            lock = "🔒 " if repo.get("private") else ""
            item = QListWidgetItem(f"{lock}{repo.get('full_name')}   {repo.get('description') or ''}")
            item.setData(Qt.UserRole, repo.get("clone_url"))
            self.repos.addItem(item)
        self.note.setText(f"{len(repos)} repositories.")

    def _apply_filter(self, text):
        for i in range(self.repos.count()):
            item = self.repos.item(i)
            item.setHidden(text.lower() not in item.text().lower())

    def _picked(self, item, _prev=None):
        if item:
            self.url.setText(item.data(Qt.UserRole))

    def _browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Clone into", self.folder.text())
        if folder:
            self.folder.setText(folder)

    def _accept(self):
        if not self.url.text().strip():
            self.note.setText("Enter a repository URL or pick one from the list.")
            return
        if not os.path.isdir(self.folder.text()):
            self.note.setText("Choose an existing folder to clone into.")
            return
        self.accept()

    def values(self) -> tuple[str, str]:
        return self.url.text().strip(), self.folder.text()
