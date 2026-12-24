"""Opens forms in their designer and notices when the designer saves them.

  .ui    → Qt Designer extension        .fxml → Scene Builder extension
  .axaml → opened as text in Py Design Studio (Avalonia has no standalone designer; Py Design Studio's own designer is Phase 13)
"""
import os
import time

from PySide6.QtCore import QFileSystemWatcher, QObject, QProcess, QTimer, Signal

from pycode.designer import forms


class DesignerController(QObject):
    form_saved = Signal(str)

    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(self._changed)
        self._recent: dict[str, float] = {}
        self.launches: list[tuple[list[str], str]] = []          # (argv, cwd) — for the log and tests
        self.start_detached = QProcess.startDetached              # tests replace this

    def open_form(self, path: str) -> bool:
        """Open a form in its designer. Returns False when it was opened as text instead."""
        ext = os.path.splitext(path)[1].lower()
        found = self.w.manager.designer_for(ext)
        if not found:
            ext_id = forms.DESIGNER_FOR.get(ext)
            if ext_id and self.w.manager.manifest(ext_id):
                name = self.w.manager.names([ext_id])
                self.w.banner.show_message(
                    f"🎨  {os.path.basename(path)} is designed with {name}. Install it? (Opening it as text for now.)",
                    [("Install", lambda: self.w.manager.install([ext_id])), ("Not now", lambda: None)])
            elif ext == ".axaml":
                self.w.statusBar().showMessage("Avalonia XAML is edited as text in Py Design Studio. Run (Ctrl+F5) shows "
                                               "the window.", 8000)
            self.w.open_path(path, as_text=True)
            return False
        name, argv = found
        cwd = self.w.folder or os.path.dirname(path)
        argv = argv + [path]
        self.launches.append((argv, cwd))
        ok = self.start_detached(argv[0], argv[1:], cwd)
        ok = ok[0] if isinstance(ok, tuple) else ok
        if not ok:
            self.w.output.log(f"Couldn't start {name}: {' '.join(argv)}")
            self.w.statusBar().showMessage(f"Couldn't start {name}. Opening the form as text.", 8000)
            self.w.open_path(path, as_text=True)
            return False
        self.watch(path)
        self.w.output.log(f"Opened {os.path.basename(path)} in {name}")
        self.w.statusBar().showMessage(f"Opened {os.path.basename(path)} in {name}. Save there and Py Design Studio "
                                       "picks up the changes.", 6000)
        return True

    def watch(self, path: str):
        if path not in self.watcher.files():
            self.watcher.addPath(path)

    def _changed(self, path: str):
        # Designers often save by replacing the file: watch it again once it's back.
        QTimer.singleShot(300, lambda: os.path.exists(path) and self.watch(path))
        now = time.monotonic()
        if now - self._recent.get(path, 0) < 1.0:
            return
        self._recent[path] = now
        QTimer.singleShot(400, lambda: self._saved(path))

    def _saved(self, path: str):
        doc = self.w.editor.find_by_path(path)
        if doc is not None and not doc.dirty:
            self.w.editor.reload_from_disk()
        self.form_saved.emit(path)
        self.w.statusBar().showMessage(f"{os.path.basename(path)} was saved in the designer.", 5000)
