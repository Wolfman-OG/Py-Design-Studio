"""The signed-in GitHub account: token, username, sign in / out."""
from PySide6.QtCore import QObject, Signal

from pycode.git import credentials
from pycode.git.github_api import GitHub


class GitHubAccount(QObject):
    changed = Signal()            # signed in / out

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._token = credentials.load_token()
        self.api = GitHub(settings, lambda: self._token, self)

    @property
    def token(self) -> str:
        return self._token

    @property
    def signed_in(self) -> bool:
        return bool(self._token)

    @property
    def username(self) -> str:
        return self.settings.get("github.username", "") if self._token else ""

    def git_env(self) -> dict:
        return credentials.git_env(self._token)

    def finish_sign_in(self, token: str, user: dict, allow_file: bool = False) -> str:
        """Store the token and remember the user. Returns where the token was stored."""
        where = credentials.save_token(token, allow_file=allow_file)
        self._token = token
        self.settings.set("github.username", user.get("login", ""))
        self.settings.set("github.name", user.get("name") or "")
        self.settings.set("github.user_id", user.get("id", 0))
        self.settings.set("github.token_storage", where)
        self.changed.emit()
        return where

    def sign_out(self):
        credentials.delete_token()
        self._token = ""
        self.settings.set("github.username", "")
        self.changed.emit()

    def noreply_email(self) -> str:
        uid, login = self.settings.get("github.user_id", 0), self.settings.get("github.username", "")
        return f"{uid}+{login}@users.noreply.github.com" if uid and login else ""
