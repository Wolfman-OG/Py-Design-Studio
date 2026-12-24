"""Git → Sign in to GitHub…

Tab 1 (recommended): sign in with your browser using GitHub's device code.
Tab 2: paste a personal access token.
"""
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTabWidget, QVBoxLayout, QWidget)

from pycode.git import credentials

TOKEN_URL = "https://github.com/settings/tokens/new?scopes=repo,workflow,read:user&description=Py Design Studio"
OAUTH_HELP = ("<b>One-time setup:</b> sign-in with the browser needs a GitHub <i>OAuth App</i> Client ID.<br>"
              "1. Open <a href='https://github.com/settings/applications/new'>github.com/settings/applications/new</a><br>"
              "2. Name: <i>Py Design Studio</i> · Homepage URL: <i>https://github.com/Wolfman-OG</i> · "
              "Callback URL: <i>http://127.0.0.1</i><br>"
              "3. Tick <b>Enable Device Flow</b>, click <b>Register application</b><br>"
              "4. Copy the <b>Client ID</b> (not a secret) and paste it below.")


class SignInDialog(QDialog):
    def __init__(self, account, parent=None):
        super().__init__(parent)
        self.account = account
        self.settings = account.settings
        self.setWindowTitle("Sign in to GitHub")
        self.resize(600, 420)
        self._cancelled = False

        self.tabs = QTabWidget()
        self.tabs.addTab(self._browser_tab(), "Sign in with browser")
        self.tabs.addTab(self._token_tab(), "Use a token")

        self.status = QLabel()
        self.status.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.status)
        layout.addWidget(buttons)

    def reject(self):
        self._cancelled = True
        super().reject()

    # ---- browser / device flow ----------------------------------------------------
    def _browser_tab(self) -> QWidget:
        page = QWidget()
        self.help = QLabel(OAUTH_HELP)
        self.help.setWordWrap(True)
        self.help.setOpenExternalLinks(True)
        self.client_id = QLineEdit(self.settings.get("github.client_id", ""))
        self.client_id.setPlaceholderText("OAuth App Client ID, e.g. Ov23li…")
        form = QFormLayout()
        form.addRow("Client ID:", self.client_id)
        self.start_btn = QPushButton("Sign in with GitHub")
        self.start_btn.clicked.connect(self._start)
        self.code_label = QLabel()
        self.code_label.setAlignment(Qt.AlignCenter)
        self.code_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.code_label.setStyleSheet("font-size: 28px; font-weight: bold; letter-spacing: 4px; padding: 10px;")
        self.open_btn = QPushButton("Copy code and open GitHub")
        self.open_btn.hide()
        self.open_btn.clicked.connect(self._open_browser)
        layout = QVBoxLayout(page)
        layout.addWidget(self.help)
        layout.addLayout(form)
        layout.addWidget(self.start_btn)
        layout.addWidget(self.code_label)
        layout.addWidget(self.open_btn)
        layout.addStretch()
        if self.settings.get("github.client_id"):
            self.help.setText("Py Design Studio will show a short code. Enter it on GitHub to finish signing in.")
        return page

    def _start(self):
        cid = self.client_id.text().strip()
        if not cid:
            self.status.setText("Paste the Client ID first (see the steps above), or use the token tab.")
            return
        self.settings.set("github.client_id", cid)
        self.start_btn.setEnabled(False)
        self.status.setText("Asking GitHub for a sign-in code…")
        self.account.api.start_device_flow(cid, self._got_code)

    def _got_code(self, info, error):
        if self._cancelled:
            return
        if not info:
            self.start_btn.setEnabled(True)
            self.status.setText(f"⚠ {error}")
            return
        self._info = info
        self.code_label.setText(info["user_code"])
        self.open_btn.show()
        self.status.setText(f"Enter this code at {info['verification_uri']}. Waiting for you to approve Py Design Studio on GitHub…")
        self._open_browser()
        self.account.api.poll_device_token(self.client_id.text().strip(), info["device_code"],
                                           int(info.get("interval", 5)), self._got_token, lambda: self._cancelled)

    def _open_browser(self):
        QGuiApplication.clipboard().setText(self._info["user_code"])
        QDesktopServices.openUrl(QUrl(self._info["verification_uri"]))

    def _got_token(self, token, error):
        if self._cancelled:
            return
        if not token:
            self.start_btn.setEnabled(True)
            self.code_label.clear()
            self.open_btn.hide()
            self.status.setText(f"⚠ {error}")
            return
        self._finish(token)

    # ---- personal access token ------------------------------------------------------
    def _token_tab(self) -> QWidget:
        page = QWidget()
        info = QLabel(f"Create a token on GitHub with the <b>repo</b>, <b>workflow</b> and <b>read:user</b> scopes, "
                      f"then paste it here.<br><a href='{TOKEN_URL}'>Create a token on GitHub</a>")
        info.setWordWrap(True)
        info.setOpenExternalLinks(True)
        self.token = QLineEdit()
        self.token.setEchoMode(QLineEdit.Password)
        self.token.setPlaceholderText("ghp_… or github_pat_…")
        use = QPushButton("Sign in with token")
        use.clicked.connect(lambda: self._finish(self.token.text().strip()))
        row = QHBoxLayout()
        row.addWidget(self.token, 1)
        row.addWidget(use)
        layout = QVBoxLayout(page)
        layout.addWidget(info)
        layout.addLayout(row)
        layout.addStretch()
        return page

    # ---- finishing -------------------------------------------------------------------
    def _finish(self, token: str):
        if not token:
            self.status.setText("Paste a token first.")
            return
        self.status.setText("Checking with GitHub…")

        def got_user(user, error):
            if self._cancelled:
                return
            if not user:
                self.status.setText(f"⚠ {error or 'GitHub did not accept that token.'}")
                return
            try:
                where = self.account.finish_sign_in(token, user)
            except RuntimeError:
                answer = QMessageBox.question(
                    self, "No keychain",
                    "This computer has no system keychain available, so Py Design Studio can't store your GitHub token "
                    "there.\n\nStore it in a private file in your Py Design Studio folder instead (readable only by you)?")
                if answer != QMessageBox.Yes:
                    self.status.setText("Not signed in: the token wasn't stored.")
                    return
                where = self.account.finish_sign_in(token, user, allow_file=True)
            stored = "the system keychain" if where == "keychain" else "a private file"
            QMessageBox.information(self, "Signed in", f"Signed in to GitHub as {user.get('login')}.\n\n"
                                                       f"Your token is stored in {stored}.")
            self.accept()

        self.account.api.get_user(got_user, token=token)


def keychain_note() -> str:
    return "system keychain" if credentials.keychain_available() else "private file (no keychain found)"
