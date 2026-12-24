"""Build → Package…: decides what can be built here, then runs payload + installer tasks."""
import json
import os

from pycode.packager import projectdir
import shutil

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from pycode.packager import installers as inst
from pycode.packager.payload import HOST, Unavailable, detect_gui, make_payload
from pycode.packager.runner import Task, TaskRunner

TARGETS = {
    "deb": ("Linux", ".deb package", "linux"),
    "appimage": ("Linux", "AppImage", "linux"),
    "nsis": ("Windows", ".exe installer", "windows"),
}


def spec_path(folder: str) -> str:
    return projectdir.path(folder, "package.json")


def load_spec(folder: str, account_name: str = "") -> dict:
    name = os.path.basename(os.path.abspath(folder))
    spec = {"name": name, "version": "1.0.0", "publisher": account_name, "email": "",
            "description": f"{name}, made with Py Design Studio", "icon": "", "gui": None, "targets": ["deb"]}
    try:
        with open(spec_path(folder), encoding="utf-8") as fh:
            spec.update(json.load(fh))
    except (OSError, ValueError):
        pass
    return spec


def save_spec(folder: str, spec: dict):
    os.makedirs(os.path.dirname(spec_path(folder)), exist_ok=True)
    with open(spec_path(folder), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(spec, fh, indent=2)
        fh.write("\n")


class PackageController(QObject):
    state_changed = Signal(bool, str)

    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self.runner = TaskRunner(window.output, window.manager.extra_paths, self)
        self.runner.finished.connect(self._finished)
        self.outputs: list[str] = []
        self._started_targets = []

    @property
    def busy(self) -> bool:
        return self.runner.running

    # ---- availability ----------------------------------------------------------------
    def availability(self, folder: str, spec: dict) -> dict:
        """target -> (state, message, needed_extension_ids). state: ready | needs | cloud | no"""
        extra = self.w.manager.extra_paths()
        slug = inst.make_slug(spec["name"])
        gui = bool(spec.get("gui"))
        result = {}
        payloads = {}
        for os_name in ("linux", "windows"):
            try:
                payloads[os_name] = make_payload(folder, os_name, slug, gui, extra, spec.get("icon", ""))
            except Unavailable as exc:
                payloads[os_name] = exc
            except Exception as exc:      # e.g. no runnable file found
                payloads[os_name] = Unavailable(str(exc))
        for target, (os_label, _kind, os_name) in TARGETS.items():
            p = payloads[os_name]
            if isinstance(p, Unavailable):
                state = "needs" if p.needs else ("cloud" if p.cloud else "no")
                msg = {"needs": f"Needs {p.reason[6:] if p.reason.startswith('needs ') else p.reason}",
                       "cloud": f"Use Cloud Build (Phase 7): {p.reason}", "no": f"Not available: {p.reason}"}[state]
                result[target] = (state, msg, p.needs)
                continue
            if not p.exe:                         # Electron: electron-builder makes the Linux installers
                result[target] = ("ready", "Ready (built by electron-builder)", [])
                continue
            if target == "deb":
                if HOST != "linux":
                    result[target] = ("cloud", "Use Cloud Build (Phase 7): .deb packages are built on Linux", [])
                elif not inst.find_tool("dpkg-deb", extra):
                    result[target] = ("no", "Needs dpkg-deb (Debian, Ubuntu or Mint)", [])
                else:
                    result[target] = ("ready", "Ready", [])
            elif target == "appimage":
                if HOST != "linux":
                    result[target] = ("cloud", "Use Cloud Build (Phase 7): AppImages are built on Linux", [])
                elif not p.appimage_ok:
                    result[target] = ("no", "Not available: this app needs system packages; use the .deb", [])
                elif not inst.find_tool("appimagetool", extra + [os.path.expanduser("~/.local/bin")]):
                    result[target] = ("needs", "Needs appimagetool", ["appimagetool"])
                else:
                    result[target] = ("ready", "Ready", [])
            elif target == "nsis":
                if not inst.find_tool("makensis", extra):
                    result[target] = ("needs", "Needs NSIS (makensis)", ["nsis"])
                else:
                    result[target] = ("ready", "Ready" + ("" if HOST == "windows" else " (cross-built from Linux)"), [])
        return result

    # ---- running ------------------------------------------------------------------------
    def package(self, folder: str, spec: dict, targets: list[str]):
        if self.runner.running:
            QMessageBox.information(self.w, "Package", "Packaging is already running.")
            return
        extra = self.w.manager.extra_paths()
        info = inst.AppInfo(spec["name"], inst.make_slug(spec["name"]), spec["version"], spec.get("publisher", ""),
                            spec.get("description", ""), bool(spec.get("gui")), spec.get("icon", ""), spec.get("email", ""))
        dist = os.path.join(folder, "dist")
        work = os.path.join(folder, "build", "package")
        tasks: list[Task] = []
        self.outputs = []
        try:
            for os_name in ("linux", "windows"):
                wanted = [t for t in targets if TARGETS[t][2] == os_name]
                if not wanted:
                    continue
                payload = make_payload(folder, os_name, info.slug, info.gui, extra, info.icon)
                tasks += payload.tasks
                if not payload.exe and not payload.mac_app:     # Electron: installers come from electron-builder
                    def copy_built(p=payload):
                        os.makedirs(dist, exist_ok=True)
                        for f in p.finished_installers:
                            shutil.copy2(f, dist)
                            self.outputs.append(os.path.join(dist, os.path.basename(f)))
                    tasks.append(Task("Copying installers to dist/", func=copy_built))
                    continue
                if "deb" in wanted:
                    t, out = inst.deb_tasks(info, payload, os.path.join(work, "deb"), dist)
                    tasks += t
                    self.outputs.append(out)
                if "appimage" in wanted:
                    t, out = inst.appimage_tasks(info, payload, os.path.join(work, "appimage"), dist)
                    tasks += t
                    self.outputs.append(out)
                if "nsis" in wanted:
                    t, out = inst.nsis_tasks(info, payload, os.path.join(work, "nsis"), dist,
                                             inst.find_tool("makensis", extra) or "makensis")
                    tasks += t
                    self.outputs.append(out)
        except Unavailable as exc:
            QMessageBox.warning(self.w, "Package", f"Can't package: {exc.reason}")
            return
        self._started_targets = targets
        self.w.show_panel_tab("output")
        self.w.output.header(f"▶ Package: {info.name} {info.version} → {', '.join(TARGETS[t][0] + ' ' + TARGETS[t][1] for t in targets)}")
        self.state_changed.emit(True, f"Packaging {info.name}…")
        self.runner.run(tasks)

    def _finished(self, ok: bool, message: str):
        self.state_changed.emit(False, "")
        if not ok:
            self.w.output.result(f"✖ Packaging failed: {message}", False)
            QMessageBox.warning(self.w, "Packaging failed", message + "\n\nSee the Output panel for details.")
            return
        made = inst.summarize(self.outputs)
        for path, size in made:
            self.w.output.result(f"✔ {os.path.basename(path)}  ({size})", True)
        self.w.output.log(f"Packages are in {os.path.dirname(made[0][0]) if made else 'dist/'}")
        if not made:
            return
        box = QMessageBox(self.w)
        box.setWindowTitle("Packages ready")
        box.setText("Created:\n\n" + "\n".join(f"• {os.path.basename(p)}   ({s})" for p, s in made))
        open_btn = box.addButton("Open Folder", QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Close)
        box.exec()
        if box.clickedButton() is open_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(made[0][0])))

    def cancel(self):
        self.runner.cancel()


def default_gui(folder: str) -> bool:
    from pycode.build import providers as pv
    try:
        lang = pv.pick_language(folder, None)
    except Exception:
        return False
    return detect_gui(folder, lang or "")

