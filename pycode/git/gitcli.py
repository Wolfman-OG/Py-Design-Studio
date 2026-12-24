"""Runs git commands in the background and parses their results.

All work goes through the git command-line program, so Py Design Studio behaves exactly
like git in a terminal and respects your existing git settings.
"""
import os
import re
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal


@dataclass
class FileChange:
    path: str               # relative to the repo root
    index: str              # status in the staging area: M A D R C U or "."
    work: str               # status in the working folder: M D ? U or "."
    orig_path: str = ""     # for renames

    @property
    def staged(self) -> bool:
        return self.index not in (".", "?")

    @property
    def unstaged(self) -> bool:
        return self.work != "."

    @property
    def conflicted(self) -> bool:
        return "U" in (self.index, self.work) or (self.index, self.work) in (("A", "A"), ("D", "D"))


@dataclass
class RepoStatus:
    is_repo: bool = False
    root: str = ""
    branch: str = ""
    upstream: str = ""
    ahead: int = 0
    behind: int = 0
    has_commits: bool = False
    changes: list[FileChange] = field(default_factory=list)
    remote_url: str = ""

    @property
    def staged(self):
        return [c for c in self.changes if c.staged and not c.conflicted]

    @property
    def unstaged(self):
        return [c for c in self.changes if c.unstaged and not c.conflicted]

    @property
    def conflicts(self):
        return [c for c in self.changes if c.conflicted]


def parse_status(text: str) -> RepoStatus:
    """Parse `git status --porcelain=v2 --branch -z`."""
    st = RepoStatus(is_repo=True)
    entries = text.split("\0")
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if not entry:
            continue
        if entry.startswith("# branch.head "):
            head = entry[len("# branch.head "):]
            st.branch = "" if head == "(detached)" else head
        elif entry.startswith("# branch.oid "):
            st.has_commits = entry[len("# branch.oid "):] != "(initial)"
        elif entry.startswith("# branch.upstream "):
            st.upstream = entry[len("# branch.upstream "):]
        elif entry.startswith("# branch.ab "):
            parts = entry.split()
            st.ahead = int(parts[2].lstrip("+"))
            st.behind = int(parts[3].lstrip("-"))
        elif entry.startswith("1 "):
            parts = entry.split(" ", 8)
            xy = parts[1]
            st.changes.append(FileChange(parts[8], xy[0], xy[1]))
        elif entry.startswith("2 "):
            parts = entry.split(" ", 9)
            xy = parts[1]
            orig = entries[i] if i < len(entries) else ""
            i += 1
            st.changes.append(FileChange(parts[9], xy[0], xy[1], orig))
        elif entry.startswith("u "):
            parts = entry.split(" ", 10)
            st.changes.append(FileChange(parts[10], "U", "U"))
        elif entry.startswith("? "):
            st.changes.append(FileChange(entry[2:], "?", "?"))
    return st


class Git(QObject):
    """Queue of git commands for one repository folder."""
    output = Signal(str)          # lines for the Output panel (commands that change things)

    def __init__(self, env_provider=None, parent=None):
        super().__init__(parent)
        self.env_provider = env_provider    # returns extra env (askpass token)
        self._running: list[QProcess] = []

    def run(self, args: list[str], cwd: str, callback=None, log: bool = False, timeout_ms: int = 0,
            stdin: bytes | None = None):
        """Run `git <args>` in cwd. callback(code, stdout, stderr)."""
        proc = QProcess(self)
        proc.setWorkingDirectory(cwd)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("GIT_TERMINAL_PROMPT", "0")
        env.insert("LC_ALL", "C")              # stable messages we can parse
        env.insert("GIT_OPTIONAL_LOCKS", "0")  # status refreshes don't block your own git commands
        for key, value in (self.env_provider() if self.env_provider else {}).items():
            env.insert(key, value)
        proc.setProcessEnvironment(env)
        out, err = bytearray(), bytearray()
        proc.readyReadStandardOutput.connect(lambda: out.extend(bytes(proc.readAllStandardOutput())))
        proc.readyReadStandardError.connect(lambda: self._stderr(proc, err, log))
        if log:
            self.output.emit("$ git " + " ".join(a if " " not in a else f'"{a}"' for a in args))
        state = {"done": False}

        def finish(code, _status=None):
            if state["done"]:
                return
            state["done"] = True
            out.extend(bytes(proc.readAllStandardOutput()))
            if proc in self._running:
                self._running.remove(proc)
            stdout = out.decode(errors="replace")
            stderr = err.decode(errors="replace")
            if log and stdout.strip() and code == 0 and args[0] not in ("status", "diff", "show"):
                for line in stdout.strip().splitlines()[-20:]:
                    self.output.emit("  " + line)
            if callback:
                callback(code, stdout, stderr)
            proc.deleteLater()

        proc.finished.connect(finish)
        proc.errorOccurred.connect(lambda e: e == QProcess.FailedToStart and finish(-1))
        if timeout_ms:
            QTimer.singleShot(timeout_ms, lambda: not state["done"] and proc.kill())
        self._running.append(proc)
        proc.start("git", args)
        if stdin is not None:
            proc.write(stdin)
            proc.closeWriteChannel()
        return proc

    def _stderr(self, proc, buffer, log):
        chunk = bytes(proc.readAllStandardError())
        buffer.extend(chunk)
        if log:
            for line in chunk.decode(errors="replace").replace("\r", "\n").splitlines():
                if line.strip():
                    self.output.emit("  " + line)

    # ---- higher-level helpers -------------------------------------------------
    def status(self, folder: str, callback):
        """callback(RepoStatus). Not a repo → RepoStatus(is_repo=False)."""
        def got_root(code, out, err):
            if code != 0:
                callback(RepoStatus(is_repo=False))
                return
            root = os.path.normpath(out.strip())

            def got_status(code2, out2, err2):
                st = parse_status(out2) if code2 == 0 else RepoStatus(is_repo=True)
                st.root = root

                def got_remote(code3, out3, err3):
                    st.remote_url = out3.strip() if code3 == 0 else ""
                    callback(st)

                # the address as configured (not rewritten by url.*.insteadOf), so owner/repo can be read
                self.run(["config", "--get", "remote.origin.url"], root, got_remote)

            self.run(["status", "--porcelain=v2", "--branch", "-z", "--untracked-files=all"], root, got_status)

        self.run(["rev-parse", "--show-toplevel"], folder, got_root)

    def branches(self, root: str, callback):
        """callback(local: list[str], remote: list[str], current: str)"""
        def done(code, out, err):
            local, remote, current = [], [], ""
            for line in out.splitlines():
                head, _, name = line.partition(" ")
                if name.startswith("refs/heads/"):
                    short = name[len("refs/heads/"):]
                    local.append(short)
                    if head == "*":
                        current = short
                elif name.startswith("refs/remotes/") and not name.endswith("/HEAD"):
                    remote.append(name[len("refs/remotes/"):])
            callback(local, remote, current)

        self.run(["for-each-ref", "--format=%(HEAD) %(refname)", "refs/heads", "refs/remotes"], root, done)

    def show_file(self, root: str, rev_path: str, callback):
        """Contents of e.g. 'HEAD:src/main.py' (or ':src/main.py' for the staged copy). '' if missing."""
        self.run(["show", rev_path], root, lambda code, out, err: callback(out if code == 0 else ""))

    def busy(self) -> bool:
        return bool(self._running)


def is_github(url: str) -> bool:
    return "github.com" in (url or "").lower()


def https_url(url: str) -> str:
    """git@github.com:user/repo.git → https://github.com/user/repo.git"""
    if url.startswith("git@github.com:"):
        return "https://github.com/" + url[len("git@github.com:"):]
    return url


def parse_github(url: str) -> tuple[str, str] | None:
    """('owner', 'repo') from an https or ssh GitHub remote address."""
    m = re.search(r"github\.com[:/]+([^/]+)/([^/]+?)(?:\.git)?/?$", url or "")
    return (m.group(1), m.group(2)) if m else None


def web_url(url: str) -> str:
    url = https_url(url)
    return url[:-4] if url.endswith(".git") else url
