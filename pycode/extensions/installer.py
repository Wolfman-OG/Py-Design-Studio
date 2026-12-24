"""Runs the install steps for one extension's toolchain, and keeps the installation record.

Command steps (apt, dnf, winget, brew, script) run through QProcess, with output streamed to the Output
panel. Portable steps download an archive, check its SHA-256, and unpack it into the app's own
toolchains folder (no admin rights needed).

With a journal (see journal.py), every step is written down before it runs and its changes afterwards:
for package steps, the packages that weren't on the computer before (checked before and after the step,
also when it fails part-way); for every step, new folders in the app's toolchains/tools folders.

The same runner also carries out undo steps (apt_remove, winget_uninstall, …, remove_paths).
"""
import hashlib
import os
import shutil
import tarfile
import tempfile
import zipfile

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from pycode.extensions.manifest import installed_from_check, package_check, step_argv, undo_for


class InstallJob(QObject):
    log = Signal(str)
    finished = Signal(bool, str)        # ok, message

    def __init__(self, ext_id: str, steps: list[dict], toolchain_dir: str, extra_paths: list[str], parent=None,
                 journal=None, record: dict | None = None, watch_dirs: list[str] | None = None,
                 allowed_roots: list[str] | None = None):
        super().__init__(parent)
        self.ext_id = ext_id
        self.steps = list(steps)
        self.toolchain_dir = toolchain_dir
        self.extra_paths = extra_paths
        self.portable_bin = ""          # set when a portable toolchain was unpacked
        self.journal = journal
        self.record = record
        self.watch_dirs = [d for d in (watch_dirs or [toolchain_dir]) if d]
        self.allowed_roots = [os.path.realpath(r) for r in (allowed_roots or self.watch_dirs)]
        self.cancelled = False
        self._index = -1                # index of the current step in the record
        self._step: dict | None = None
        self._before_pkgs: set[str] = set()
        self._before_dirs: dict[str, set[str]] = {}
        self._proc = None
        self._check = None
        self._net = None
        self._reply = None
        self._tmp = None

    def start(self):
        self._next()

    def cancel(self):
        self.cancelled = True
        if self._proc and self._proc.state() != QProcess.NotRunning:
            self._proc.kill()
        if self._reply:
            self._reply.abort()

    # ---- record helpers ---------------------------------------------------------------------
    def _snapshot(self) -> dict[str, set[str]]:
        snap = {}
        for d in self.watch_dirs:
            try:
                snap[d] = set(os.listdir(d))
            except OSError:
                snap[d] = set()
        return snap

    def _new_paths(self) -> list[str]:
        after = self._snapshot()
        out = []
        for d, names in after.items():
            out += [os.path.join(d, n) for n in sorted(names - self._before_dirs.get(d, set()))]
        return out

    def _record_result(self, ok: bool, added: set[str], message: str = ""):
        """Write the current step's outcome (and what it changed) into the record."""
        if not (self.journal and self.record is not None and self._step is not None):
            return
        undo, changes = undo_for(self._step, added)
        new_paths = self._new_paths()
        if new_paths:
            undo.append({"kind": "remove_paths", "paths": new_paths})
            changes.append("Created: " + ", ".join(new_paths))
        replaced = self._step.get("_replaced")
        if replaced:
            changes.append(f"Replaced the previous copy in {replaced} (an undo removes it; reinstall to restore it)")
        if ok:
            self.journal.step_done(self.record, self._index, changes, undo)
        else:
            self.journal.step_failed(self.record, self._index, message, changes, undo)

    def _fail(self, message: str, added: set[str] = frozenset()):
        self._record_result(False, set(added), message)
        self.finished.emit(False, "cancelled" if self.cancelled else message)

    # ---- step runner -------------------------------------------------------------------------
    def _next(self):
        if self.cancelled:
            self.finished.emit(False, "cancelled")
            return
        if not self.steps:
            self.finished.emit(True, "installed")
            return
        step = self.steps.pop(0)
        self._step = step
        self._index += 1
        self._before_dirs = self._snapshot()
        self._before_pkgs = set()
        if self.journal and self.record is not None:
            self.journal.step_running(self.record, self._index)
        if step["kind"] == "remove_paths":
            self._remove_paths(step)
            return
        if step["kind"] == "portable":
            if self.journal and self.record is not None:
                self.journal.step_before(self.record, self._index, step, set(), self._before_dirs)
            self._download(step)
            return
        check = package_check(step) if self.journal else None
        if check:
            self._run_check(check, lambda installed, s=step: self._start_command(s, installed))
        else:
            self._start_command(step, set())

    def _run_check(self, argv: list[str], callback):
        """Run a package check; callback(set of installed packages). A failed check counts as 'none'."""
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        self._check = proc
        step = self._step

        def done(code=0, _status=None):
            if self._check is not proc:
                return
            self._check = None
            out = bytes(proc.readAll()).decode(errors="replace")
            proc.deleteLater()
            callback(installed_from_check(step, code, out))

        proc.finished.connect(done)
        proc.errorOccurred.connect(lambda e: e == QProcess.FailedToStart and done(1))
        proc.start(argv[0], argv[1:])

    def _start_command(self, step: dict, installed_before: set[str]):
        self._before_pkgs = installed_before
        if self.journal and self.record is not None:
            self.journal.step_before(self.record, self._index, step, installed_before, self._before_dirs)
        argv, description = step_argv(step)
        if argv is None:
            self._fail(f"Administrator rights are needed. Run this in a terminal, then click Repair:\n    {description}")
            return
        self.log.emit(f"$ {description}")
        self._proc = QProcess(self)
        self._proc.setProcessChannelMode(QProcess.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        if self.extra_paths:
            env.insert("PATH", os.pathsep.join(self.extra_paths + [env.value("PATH")]))
        self._proc.setProcessEnvironment(env)
        self._proc.readyReadStandardOutput.connect(self._read)
        self._proc.finished.connect(lambda code, status, d=description: self._step_done(code, status, d))
        self._proc.errorOccurred.connect(self._error)
        self._proc.start(argv[0], argv[1:])

    def _read(self):
        text = bytes(self._proc.readAllStandardOutput()).decode(errors="replace")
        for line in text.replace("\r", "\n").splitlines():
            if line.strip():
                self.log.emit("  " + line)

    def _error(self, error):
        if error == QProcess.FailedToStart:
            program = self._proc.program()
            self._proc = None
            self._fail(f"Could not start '{program}'. Is it installed?")

    def _step_done(self, code, status, description):
        if self._proc is None:
            return
        self._proc = None
        ok = status == QProcess.NormalExit and code == 0
        message = ""
        if not ok:
            hint = " (the password prompt may have been cancelled)" if code in (126, 127) else ""
            message = f"'{description}' failed with exit code {code}{hint}"
        check = package_check(self._step) if self.journal else None
        if check:      # what is installed now? (a failed step can still have installed some packages)
            self._run_check(check, lambda now, o=ok, m=message: self._after_step(o, m, now - self._before_pkgs))
        else:
            self._after_step(ok, message, set())

    def _after_step(self, ok: bool, message: str, added: set[str]):
        if not ok:
            self._fail(message, added)
            return
        self._record_result(True, added)
        self._next()

    # ---- undo: delete folders the install created ---------------------------------------------
    def _remove_paths(self, step: dict):
        failed = []
        for path in step.get("paths", []):
            real = os.path.realpath(path)
            if not any(real == root or real.startswith(root + os.sep) for root in self.allowed_roots):
                self.log.emit(f"  Skipped {path} (outside the app's own folders)")
                continue
            if not os.path.lexists(path):
                continue
            self.log.emit(f"$ delete {path}")
            try:
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
            except OSError as exc:
                failed.append(f"{path}: {exc}")
        if failed:
            self._fail("Could not delete: " + "; ".join(failed))
            return
        if self.journal and self.record is not None:
            self.journal.step_done(self.record, self._index, [], [])
        self._next()

    # ---- portable downloads ---------------------------------------------------------------------
    def _download(self, step: dict):
        self.log.emit(f"Downloading {step['url']}")
        self._net = QNetworkAccessManager(self)
        request = QNetworkRequest(QUrl(step["url"]))
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.NoLessSafeRedirectPolicy)
        self._tmp = tempfile.NamedTemporaryFile(delete=False, suffix="." + step.get("archive", "zip"))
        self._reply = self._net.get(request)
        self._reply.readyRead.connect(lambda: self._tmp.write(bytes(self._reply.readAll())))
        self._reply.downloadProgress.connect(self._progress)
        self._reply.finished.connect(lambda s=step: self._downloaded(s))
        self._last_pct = -1

    def _progress(self, received, total):
        if total > 0:
            pct = int(received * 100 / total)
            if pct // 10 != self._last_pct // 10:
                self._last_pct = pct
                self.log.emit(f"  {pct}% of {total / 1048576:.0f} MB")

    def _downloaded(self, step: dict):
        reply, self._reply = self._reply, None
        self._tmp.write(bytes(reply.readAll()))
        self._tmp.close()
        path = self._tmp.name
        try:
            if reply.error() != QNetworkReply.NoError:
                raise RuntimeError(f"download failed: {reply.errorString()}")
            expected = step.get("sha256", "").lower()
            if expected:
                digest = hashlib.sha256()
                with open(path, "rb") as fh:
                    for chunk in iter(lambda: fh.read(1 << 20), b""):
                        digest.update(chunk)
                if digest.hexdigest() != expected:
                    raise RuntimeError("download is corrupted or was changed (SHA-256 mismatch)")
            target = os.path.join(self.toolchain_dir, self.ext_id)
            if os.path.isdir(target):
                step["_replaced"] = target
                self._before_dirs.get(self.toolchain_dir, set()).discard(self.ext_id)   # counts as created
            shutil.rmtree(target, ignore_errors=True)
            os.makedirs(target, exist_ok=True)
            self.log.emit(f"Unpacking into {target}")
            self._extract(path, target, step.get("archive", "zip"))
            self.portable_bin = os.path.join(target, step.get("bin", ""))
        except (RuntimeError, OSError, zipfile.BadZipFile, tarfile.TarError) as exc:
            self._fail(str(exc))
            return
        finally:
            reply.deleteLater()
            try:
                os.unlink(path)
            except OSError:
                pass
        self._record_result(True, set())
        self._next()

    @staticmethod
    def _extract(archive: str, target: str, kind: str):
        real_target = os.path.realpath(target)

        def safe(name: str) -> bool:
            dest = os.path.realpath(os.path.join(target, name))
            return dest == real_target or dest.startswith(real_target + os.sep)

        if kind == "zip":
            with zipfile.ZipFile(archive) as zf:
                for name in zf.namelist():
                    if not safe(name):
                        raise RuntimeError(f"unsafe path in archive: {name}")
                zf.extractall(target)
        else:
            mode = "r:xz" if kind == "tar.xz" else "r:gz"
            with tarfile.open(archive, mode) as tf:
                for member in tf.getmembers():
                    if not safe(member.name) or member.issym() and not safe(os.path.join(os.path.dirname(member.name), member.linkname)):
                        raise RuntimeError(f"unsafe path in archive: {member.name}")
                tf.extractall(target)
