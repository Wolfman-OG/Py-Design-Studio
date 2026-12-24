"""Build → Cloud Build…: choose the operating systems, check the app details, start."""
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout,
                               QGroupBox, QLabel, QLineEdit, QVBoxLayout)

from pycode.cloud import workflow
from pycode.packager.controller import default_gui, load_spec, save_spec


class CloudDialog(QDialog):
    def __init__(self, window, folder: str, repo: str, branch: str, parent=None):
        super().__init__(parent or window)
        self.folder = folder
        self.setWindowTitle("Cloud Build")
        self.resize(640, 480)
        self.spec = load_spec(folder, window.settings.get("github.name") or window.account.username)
        if self.spec.get("gui") is None:
            self.spec["gui"] = default_gui(folder)

        intro = QLabel(f"GitHub's machines will build installers for <b>{repo}</b> (branch <b>{branch}</b>). "
                       "Py Design Studio commits and pushes a workflow file, starts the build, shows its progress, "
                       "and downloads the results into <i>dist/cloud/</i>.")
        intro.setWordWrap(True)

        details = QGroupBox("App details")
        form = QFormLayout(details)
        self.name = QLineEdit(self.spec["name"])
        self.version = QLineEdit(self.spec["version"])
        self.kind = QComboBox()
        self.kind.addItems(["Desktop app (window, menu entry)", "Console app (runs in a terminal)"])
        self.kind.setCurrentIndex(0 if self.spec.get("gui") else 1)
        form.addRow("Name:", self.name)
        form.addRow("Version:", self.version)
        form.addRow("Type:", self.kind)

        systems = QGroupBox("Build for")
        grid = QGridLayout(systems)
        self.checks = {}
        support = workflow.cloud_support(folder)
        for row, os_name in enumerate(("windows", "macos", "linux")):
            ok, formats, reason = support[os_name]
            label = workflow.OS_LABEL[os_name]
            what = ", ".join(workflow.FORMAT_LABEL[f] for f in formats) if ok else ""
            cb = QCheckBox(f"{label}" + (f" — {what}" if what else ""))
            cb.setEnabled(ok)
            cb.setChecked(ok and os_name in ("windows", "macos"))
            note = QLabel("✓ " + {"linux": "Ubuntu 22.04, so the .deb also installs on Linux Mint 21 and 22",
                                  "windows": "Windows Server (latest)",
                                  "macos": "macOS on Apple Silicon (unsigned: first open with right-click → Open)"}[os_name]
                          if ok else f"✗ {reason}")
            note.setWordWrap(True)
            note.setObjectName("PhaseNote")
            grid.addWidget(cb, row, 0)
            grid.addWidget(note, row, 1)
            grid.setColumnStretch(1, 1)
            self.checks[os_name] = cb
            cb.toggled.connect(self._update_button)

        tag_note = QLabel("Tip: pushing a version tag such as <b>v1.0.0</b> also builds everything and attaches the "
                          "installers to a GitHub Release automatically.")
        tag_note.setWordWrap(True)
        tag_note.setObjectName("PhaseNote")

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        from pycode.help.viewer import add_help_to_buttons
        add_help_to_buttons(self, self.buttons, "09-cloud-build.md")
        self.buttons.button(QDialogButtonBox.Ok).setText("Start Cloud Build")
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(details)
        layout.addWidget(systems)
        layout.addWidget(tag_note)
        layout.addStretch()
        layout.addWidget(self.buttons)
        self._update_button()

    def chosen_oses(self) -> list[str]:
        return [o for o, cb in self.checks.items() if cb.isChecked()]

    def _update_button(self, *_):
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(bool(self.chosen_oses()))

    def _accept(self):
        self.spec.update({"name": self.name.text().strip() or self.spec["name"],
                          "version": self.version.text().strip() or "1.0.0",
                          "gui": self.kind.currentIndex() == 0})
        # A local icon path won't exist on GitHub's machines; keep it only if it's inside the project.
        icon = self.spec.get("icon") or ""
        if icon and not icon.startswith(self.folder):
            self.spec["icon"] = ""
        elif icon:
            self.spec["icon"] = icon[len(self.folder):].lstrip("/\\")
        save_spec(self.folder, self.spec)
        self.accept()
