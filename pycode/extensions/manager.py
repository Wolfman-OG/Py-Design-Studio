"""Extensions Manager: what's installed, installing (with dependencies), uninstalling,
enabling/disabling, updates and toolchain checks.

Files (Linux path shown; Windows/macOS use their usual app-data folders):
    ~/.local/share/Py Design Studio/extensions/state.json           what's installed
    ~/.local/share/Py Design Studio/extensions/<id>/manifest.json   installed copy of each manifest
    ~/.local/share/Py Design Studio/extensions/registry_cache.json  last downloaded index.json
    ~/.local/share/Py Design Studio/extensions/install-history.json  installation record (what each install changed)
    ~/.local/share/Py Design Studio/toolchains/<id>/                portable toolchains
"""
import datetime
import json
import os
import shutil

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QStandardPaths, QTimer, Signal

from pycode.extensions import journal as jr
from pycode.extensions import manifest as mf
from pycode.extensions.installer import InstallJob
from pycode.extensions.registry import Registry

OK = "ok"
NEEDS_SETUP = "needs_setup"


class ExtensionManager(QObject):
    changed = Signal()                       # anything about installed extensions changed
    log = Signal(str)                        # lines for the Output panel
    busy_changed = Signal(bool, str)         # busy?, status text
    install_finished = Signal(str, bool, str)  # id, ok, message
    queue_finished = Signal(list, list)      # installed ids, failed ids
    attention_needed = Signal(str)           # record id: an install stopped and left changes behind
    rollback_finished = Signal(str, bool, str)  # record id, ok, message

    def __init__(self, settings, data_dir: str | None = None, parent=None):
        super().__init__(parent)
        self.settings = settings
        base = data_dir or QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
        self.ext_dir = os.path.join(base, "extensions")
        self.toolchain_dir = os.path.join(base, "toolchains")
        self.tools_dir = os.path.join(base, "tools")            # language servers, debuggers ({tools})
        for folder in (self.ext_dir, self.toolchain_dir, self.tools_dir):
            os.makedirs(folder, exist_ok=True)
        mf.TOOLS_DIR = self.tools_dir
        self.state_path = os.path.join(self.ext_dir, "state.json")
        self.state = {"installed": {}}
        self._load_state()

        self.base_dir = base
        self.journal = jr.Journal(os.path.join(self.ext_dir, "install-history.json"))
        self.interrupted_at_start = self.journal.mark_interrupted()
        self._rec: dict | None = None
        self._rollback_rec: dict | None = None

        self.registry = Registry(settings, os.path.join(self.ext_dir, "registry_cache.json"), self)
        self.registry.loaded.connect(self._on_registry_loaded)

        self._queue: list[tuple[str, dict]] = []
        self._job: InstallJob | None = None
        self._current = ""
        self._done_ok: list[str] = []
        self._done_failed: list[str] = []
        self._total = 0

    # ======================================================================
    # State
    # ======================================================================
    def _load_state(self):
        try:
            with open(self.state_path, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data.get("installed"), dict):
                self.state = data
        except (OSError, ValueError):
            pass

    def _save_state(self):
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.state, fh, indent=2)
        os.replace(tmp, self.state_path)

    def installed_ids(self) -> list[str]:
        return list(self.state["installed"])

    def is_installed(self, ext_id: str) -> bool:
        return ext_id in self.state["installed"]

    def is_enabled(self, ext_id: str) -> bool:
        info = self.state["installed"].get(ext_id)
        return bool(info and info.get("enabled", True))

    def info(self, ext_id: str) -> dict:
        return self.state["installed"].get(ext_id, {})

    def installed_manifest(self, ext_id: str) -> dict | None:
        try:
            with open(os.path.join(self.ext_dir, ext_id, "manifest.json"), encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def manifest(self, ext_id: str) -> dict | None:
        """Registry version if known, otherwise the installed copy."""
        return self.registry.get(ext_id) or self.installed_manifest(ext_id)

    def available(self) -> list[dict]:
        """Every extension Py Design Studio knows about (registry + locally installed extras)."""
        seen = {m["id"]: m for m in self.registry.all()}
        for ext_id in self.installed_ids():
            if ext_id not in seen:
                m = self.installed_manifest(ext_id)
                if m:
                    seen[ext_id] = m
        return list(seen.values())

    def status(self, ext_id: str) -> str:
        """'' (not installed) | 'ok' | 'needs_setup' | 'disabled' | 'update'"""
        if not self.is_installed(ext_id):
            return ""
        if not self.is_enabled(ext_id):
            return "disabled"
        if ext_id in self.updates():
            return "update"
        return self.info(ext_id).get("status", OK)

    def dependents(self, ext_id: str) -> list[str]:
        """Installed extensions that depend on ext_id."""
        return [i for i in self.installed_ids()
                if ext_id in ((self.installed_manifest(i) or {}).get("dependencies", []))]

    def extra_paths(self) -> list[str]:
        """Folders of portable toolchains, added to PATH for the terminal and builds."""
        return [p for i in self.installed_ids()
                if (p := self.info(i).get("bin")) and self.is_enabled(i) and os.path.isdir(p)]

    # ======================================================================
    # Installing
    # ======================================================================
    @property
    def busy(self) -> bool:
        return bool(self._job or self._queue or self._current or self._rollback_rec)

    def resolve(self, ids: list[str], overrides: dict | None = None) -> tuple[list[str], list[str]]:
        """Order ids so dependencies come first. Returns (to_install, unknown)."""
        overrides = overrides or {}
        order, unknown, visiting = [], [], set()

        def visit(ext_id):
            if ext_id in order or ext_id in visiting:
                return
            m = overrides.get(ext_id) or self.manifest(ext_id)
            if m is None:
                if ext_id not in unknown:
                    unknown.append(ext_id)
                return
            visiting.add(ext_id)
            for dep in m.get("dependencies", []):
                visit(dep)
            visiting.discard(ext_id)
            order.append(ext_id)
            if self.settings.get("extensions.install_recommended", True):
                for rec in m.get("recommends", []):     # e.g. Python → its language server & debugger
                    if self.manifest(rec) is not None:
                        visit(rec)

        for ext_id in ids:
            visit(ext_id)
        return [i for i in order if not self.is_installed(i) or i in overrides], unknown

    def install(self, ids: list[str], overrides: dict | None = None) -> list[str]:
        """Queue extensions (and their dependencies). Returns the ids actually queued."""
        overrides = overrides or {}
        todo, unknown = self.resolve(ids, overrides)
        for ext_id in unknown:
            self.log.emit(f"Extension '{ext_id}' isn't in the registry — skipped.")
        queued = [i for i, _ in self._queue] + ([self._current] if self._current else [])
        todo = [i for i in todo if i not in queued]
        if not self.busy:
            self._done_ok, self._done_failed, self._total = [], [], 0
        for ext_id in todo:
            self._queue.append((ext_id, overrides.get(ext_id) or self.manifest(ext_id)))
        self._total += len(todo)
        if todo and not self._current:
            QTimer.singleShot(0, self._next)
        return todo

    def repair(self, ext_id: str):
        m = self.manifest(ext_id)
        if m:
            self.install([ext_id], overrides={ext_id: m})

    def cancel_queue(self):
        self._queue.clear()
        if self._job:
            self._job.cancel()

    # ======================================================================
    # Installation record: interrupted installs, undo
    # ======================================================================
    def analyze_interrupted(self, rec: dict, callback=None):
        """Work out what the step that was running when the app stopped had changed (packages and folders),
        using the "before" state saved in the record. callback() when done."""
        index = next((i for i, st in enumerate(rec["steps"]) if st["state"] == "running"), -1)
        if index < 0:
            callback and callback()
            return
        info = rec["steps"][index].get("before") or {}
        step = info.get("step") or {}
        new_paths = []
        for d, names in (info.get("dirs") or {}).items():
            try:
                new_paths += [os.path.join(d, n) for n in sorted(set(os.listdir(d)) - set(names))]
            except OSError:
                pass

        def finish(added: set[str]):
            undo, changes = mf.undo_for(step, added) if step else ([], [])
            if new_paths:
                undo.append({"kind": "remove_paths", "paths": new_paths})
                changes.append("Created: " + ", ".join(new_paths))
            self.journal.step_failed(rec, index, "The app closed during this step.", changes, undo, state="stopped")
            callback and callback()

        check = mf.package_check(step) if step else None
        if not check:
            finish(set())
            return
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)

        def done(code=0, _status=None):
            out = bytes(proc.readAll()).decode(errors="replace")
            proc.deleteLater()
            finish(mf.installed_from_check(step, code, out) - set(info.get("packages") or []))

        proc.finished.connect(done)
        proc.errorOccurred.connect(lambda e: e == QProcess.FailedToStart and done(1))
        proc.start(check[0], check[1:])

    def rollback(self, rec_id: str) -> str:
        """Undo what an installation changed. Returns "" when started, or why it can't start."""
        rec = self.journal.find(rec_id)
        if rec is None:
            return "That installation record no longer exists."
        if self.busy:
            return "Wait for the current installation to finish first."
        steps = jr.undo_steps(rec)
        if not steps and rec["state"] != "finished":
            self.journal.mark_rolled_back(rec, "Nothing to undo.")
            self.rollback_finished.emit(rec_id, True, "Nothing needed undoing.")
            return ""
        self._rollback_rec = rec
        self.busy_changed.emit(True, f"Undoing changes made by {rec['name']}…")
        self.log.emit(f"── Undoing changes made by {rec['name']} ({rec['started']}) ──")
        self._job = InstallJob(rec["extension"], steps, self.toolchain_dir, self.extra_paths(), self,
                               allowed_roots=[self.base_dir])
        self._job.log.connect(self.log)
        self._job.finished.connect(lambda ok, msg: self._after_rollback(ok, msg))
        self._job.start()
        return ""

    def _after_rollback(self, ok: bool, msg: str):
        job, self._job = self._job, None
        job and job.deleteLater()
        rec, self._rollback_rec = self._rollback_rec, None
        self.busy_changed.emit(False, "")
        if ok:
            ext_id = rec["extension"]
            if self.is_installed(ext_id) and rec["state"] == "finished":
                self.uninstall(ext_id)
            elif not self.is_installed(ext_id):
                shutil.rmtree(os.path.join(self.ext_dir, ext_id), ignore_errors=True)
            self.journal.mark_rolled_back(rec)
            self.log.emit(f"✓ Undone: the changes made by {rec['name']} were removed.")
            message = f"The changes made by {rec['name']} were undone."
        else:
            self.log.emit(f"✗ Undo stopped: {msg}")
            message = msg
        self.changed.emit()
        self.rollback_finished.emit(rec["id"], ok, message)

    def _next(self):
        if self._current:
            return
        if not self._queue:
            self.busy_changed.emit(False, "")
            if self._total:
                self.queue_finished.emit(list(self._done_ok), list(self._done_failed))
            return
        ext_id, m = self._queue.pop(0)
        self._current = ext_id
        number = self._total - len(self._queue)
        self.busy_changed.emit(True, f"Installing {m['name']} ({number}/{self._total})…")
        self.log.emit(f"── Installing {m['name']} {m['version']} ──")
        cmd = mf.check_command(m)
        if cmd is None:
            self._finish(ext_id, m, True, OK, "nothing to download")
            return
        self.run_check(m, lambda found, output, e=ext_id, mm=m: self._after_first_check(e, mm, found, output))

    def _after_first_check(self, ext_id, m, found, output):
        if found:
            self.log.emit(f"Found on this computer: {output or ' '.join(mf.check_command(m))} — using it.")
            self._finish(ext_id, m, True, OK, "already on this computer")
            return
        steps = mf.plan_install(m)
        if not steps:
            url = mf.manual_url(m)
            msg = f"No automatic installer for this OS. Install it from {url} then click Repair." if url \
                else "No automatic installer for this OS."
            self.log.emit(msg)
            self._finish(ext_id, m, True, NEEDS_SETUP, msg)
            return
        descriptions = [f"Download and unpack {s.get('url', '')}" if s["kind"] == "portable" else mf.step_argv(s)[1]
                        for s in steps]
        self._rec = self.journal.begin(ext_id, m["name"], m["version"], descriptions)
        self._job = InstallJob(ext_id, steps, self.toolchain_dir, self.extra_paths(), self, journal=self.journal,
                               record=self._rec, watch_dirs=[self.toolchain_dir, self.tools_dir],
                               allowed_roots=[self.base_dir])
        self._job.log.connect(self.log)
        self._job.finished.connect(lambda ok, msg, e=ext_id, mm=m: self._after_job(e, mm, ok, msg))
        self._job.start()

    def _after_job(self, ext_id, m, ok, msg):
        job, self._job = self._job, None
        bin_dir = job.portable_bin if job else ""
        cancelled = bool(job and job.cancelled)
        job and job.deleteLater()
        rec, self._rec = self._rec, None
        if rec is not None:
            self.journal.end(rec, "finished" if ok else "cancelled" if cancelled else "failed",
                             "" if ok else msg)
            if not ok and jr.has_changes(rec):
                self.log.emit(f"Some steps had already run. See Extensions → ⋯ → Installation History to "
                              f"review or undo what {m['name']} changed.")
                QTimer.singleShot(0, lambda r=rec["id"]: self.attention_needed.emit(r))
        if not ok:
            self.log.emit(f"✗ {m['name']}: {msg}")
            self._done_failed.append(ext_id)
            self.install_finished.emit(ext_id, False, msg)
            self._current = ""
            self._next()
            return

        def verify(found, output):
            if found:
                self._finish(ext_id, m, True, OK, "installed", bin_dir)
            else:
                note = "Installed, but its command isn't found yet. Restart Py Design Studio (or log out and back in), then click Repair if needed."
                self.log.emit(note)
                self._finish(ext_id, m, True, NEEDS_SETUP, note, bin_dir)

        self.run_check(m, verify, extra=[bin_dir] if bin_dir else None)

    def _finish(self, ext_id, m, ok, status, msg, bin_dir=""):
        target = os.path.join(self.ext_dir, ext_id)
        os.makedirs(target, exist_ok=True)
        with open(os.path.join(target, "manifest.json"), "w", encoding="utf-8") as fh:
            json.dump(m, fh, indent=2)
        previous = self.state["installed"].get(ext_id, {})
        self.state["installed"][ext_id] = {
            "version": m["version"],
            "enabled": previous.get("enabled", True),
            "status": status,
            "message": msg if status != OK else "",
            "installed_at": previous.get("installed_at") or datetime.datetime.now().isoformat(timespec="seconds"),
            "bin": bin_dir or previous.get("bin", ""),
        }
        self._save_state()
        self.log.emit(f"✓ {m['name']} {'ready' if status == OK else 'installed — needs setup'}")
        self._done_ok.append(ext_id)
        self.install_finished.emit(ext_id, ok, msg)
        self.changed.emit()
        self._current = ""
        self._next()

    # ======================================================================
    # Other actions
    # ======================================================================
    def uninstall(self, ext_id: str) -> str:
        """Remove an extension. System packages (apt/winget/brew) are left in place."""
        info = self.state["installed"].pop(ext_id, None)
        if info is None:
            return ""
        shutil.rmtree(os.path.join(self.ext_dir, ext_id), ignore_errors=True)
        note = ""
        portable = os.path.join(self.toolchain_dir, ext_id)
        if os.path.isdir(portable):
            shutil.rmtree(portable, ignore_errors=True)
            note = "Its portable toolchain was deleted."
        elif mf.check_command(self.manifest(ext_id) or {}):
            note = "Programs it installed system-wide were left in place, as other apps may use them."
        self._save_state()
        self.log.emit(f"Uninstalled {ext_id}. {note}")
        self.changed.emit()
        return note

    def set_enabled(self, ext_id: str, enabled: bool):
        if self.is_installed(ext_id):
            self.state["installed"][ext_id]["enabled"] = enabled
            self._save_state()
            self.changed.emit()

    def updates(self) -> list[str]:
        out = []
        for ext_id, info in self.state["installed"].items():
            remote = self.registry.get(ext_id)
            if remote and mf.is_newer(remote["version"], info.get("version", "0")):
                out.append(ext_id)
        return out

    def apply_update(self, ext_id: str):
        remote = self.registry.get(ext_id)
        if remote:
            self.install([ext_id], overrides={ext_id: remote})

    def _on_registry_loaded(self, source: str):
        if source == "online" and self.settings.get("extensions.auto_update"):
            pending = self.updates()
            if pending:
                self.log.emit(f"Updating extensions: {', '.join(pending)}")
                for ext_id in pending:
                    self.apply_update(ext_id)
        self.changed.emit()

    # ======================================================================
    # Toolchain check
    # ======================================================================
    def run_check(self, m: dict, callback, extra: list[str] | None = None, timeout_ms: int = 20000):
        """Run the manifest's check command. callback(found: bool, first_output_line: str)."""
        cmd = mf.check_command(m)
        if not cmd:
            callback(True, "")
            return
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        paths = (extra or []) + self.extra_paths()
        home_bins = [os.path.expanduser(p) for p in ("~/.local/bin", "~/.bun/bin", "~/.deno/bin", "~/.cargo/bin")]
        env.insert("PATH", os.pathsep.join(paths + [env.value("PATH")] + [p for p in home_bins if os.path.isdir(p)]))
        env.insert("APPIMAGE_EXTRACT_AND_RUN", "1")   # AppImage tools (appimagetool) without FUSE
        proc.setProcessEnvironment(env)
        done = {"called": False}

        def finish(found):
            if done["called"]:
                return
            done["called"] = True
            timer.stop()
            text = bytes(proc.readAll()).decode(errors="replace").strip().splitlines()
            callback(found, text[0] if text else "")
            proc.deleteLater()

        timer = QTimer(proc)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: (proc.kill(), finish(False)))
        proc.errorOccurred.connect(lambda err: err == QProcess.FailedToStart and finish(False))
        proc.finished.connect(lambda code, status: finish(status == QProcess.NormalExit and code == 0))
        timer.start(timeout_ms)
        proc.start(cmd[0], cmd[1:])

    # ======================================================================
    # Helpers for the rest of Py Design Studio
    # ======================================================================
    def themes(self) -> list[dict]:
        """Installed and enabled theme extensions: [{'id','name','theme'}]."""
        out = []
        for ext_id in self.installed_ids():
            m = self.installed_manifest(ext_id)
            if m and m.get("category") == "Themes" and self.is_enabled(ext_id) and m.get("theme"):
                out.append({"id": ext_id, "name": m["name"], "theme": m["theme"]})
        return sorted(out, key=lambda t: t["name"].lower())

    # Monaco language id -> Py Design Studio language ids used in manifests
    MONACO_TO_LANG = {"python": ["python"], "c": ["c"], "cpp": ["cpp", "c"], "csharp": ["csharp"], "java": ["java"],
                      "php": ["php"], "go": ["go"], "rust": ["rust"], "nasm": ["assembly"], "cobol": ["cobol"],
                      "javascript": ["javascript"], "typescript": ["typescript"]}

    def _provider(self, what: str, monaco_lang: str):
        wanted = self.MONACO_TO_LANG.get(monaco_lang, [monaco_lang])
        for ext_id in self.installed_ids():
            if not self.is_enabled(ext_id) or self.status(ext_id) == "needs_setup":
                continue
            m = self.installed_manifest(ext_id) or {}
            section = mf.provided(m, what)
            if section and set(section.get("languages", [])) & set(wanted):
                return m, section
        return None, None

    def lsp_for(self, monaco_lang: str):
        """(server name, argv) for a language, from installed extensions, or None."""
        m, section = self._provider("lsp", monaco_lang)
        if not section:
            return None
        argv = mf.per_os(section.get("command"))
        return (m["name"], mf.expand_argv(list(argv))) if argv else None

    def designer_for(self, form_ext: str):
        """(extension name, argv) of an installed designer for a form type (".ui", ".fxml"), or None."""
        for ext_id in sorted(self.installed_ids()):
            m = self.manifest(ext_id)
            if not m or not self.is_enabled(ext_id):
                continue
            spec = mf.provided(m, "designer")
            if spec and form_ext.lower() in [f.lower() for f in spec.get("forms", [])]:
                argv = mf.expand_argv(mf.per_os(spec.get("command")) or [])
                if argv:
                    return m["name"], argv
        return None

    def debugger_for(self, pycode_lang: str):
        """(adapter type, argv) for a Py Design Studio language id ('python', 'c', 'cobol'…), or None."""
        for ext_id in self.installed_ids():
            if not self.is_enabled(ext_id) or self.status(ext_id) == "needs_setup":
                continue
            m = self.installed_manifest(ext_id) or {}
            section = mf.provided(m, "debug")
            if section and pycode_lang in section.get("languages", []):
                argv = mf.per_os(section.get("adapter"))
                if argv:
                    return section.get("type", ""), mf.expand_argv(list(argv))
        return None

    def extension_for_language(self, lang_id: str) -> str | None:
        for m in self.available():
            if lang_id in mf.language_ids(m):
                return m["id"]
        return None

    def names(self, ids: list[str]) -> str:
        return ", ".join((self.manifest(i) or {"name": i})["name"] for i in ids)
