"""Extensions → Create Extension…: build a manifest with a form, no file editing needed.

Actions:
  Install Locally   – test it in Py Design Studio straight away
  Save Manifest…    – save the manifest.json anywhere
  Add to Registry…  – write it into a local copy of your registry and rebuild index.json
  Publish to GitHub – upload it straight to your registry repo (needs GitHub sign-in)
"""
import json
import os

from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtWidgets import (QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSplitter, QVBoxLayout,
                               QWidget)

from pycode import languages
from pycode.extensions import manifest as mf
from pycode.extensions.registry_tools import add_manifest


def _split(text: str) -> list[str]:
    return [p.strip() for p in text.replace(";", ",").split(",") if p.strip()]


class ExtensionCreator(QDialog):
    def __init__(self, manager, publisher: str = "Wolfman-OG", account=None, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.account = account
        self.setWindowTitle("Create Extension")
        self.resize(980, 680)

        self.f = {}
        form_widget = QWidget()
        outer = QVBoxLayout(form_widget)

        basics = QGroupBox("Basics")
        fb = QFormLayout(basics)
        self.f["id"] = QLineEdit(placeholderText="e.g. kotlin  (lowercase, digits, dashes)")
        self.f["name"] = QLineEdit(placeholderText="e.g. Kotlin")
        self.f["version"] = QLineEdit("1.0.0")
        self.f["category"] = QComboBox()
        self.f["category"].addItems(mf.CATEGORIES)
        self.f["publisher"] = QLineEdit(publisher)
        self.f["description"] = QPlainTextEdit()
        self.f["description"].setFixedHeight(60)
        self.f["dependencies"] = QLineEdit(placeholderText="other extension ids, e.g. jdk")
        for label, key in (("ID:", "id"), ("Name:", "name"), ("Version:", "version"), ("Category:", "category"),
                           ("Publisher:", "publisher"), ("Description:", "description"), ("Needs:", "dependencies")):
            fb.addRow(label, self.f[key])
        outer.addWidget(basics)

        lang = QGroupBox("Language (for Languages extensions)")
        fl = QFormLayout(lang)
        self.f["file_types"] = QLineEdit(placeholderText=".kt, .kts")
        self.f["monaco"] = QComboBox()
        self.f["monaco"].setEditable(True)
        self.f["monaco"].addItem("")
        for mid, name in languages.all_modes():
            self.f["monaco"].addItem(mid)
        self.f["provides"] = QLineEdit(placeholderText="Py Design Studio language ids, usually the same as the ID")
        fl.addRow("File types:", self.f["file_types"])
        fl.addRow("Syntax colouring:", self.f["monaco"])
        fl.addRow("Provides:", self.f["provides"])
        outer.addWidget(lang)

        det = QGroupBox("Auto-detect: when should Py Design Studio suggest this extension?")
        fd = QFormLayout(det)
        self.f["detect_files"] = QLineEdit(placeholderText="file names, e.g. build.gradle.kts, settings.gradle.kts")
        self.f["detect_types"] = QLineEdit(placeholderText="file types, e.g. .kt")
        fd.addRow("Project files:", self.f["detect_files"])
        fd.addRow("File types:", self.f["detect_types"])
        outer.addWidget(det)

        tool = QGroupBox("Toolchain: how to check for it and install it")
        ft = QFormLayout(tool)
        self.f["check"] = QLineEdit(placeholderText="command that works when installed, e.g. kotlinc -version")
        self.f["check_win"] = QLineEdit(placeholderText="(optional) different command on Windows")
        self.f["apt"] = QLineEdit(placeholderText="Linux apt packages, e.g. kotlin")
        self.f["dnf"] = QLineEdit(placeholderText="Linux dnf packages (Fedora)")
        self.f["winget"] = QLineEdit(placeholderText="Windows winget IDs, e.g. JetBrains.Kotlin.Compiler")
        self.f["brew"] = QLineEdit(placeholderText="macOS Homebrew packages, e.g. kotlin")
        self.f["url"] = QLineEdit(placeholderText="Manual download page (used when there's no automatic installer)")
        for label, key in (("Check command:", "check"), ("Windows check:", "check_win"), ("apt:", "apt"),
                           ("dnf:", "dnf"), ("winget:", "winget"), ("brew:", "brew"), ("Manual URL:", "url")):
            ft.addRow(label, self.f[key])
        size_row = QHBoxLayout()
        self.f["download"] = QDoubleSpinBox(maximum=100000, decimals=0, suffix=" MB")
        self.f["disk"] = QDoubleSpinBox(maximum=100000, decimals=0, suffix=" MB")
        size_row.addWidget(QLabel("Download:"))
        size_row.addWidget(self.f["download"])
        size_row.addWidget(QLabel("Disk:"))
        size_row.addWidget(self.f["disk"])
        ft.addRow("Size estimate:", size_row)
        outer.addWidget(tool)
        outer.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(form_widget)

        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.problems = QLabel()
        self.problems.setWordWrap(True)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(QLabel("manifest.json preview"))
        rl.addWidget(self.preview, 1)
        rl.addWidget(self.problems)

        split = QSplitter()
        split.addWidget(scroll)
        split.addWidget(right)
        split.setSizes([560, 420])

        load = QPushButton("Load Manifest…")
        load.clicked.connect(self._load)
        copy = QPushButton("Copy JSON")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.preview.toPlainText()))
        self.btn_test = QPushButton("Install Locally")
        self.btn_test.clicked.connect(self._install_locally)
        self.btn_save = QPushButton("Save Manifest…")
        self.btn_save.clicked.connect(self._save)
        self.btn_registry = QPushButton("Add to Registry Folder…")
        self.btn_registry.clicked.connect(self._add_to_registry)
        self.btn_publish = QPushButton("Publish to GitHub")
        self.btn_publish.clicked.connect(self._publish)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        for b in (load, copy):
            buttons.addWidget(b)
        buttons.addStretch()
        for b in (self.btn_test, self.btn_save, self.btn_registry, self.btn_publish, close):
            buttons.addWidget(b)

        layout = QVBoxLayout(self)
        layout.addWidget(split, 1)
        layout.addLayout(buttons)

        for w in self.f.values():
            signal = getattr(w, "textChanged", None) or getattr(w, "currentTextChanged", None) \
                or getattr(w, "valueChanged", None)
            if isinstance(w, QComboBox):
                signal = w.currentTextChanged
            signal.connect(self._update)
        self.f["name"].textChanged.connect(self._suggest_id)
        self._update()

    # ---- building the manifest --------------------------------------------
    def _suggest_id(self, name: str):
        if not self.f["id"].isModified():
            slug = "".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-")
            while "--" in slug:
                slug = slug.replace("--", "-")
            self.f["id"].setText(slug)

    def manifest(self) -> dict:
        f = self.f
        ext_id = f["id"].text().strip()
        m = {"schema": mf.SCHEMA, "id": ext_id, "name": f["name"].text().strip(),
             "version": f["version"].text().strip(), "category": f["category"].currentText(),
             "publisher": f["publisher"].text().strip(), "description": f["description"].toPlainText().strip(),
             "dependencies": _split(f["dependencies"].text()),
             "size": {"download_mb": int(f["download"].value()), "disk_mb": int(f["disk"].value())}}
        types = [t if t.startswith(".") else "." + t for t in _split(f["file_types"].text())]
        if types or f["monaco"].currentText().strip():
            m["language"] = {"provides": _split(f["provides"].text()) or [ext_id],
                             "monaco": f["monaco"].currentText().strip() or "plaintext",
                             "file_types": types}
        detect = {}
        if _split(f["detect_files"].text()):
            detect["files"] = _split(f["detect_files"].text())
        dtypes = [t if t.startswith(".") else "." + t for t in _split(f["detect_types"].text())]
        if dtypes:
            detect["file_types"] = dtypes
        if detect:
            m["detect"] = detect
        if f["check"].text().strip():
            check = {"all": f["check"].text().strip()}
            if f["check_win"].text().strip():
                check["windows"] = f["check_win"].text().strip()
            install = {}
            linux = {k: _split(f[k].text()) for k in ("apt", "dnf") if _split(f[k].text())}
            if linux:
                install["linux"] = linux
            if _split(f["winget"].text()):
                install["windows"] = {"winget": _split(f["winget"].text())}
            if _split(f["brew"].text()):
                install["macos"] = {"brew": _split(f["brew"].text())}
            m["toolchain"] = {"check": check, "install": install, "manual_url": f["url"].text().strip()}
        return m

    def _update(self, *_):
        m = self.manifest()
        self.preview.setPlainText(json.dumps(m, indent=2))
        errors = mf.validate(m)
        if m["category"] == "Themes":
            errors = [e for e in errors if "theme" not in e] + ["theme extensions need colours: load a theme manifest and edit it"]
        self.problems.setText("✓ Ready" if not errors else "⚠ " + "; ".join(errors))
        for b in (self.btn_test, self.btn_save, self.btn_registry, self.btn_publish):
            b.setEnabled(not errors)
        if self.account is not None:
            repo = self.account.settings.get("github.registry_repo", "")
            self.btn_publish.setToolTip(f"Upload to github.com/{repo}" if self.account.signed_in
                                        else "Sign in to GitHub first (Git → Sign in to GitHub…)")

    # ---- actions ----------------------------------------------------------
    def _load(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load manifest", "", "Manifest (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                m = json.load(fh)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Load manifest", str(exc))
            return
        f = self.f
        f["id"].setText(m.get("id", ""))
        f["id"].setModified(True)
        f["name"].setText(m.get("name", ""))
        f["version"].setText(m.get("version", "1.0.0"))
        f["category"].setCurrentText(m.get("category", "Languages"))
        f["publisher"].setText(m.get("publisher", ""))
        f["description"].setPlainText(m.get("description", ""))
        f["dependencies"].setText(", ".join(m.get("dependencies", [])))
        lang = m.get("language") or {}
        f["file_types"].setText(", ".join(lang.get("file_types", [])))
        f["monaco"].setCurrentText(lang.get("monaco", ""))
        f["provides"].setText(", ".join(lang.get("provides", [])))
        det = m.get("detect") or {}
        f["detect_files"].setText(", ".join(det.get("files", [])))
        f["detect_types"].setText(", ".join(det.get("file_types", [])))
        tc = m.get("toolchain") or {}
        check = tc.get("check") or {}
        if isinstance(check, str):
            check = {"all": check}
        f["check"].setText(check.get("all", ""))
        f["check_win"].setText(check.get("windows", ""))
        inst = tc.get("install") or {}
        f["apt"].setText(", ".join((inst.get("linux") or {}).get("apt", [])))
        f["dnf"].setText(", ".join((inst.get("linux") or {}).get("dnf", [])))
        f["winget"].setText(", ".join((inst.get("windows") or {}).get("winget", [])))
        f["brew"].setText(", ".join((inst.get("macos") or {}).get("brew", [])))
        f["url"].setText(tc.get("manual_url", ""))
        size = m.get("size") or {}
        f["download"].setValue(size.get("download_mb", 0))
        f["disk"].setValue(size.get("disk_mb", 0))

    def _install_locally(self):
        m = self.manifest()
        self.manager.install([m["id"]], overrides={m["id"]: m})
        QMessageBox.information(self, "Install Locally",
                                f"{m['name']} is being installed. Progress is shown in the Output panel.")

    def _save(self):
        m = self.manifest()
        path, _ = QFileDialog.getSaveFileName(self, "Save manifest", f"{m['id']}-manifest.json", "JSON (*.json)")
        if path:
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(m, fh, indent=2)
                fh.write("\n")

    def _publish(self):
        if self.account is None or not self.account.signed_in:
            QMessageBox.information(self, "Publish to GitHub", "Sign in to GitHub first (Git → Sign in to GitHub…).")
            return
        repo = self.account.settings.get("github.registry_repo", "")
        if "/" not in repo:
            QMessageBox.warning(self, "Publish to GitHub", "No registry repository is set (github.registry_repo).")
            return
        owner, name = repo.split("/", 1)
        m = self.manifest()
        if QMessageBox.question(self, "Publish to GitHub",
                                f"Publish {m['name']} {m['version']} to github.com/{repo}?\n\n"
                                "This uploads extensions/" + m["id"] + "/manifest.json and an updated index.json. "
                                "Everyone using Py Design Studio will see it after their next refresh.") != QMessageBox.Yes:
            return
        from pycode.git.github_api import publish_extension
        self.btn_publish.setEnabled(False)
        self.problems.setText("Publishing…")

        def done(ok, message):
            self.btn_publish.setEnabled(True)
            if ok:
                self.problems.setText(f"✓ Published {m['name']} {m['version']}")
                self.manager.registry.refresh()
                QMessageBox.information(self, "Published", f"{m['name']} {m['version']} is now in github.com/{repo}.")
            else:
                self.problems.setText(f"⚠ {message}")
                QMessageBox.warning(self, "Publish failed", message)

        publish_extension(self.account.api, owner, name, m, done)

    def _add_to_registry(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose your local pycode-extensions folder")
        if not folder:
            return
        if not os.path.isdir(os.path.join(folder, "extensions")):
            if QMessageBox.question(self, "Registry folder",
                                    "This folder has no 'extensions' folder yet. Use it as a new registry?") != QMessageBox.Yes:
                return
        m = self.manifest()
        try:
            target, problems = add_manifest(folder, m)
        except OSError as exc:
            QMessageBox.critical(self, "Add to registry", str(exc))
            return
        rel = os.path.relpath(target, folder)
        text = (f"Saved {rel} and rebuilt index.json.\n\nTo publish it, upload these two files to your "
                f"pycode-extensions repo on GitHub (Add file → Upload files), keeping the folders:\n"
                f"  • {rel}\n  • index.json")
        if problems:
            text += "\n\nWarnings:\n" + "\n".join(f"  • {p}" for p in problems)
        QMessageBox.information(self, "Added to registry", text)
