"""Build → Package…: app details + which installers to make, with what's possible on this computer."""
import os

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QVBoxLayout)

from pycode.packager.controller import TARGETS, default_gui, load_spec, save_spec

COLORS = {"ready": "#23d18b", "needs": "#cca700", "cloud": "#3794ff", "no": "#9d9d9d"}
ICONS = {"ready": "✓", "needs": "⬇", "cloud": "☁", "no": "✗"}


class PackageDialog(QDialog):
    def __init__(self, window, folder: str, parent=None):
        super().__init__(parent or window)
        self.w = window
        self.folder = folder
        self.setWindowTitle("Package")
        self.resize(720, 560)
        self.spec = load_spec(folder, window.settings.get("github.name") or window.account.username)
        if self.spec.get("gui") is None:
            self.spec["gui"] = default_gui(folder)

        details = QGroupBox("App details")
        form = QFormLayout(details)
        self.name = QLineEdit(self.spec["name"])
        self.version = QLineEdit(self.spec["version"])
        self.publisher = QLineEdit(self.spec.get("publisher", ""))
        self.email = QLineEdit(self.spec.get("email", ""))
        self.email.setPlaceholderText("(optional, shown in the .deb)")
        self.description = QPlainTextEdit(self.spec.get("description", ""))
        self.description.setFixedHeight(54)
        self.kind = QComboBox()
        self.kind.addItems(["Desktop app (window, menu entry)", "Console app (runs in a terminal)"])
        self.kind.setCurrentIndex(0 if self.spec.get("gui") else 1)
        self.icon = QLineEdit(self.spec.get("icon", ""))
        self.icon.setPlaceholderText("Py Design Studio's default icon (use a .png for Linux, .ico for Windows)")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse_icon)
        icon_row = QHBoxLayout()
        icon_row.addWidget(self.icon, 1)
        icon_row.addWidget(browse)
        for label, widget in (("Name:", self.name), ("Version:", self.version), ("Publisher:", self.publisher),
                              ("Email:", self.email), ("Description:", self.description), ("Type:", self.kind)):
            form.addRow(label, widget)
        form.addRow("Icon:", icon_row)

        targets = QGroupBox("Installers to create")
        self.grid = QGridLayout(targets)
        self.checks, self.status, self.install_btns = {}, {}, {}
        for row, (key, (os_label, kind, _)) in enumerate(TARGETS.items()):
            cb = QCheckBox(f"{os_label} — {kind}")
            cb.setChecked(key in self.spec.get("targets", []))
            lbl = QLabel()
            lbl.setWordWrap(True)
            btn = QPushButton("Install")
            btn.hide()
            btn.clicked.connect(lambda _=False, k=key: self._install(k))
            self.grid.addWidget(cb, row, 0)
            self.grid.addWidget(lbl, row, 1)
            self.grid.addWidget(btn, row, 2)
            self.grid.setColumnStretch(1, 1)
            self.checks[key], self.status[key], self.install_btns[key] = cb, lbl, btn
            cb.toggled.connect(self._update_button)

        self.note = QLabel(f"Output folder: {os.path.join(folder, 'dist')}")
        self.note.setObjectName("PhaseNote")
        self.note.setWordWrap(True)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        from pycode.help.viewer import add_help_to_buttons
        add_help_to_buttons(self, self.buttons, "08-packaging.md")
        self.buttons.button(QDialogButtonBox.Ok).setText("Create Packages")
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(details)
        layout.addWidget(targets)
        layout.addWidget(self.note)
        layout.addWidget(self.buttons)

        self.name.editingFinished.connect(self.refresh)
        self.kind.currentIndexChanged.connect(self.refresh)
        window.manager.install_finished.connect(lambda *_: self.refresh())
        window.manager.changed.connect(self.refresh)
        self.refresh()

    def _browse_icon(self):
        path, _ = QFileDialog.getOpenFileName(self, "App icon", self.folder, "Icons (*.png *.ico)")
        if path:
            self.icon.setText(path)

    def current_spec(self) -> dict:
        return {"name": self.name.text().strip() or "App", "version": self.version.text().strip() or "1.0.0",
                "publisher": self.publisher.text().strip(), "email": self.email.text().strip(),
                "description": self.description.toPlainText().strip(), "icon": self.icon.text().strip(),
                "gui": self.kind.currentIndex() == 0,
                "targets": [k for k, cb in self.checks.items() if cb.isChecked()]}

    def refresh(self):
        self.availability = self.w.packager.availability(self.folder, self.current_spec())
        queued = {i for i, _ in self.w.manager._queue} | ({self.w.manager._current} if self.w.manager._current else set())
        for key, (state, message, needs) in self.availability.items():
            lbl = self.status[key]
            installing = bool(set(needs) & queued)
            lbl.setText(f"<span style='color:{COLORS[state]}'>{ICONS[state]}</span> "
                        f"{'Installing…' if installing else message}")
            self.install_btns[key].setVisible(state == "needs" and bool(needs) and not installing)
            self.checks[key].setEnabled(state == "ready")
            if state != "ready":
                self.checks[key].setChecked(False)
        self._update_button()

    def _update_button(self, *_):
        chosen = [k for k, cb in self.checks.items() if cb.isChecked()]
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(bool(chosen))

    def _install(self, key: str):
        needs = self.availability.get(key, ("", "", []))[2]
        if needs:
            self.w.manager.install(needs)
            self.refresh()

    def _accept(self):
        spec = self.current_spec()
        save_spec(self.folder, spec)
        self.spec = spec
        self.accept()

