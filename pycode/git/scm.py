"""Source control for the open folder: status, stage, commit, push/pull, branches,
clone, initialise, and publish to a new GitHub repository."""
import os

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal
from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox

from pycode.git.gitcli import Git, RepoStatus, is_github


class SourceControl(QObject):
    status_changed = Signal(object)          # RepoStatus
    branches_changed = Signal(list, list, str)
    busy_changed = Signal(bool, str)
    files_changed_on_disk = Signal()         # pull / discard / switch branch changed files
    git_missing = Signal()

    def __init__(self, window, account, parent=None):
        super().__init__(parent or window)
        self.w = window
        self.account = account
        self.git = Git(env_provider=self._env, parent=self)
        self.git.output.connect(window.output.log)
        self.folder = ""
        self.status = RepoStatus()
        self.local_branches: list[str] = []
        self.remote_branches: list[str] = []
        self._busy = ""
        self._refresh_pending = False
        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(lambda *_: self.refresh_soon())
        self.watcher.directoryChanged.connect(lambda *_: self.refresh_soon())
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.refresh)
        self.available = True
        self.git.run(["--version"], os.path.expanduser("~"), self._version_checked)

    def _env(self) -> dict:
        return self.account.git_env()

    def _version_checked(self, code, out, err):
        self.available = code == 0
        if not self.available:
            self.git_missing.emit()

    # ---- folder / refresh -------------------------------------------------------
    def set_folder(self, folder: str):
        self.folder = folder
        self.refresh()

    def refresh_soon(self, delay_ms: int = 400):
        self._timer.start(delay_ms)

    def refresh(self):
        if not self.folder or not self.available:
            self.status = RepoStatus()
            self.status_changed.emit(self.status)
            return
        if self._refresh_pending:
            return
        self._refresh_pending = True

        def done(st: RepoStatus):
            self._refresh_pending = False
            self.status = st
            self._watch(st)
            self.status_changed.emit(st)
            if st.is_repo:
                self.git.branches(st.root, self._got_branches)

        self.git.status(self.folder, done)

    def _got_branches(self, local, remote, current):
        self.local_branches, self.remote_branches = local, remote
        self.branches_changed.emit(local, remote, current)

    def _watch(self, st: RepoStatus):
        paths = []
        if st.is_repo:
            git_dir = os.path.join(st.root, ".git")
            paths = [p for p in (os.path.join(git_dir, "HEAD"), os.path.join(git_dir, "index")) if os.path.exists(p)]
        current = self.watcher.files() + self.watcher.directories()
        if sorted(current) != sorted(paths):
            if current:
                self.watcher.removePaths(current)
            if paths:
                self.watcher.addPaths(paths)

    # ---- busy helper -------------------------------------------------------------
    def _start(self, text: str) -> bool:
        if self._busy:
            self.w.statusBar().showMessage(f"Please wait: {self._busy}", 3000)
            return False
        self._busy = text
        self.busy_changed.emit(True, text)
        return True

    def _end(self):
        self._busy = ""
        self.busy_changed.emit(False, "")
        self.refresh()

    def _fail(self, title: str, err: str):
        self._end()
        msg = err.strip() or "Git reported an error."
        if "Authentication failed" in msg or "could not read Username" in msg or "403" in msg:
            msg += ("\n\nSign in to GitHub (Git → Sign in to GitHub…) so Py Design Studio can push and pull for you."
                    if not self.account.signed_in else
                    "\n\nYour GitHub sign-in may have expired. Sign out and in again (Git menu).")
        QMessageBox.warning(self.w, title, msg[-1500:])

    @property
    def root(self) -> str:
        return self.status.root or self.folder

    # ---- staging ----------------------------------------------------------------------
    def stage(self, paths: list[str]):
        if paths:
            self.git.run(["add", "--", *paths], self.root, lambda *_: self.refresh())

    def stage_all(self):
        self.git.run(["add", "--all"], self.root, lambda *_: self.refresh())

    def unstage(self, paths: list[str]):
        if not paths:
            return
        args = ["restore", "--staged", "--", *paths] if self.status.has_commits else ["rm", "--cached", "-r", "-q", "--", *paths]
        self.git.run(args, self.root, lambda *_: self.refresh())

    def unstage_all(self):
        self.unstage([c.path for c in self.status.staged])

    def discard(self, changes):
        if not changes:
            return
        names = "\n".join(c.path for c in changes[:15]) + ("\n…" if len(changes) > 15 else "")
        if QMessageBox.question(self.w, "Discard changes",
                                f"Throw away your changes to these files? This can't be undone.\n\n{names}") != QMessageBox.Yes:
            return
        tracked = [c.path for c in changes if c.work != "?" and c.index != "A"]
        untracked = [c.path for c in changes if c.work == "?"]

        def remove_untracked(*_):
            for rel in untracked:
                try:
                    os.remove(os.path.join(self.root, rel))
                except OSError:
                    pass
            self.files_changed_on_disk.emit()
            self.refresh()

        if tracked:
            self.git.run(["restore", "--", *tracked], self.root, remove_untracked, log=True)
        else:
            remove_untracked()

    # ---- identity ------------------------------------------------------------------------
    def ensure_identity(self, then):
        """Make sure git knows your name and email (needed for commits)."""
        def check(code, out, err):
            values = {}
            for line in out.splitlines():           # "user.name Jane Doe"
                key, _, value = line.partition(" ")
                values[key] = value.strip()
            name, email = values.get("user.name", ""), values.get("user.email", "")
            if name and email:
                then()
                return
            if self.account.signed_in and self.account.noreply_email():
                name = name or self.w.settings.get("github.name") or self.account.username
                email = email or self.account.noreply_email()
                self.w.output.log(f"Setting your Git name/email from GitHub: {name} <{email}>")
            else:
                name, ok = QInputDialog.getText(self.w, "Git identity", "Your name (shown on commits):",
                                                QLineEdit.Normal, name or os.environ.get("USER", ""))
                if not ok or not name.strip():
                    return
                email, ok = QInputDialog.getText(self.w, "Git identity", "Your email (shown on commits):",
                                                 QLineEdit.Normal, email)
                if not ok or not email.strip():
                    return
            self.git.run(["config", "--global", "user.name", name.strip()], self.root,
                         lambda *_: self.git.run(["config", "--global", "user.email", email.strip()], self.root,
                                                 lambda *_: then()))

        self.git.run(["config", "--get-regexp", r"^user\.(name|email)$"], self.root, check)

    # ---- commit / push / pull ------------------------------------------------------------
    def commit(self, message: str, push: bool = False, stage_everything: bool = False, then=None):
        if not message.strip():
            QMessageBox.information(self.w, "Commit", "Type a commit message first (what did you change?).")
            return
        if not self.status.staged and not stage_everything:
            if not self.status.unstaged:
                QMessageBox.information(self.w, "Commit", "There are no changes to commit.")
                return
            answer = QMessageBox.question(self.w, "Commit",
                                          "No changes are staged. Stage all your changes and commit them?")
            if answer != QMessageBox.Yes:
                return
            stage_everything = True

        def do_commit():
            if not self._start("Committing…"):
                return

            def committed(code, out, err):
                if code != 0:
                    self._fail("Commit failed", err or out)
                    return
                self._end()
                if then:
                    then()
                if push:
                    QTimer.singleShot(200, self.push)

            if stage_everything:
                self.git.run(["add", "--all"], self.root,
                             lambda *_: self.git.run(["commit", "-m", message], self.root, committed, log=True))
            else:
                self.git.run(["commit", "-m", message], self.root, committed, log=True)

        self.ensure_identity(do_commit)

    def push(self):
        st = self.status
        if not st.is_repo:
            return
        if not st.remote_url:
            if QMessageBox.question(self.w, "Push", "This repository isn't connected to GitHub yet. Publish it now?") == QMessageBox.Yes:
                self.w.publish_to_github()
            return
        if not self._start("Pushing…"):
            return
        args = ["push", "--progress"] if st.upstream else ["push", "--progress", "-u", "origin", st.branch or "HEAD"]
        self.git.run(args, self.root, lambda code, out, err: self._end() if code == 0 else self._fail("Push failed", err),
                     log=True)

    def pull(self, then=None):
        if not self.status.is_repo or not self.status.remote_url:
            QMessageBox.information(self.w, "Pull", "This repository has no GitHub remote to pull from.")
            return
        if not self._start("Pulling…"):
            return

        def done(code, out, err):
            if code != 0:
                if "divergent" in err or "Need to specify how to reconcile" in err:
                    err += "\n\nYour branch and GitHub's both have new commits. Open the terminal and run\n" \
                           "    git pull --rebase\nor\n    git pull --no-rebase\nto combine them."
                self._fail("Pull failed", err)
                return
            self._end()
            self.files_changed_on_disk.emit()
            if then:
                then()

        args = ["pull", "--progress"] if self.status.upstream else ["pull", "--progress", "origin", self.status.branch or "HEAD"]
        self.git.run(args, self.root, done, log=True)

    def sync(self):
        """Pull, then push."""
        if not self.status.upstream and self.status.remote_url:
            self.push()
            return
        self.pull(then=lambda: QTimer.singleShot(200, self.push))

    def fetch(self):
        if self.status.remote_url:
            self.git.run(["fetch", "--prune"], self.root, lambda *_: self.refresh())

    # ---- branches -------------------------------------------------------------------------
    def switch_branch(self, name: str):
        if self.w.editor.dirty_docs():
            QMessageBox.information(self.w, "Switch branch", "Save your open files first.")
            return
        if not self._start(f"Switching to {name}…"):
            return

        def done(code, out, err):
            if code != 0:
                self._fail("Switch branch failed", err)
                return
            self._end()
            self.files_changed_on_disk.emit()

        self.git.run(["switch", name], self.root, done, log=True)

    def create_branch(self, name: str = ""):
        if not name:
            name, ok = QInputDialog.getText(self.w, "Create branch", "New branch name:")
            if not ok:
                return
        name = name.strip().replace(" ", "-")
        if not name:
            return
        if not self._start(f"Creating branch {name}…"):
            return
        self.git.run(["switch", "-c", name], self.root,
                     lambda code, out, err: self._end() if code == 0 else self._fail("Create branch failed", err), log=True)

    # ---- repositories -----------------------------------------------------------------------
    def init(self, then=None):
        if not self.folder:
            return
        def done(code, out, err):
            if code != 0:
                QMessageBox.warning(self.w, "Initialize Repository", err)
                return
            self.w.output.log(f"Created a Git repository in {self.folder}")
            self.refresh()
            if then:
                then()
        self.git.run(["init", "-b", "main"], self.folder, done, log=True)

    def clone(self, url: str, parent_dir: str, then):
        """git clone url into parent_dir/<repo-name>. then(path_or_empty)."""
        name = url.rstrip("/").split("/")[-1]
        name = name[:-4] if name.endswith(".git") else name
        target = os.path.join(parent_dir, name)
        if os.path.exists(target) and os.listdir(target):
            QMessageBox.warning(self.w, "Clone", f"{target} already exists and isn't empty.")
            then("")
            return
        if not self._start(f"Cloning {name}…"):
            then("")
            return
        self.w.show_panel_tab("output")
        self.w.output.header(f"▶ Clone {url}")

        def done(code, out, err):
            if code != 0:
                self._fail("Clone failed", err)
                then("")
                return
            self._end()
            self.w.output.result(f"✔ Cloned into {target}", True)
            then(target)

        self.git.run(["clone", "--progress", url, target], parent_dir, done, log=True)

    def publish(self, repo: dict, then=None):
        """Connect the folder to a new GitHub repo and push everything."""
        url = repo.get("clone_url", "")
        if not url:
            return

        def ensure_repo():
            if not self.status.is_repo:
                self.init(then=lambda: QTimer.singleShot(300, ensure_commit))
            else:
                ensure_commit()

        def ensure_commit():
            def check(code, out, err):
                if code == 0:
                    add_remote()
                else:
                    self.ensure_identity(lambda: self.git.run(
                        ["add", "--all"], self.root,
                        lambda *_: self.git.run(["commit", "-m", "Initial commit"], self.root,
                                                lambda c, o, e: add_remote() if c == 0 else
                                                QMessageBox.warning(self.w, "Publish", e or o), log=True)))
            self.git.run(["rev-parse", "--verify", "HEAD"], self.root, check)

        def add_remote():
            def set_url(code, out, err):
                op = ["remote", "set-url", "origin", url] if code == 0 else ["remote", "add", "origin", url]
                self.git.run(op, self.root, lambda *_: push(), log=True)
            self.git.run(["remote", "get-url", "origin"], self.root, set_url)

        def push():
            if not self._start("Publishing to GitHub…"):
                return

            def done(code, out, err):
                if code != 0:
                    self._fail("Publish failed", err)
                    return
                self._end()
                self.w.output.result(f"✔ Published to {repo.get('html_url', url)}", True)
                if then:
                    then()

            self.git.run(["push", "--progress", "-u", "origin", "HEAD"], self.root, done, log=True)

        ensure_repo()

    def has_github_remote(self) -> bool:
        return is_github(self.status.remote_url)
