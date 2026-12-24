"""Extensions sidebar: browse, search, install, uninstall, enable/disable, update, repair."""
import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QSplitter, QTextBrowser,
                               QToolButton, QVBoxLayout, QWidget)

from pycode.extensions import manifest as mf

FILTERS = ["All", "Installed", "Updates", "Not installed"] + mf.CATEGORIES
BADGES = {"ok": ("✓", "Installed"), "needs_setup": ("⚠", "Needs setup"), "disabled": ("⏸", "Disabled"),
          "update": ("⬆", "Update available"), "": ("", "")}


class ExtensionsPanel(QWidget):
    create_requested = Signal()
    setup_requested = Signal()
    history_requested = Signal()

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager

        title = QLabel("EXTENSIONS")
        title.setObjectName("SidebarTitle")
        refresh = QToolButton(text="⟳", toolTip="Reload the extension list from the registry")
        refresh.clicked.connect(self.manager.registry.refresh)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 6, 0)
        top.addWidget(title, 1)
        top.addWidget(refresh)
        from pycode.help.viewer import help_button
        top.addWidget(help_button(self, "03-extensions.md"))

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search extensions")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        self.filter = QComboBox()
        self.filter.addItems(FILTERS)
        self.filter.currentIndexChanged.connect(self.refresh)

        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)
        self.list.setWordWrap(True)
        self.list.currentItemChanged.connect(self._show_details)

        self.details = QTextBrowser()
        self.details.setOpenExternalLinks(True)

        self.btn_install = QPushButton("Install")
        self.btn_uninstall = QPushButton("Uninstall")
        self.btn_toggle = QPushButton("Disable")
        self.btn_update = QPushButton("Update")
        self.btn_repair = QPushButton("Repair")
        self.btn_install.clicked.connect(lambda: self._act("install"))
        self.btn_uninstall.clicked.connect(lambda: self._act("uninstall"))
        self.btn_toggle.clicked.connect(lambda: self._act("toggle"))
        self.btn_update.clicked.connect(lambda: self._act("update"))
        self.btn_repair.clicked.connect(lambda: self._act("repair"))
        buttons = QHBoxLayout()
        for b in (self.btn_install, self.btn_uninstall, self.btn_toggle, self.btn_update, self.btn_repair):
            buttons.addWidget(b)

        detail_box = QWidget()
        dl = QVBoxLayout(detail_box)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(self.details, 1)
        dl.addLayout(buttons)

        split = QSplitter(Qt.Vertical)
        split.addWidget(self.list)
        split.addWidget(detail_box)
        split.setSizes([380, 260])

        self.source = QLabel()
        self.source.setObjectName("PhaseNote")
        self.source.setWordWrap(True)
        create = QPushButton("Create…")
        create.setToolTip("Create Extension…: make your own extension")
        create.clicked.connect(self.create_requested)
        setup = QPushButton("Setup…")
        setup.setToolTip("Choose Your Extensions")
        setup.clicked.connect(self.setup_requested)
        history = QPushButton("History…")
        history.setToolTip("Installation History: what each installation changed, and undoing it")
        history.clicked.connect(self.history_requested)
        bottom = QHBoxLayout()
        bottom.addWidget(setup)
        bottom.addWidget(history)
        bottom.addWidget(create)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 4)
        layout.addLayout(top)
        layout.addWidget(self.search)
        layout.addWidget(self.filter)
        layout.addWidget(split, 1)
        layout.addWidget(self.source)
        layout.addLayout(bottom)

        manager.changed.connect(self.refresh)
        manager.install_finished.connect(lambda *_: self.refresh())
        manager.busy_changed.connect(lambda *_: self.refresh())
        manager.registry.loaded.connect(lambda *_: self.refresh())
        manager.registry.failed.connect(self._registry_failed)
        self._registry_error = ""
        self.refresh()

    # ---- list -----------------------------------------------------------
    def show_filter(self, name: str):
        self.filter.setCurrentText(name)

    def _registry_failed(self, message: str):
        self._registry_error = message
        self._update_source()

    def _update_source(self):
        reg = self.manager.registry
        labels = {"online": "online registry", "cached": "saved copy of the registry",
                  "built-in": "list built into Py Design Studio"}
        text = f"{len(reg.all())} extensions from the {labels.get(reg.source, reg.source)}"
        if reg.updated:
            text += f" (updated {reg.updated})"
        if self._registry_error and reg.source != "online":
            text += f"\nOnline registry: {self._registry_error}"
        self.source.setText(text)

    def refresh(self):
        current = self.list.currentItem().data(Qt.UserRole) if self.list.currentItem() else None
        query = self.search.text().strip().lower()
        flt = self.filter.currentText()
        queued = {i for i, _ in self.manager._queue} | ({self.manager._current} if self.manager._current else set())
        updates = set(self.manager.updates())
        self.list.clear()
        order = {c: i for i, c in enumerate(mf.CATEGORIES)}
        for m in sorted(self.manager.available(), key=lambda m: (order.get(m["category"], 9), m["name"].lower())):
            ext_id = m["id"]
            installed = self.manager.is_installed(ext_id)
            if flt == "Installed" and not installed or flt == "Not installed" and installed:
                continue
            if flt == "Updates" and ext_id not in updates:
                continue
            if flt in mf.CATEGORIES and m["category"] != flt:
                continue
            if query and query not in (m["name"] + " " + m.get("description", "") + " " + ext_id).lower():
                continue
            status = self.manager.status(ext_id)
            badge = "⏳" if ext_id in queued else BADGES[status][0]
            desc = m.get("description", "")
            short = desc if len(desc) < 70 else desc[:67].rsplit(" ", 1)[0] + "…"
            item = QListWidgetItem(f"{badge + ' ' if badge else ''}{m['name']}   v{m['version']}\n{m['category']} — {short}")
            item.setData(Qt.UserRole, ext_id)
            if status == "needs_setup":
                item.setForeground(QColor("#d7a200"))
            self.list.addItem(item)
            if ext_id == current:
                self.list.setCurrentItem(item)
        if not self.list.currentItem() and self.list.count():
            self.list.setCurrentRow(0)
        if not self.list.count():
            self.details.setHtml("<p>No extensions match.</p>")
            self._set_buttons(None)
        self._update_source()

    # ---- details --------------------------------------------------------
    def _selected(self) -> str | None:
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _show_details(self, *_):
        ext_id = self._selected()
        m = self.manager.manifest(ext_id) if ext_id else None
        if not m:
            return
        e = html.escape
        status = self.manager.status(ext_id)
        info = self.manager.info(ext_id)
        parts = [f"<h3 style='margin:0'>{e(m['name'])}</h3>",
                 f"<p style='color:gray;margin-top:2px'>{e(m['category'])} · v{e(m['version'])} · {e(m.get('publisher', ''))}</p>",
                 f"<p>{e(m.get('description', ''))}</p>"]
        if status:
            label = BADGES[status][1]
            if status == "update":
                label += f" (installed v{e(info.get('version', '?'))})"
            parts.append(f"<p><b>Status:</b> {label}</p>")
            if info.get("message"):
                parts.append(f"<p style='color:#d7a200'>{e(info['message'])}</p>")
        deps = m.get("dependencies", [])
        if deps:
            items = [f"{e(self.manager.names([d]))} {'✓' if self.manager.is_installed(d) else '(will be installed too)'}"
                     for d in deps]
            parts.append("<p><b>Needs:</b> " + ", ".join(items) + "</p>")
        if m.get("toolchain"):
            steps = mf.plan_install(m)
            if steps:
                how = "; ".join(e(mf.step_argv(s)[1] if s["kind"] != "portable" else "download to Py Design Studio's folder")
                                for s in steps)
                parts.append(f"<p><b>Installs on this computer:</b> {how}<br>"
                             f"<span style='color:gray'>Skipped if it's already installed.</span></p>")
            elif mf.manual_url(m):
                url = e(mf.manual_url(m))
                parts.append(f"<p><b>Manual install on this OS:</b> <a href='{url}'>{url}</a></p>")
        size = m.get("size") or {}
        if size.get("download_mb") or size.get("disk_mb"):
            parts.append(f"<p style='color:gray'>About {size.get('download_mb', 0)} MB download, "
                         f"{size.get('disk_mb', 0)} MB on disk.</p>")
        if m.get("language", {}).get("file_types"):
            parts.append(f"<p style='color:gray'>File types: {e(', '.join(m['language']['file_types']))}</p>")
        self.details.setHtml("".join(parts))
        self._set_buttons(ext_id)

    def _set_buttons(self, ext_id):
        busy_with = ext_id and (ext_id == self.manager._current or ext_id in [i for i, _ in self.manager._queue])
        installed = bool(ext_id) and self.manager.is_installed(ext_id)
        self.btn_install.setVisible(bool(ext_id) and not installed)
        self.btn_install.setEnabled(not busy_with)
        self.btn_install.setText("Installing…" if busy_with else "Install")
        self.btn_uninstall.setVisible(installed)
        self.btn_toggle.setVisible(installed)
        self.btn_toggle.setText("Enable" if installed and not self.manager.is_enabled(ext_id) else "Disable")
        self.btn_update.setVisible(installed and ext_id in self.manager.updates())
        has_tools = bool(ext_id and (self.manager.manifest(ext_id) or {}).get("toolchain"))
        self.btn_repair.setVisible(installed and has_tools)
        for b in (self.btn_uninstall, self.btn_toggle, self.btn_update, self.btn_repair):
            b.setEnabled(not busy_with)

    def _act(self, action: str):
        ext_id = self._selected()
        if not ext_id:
            return
        if action == "install":
            self.manager.install([ext_id])
        elif action == "uninstall":
            deps = self.manager.dependents(ext_id)
            msg = f"Uninstall {self.manager.names([ext_id])}?"
            if deps:
                msg += f"\n\nThese installed extensions need it: {self.manager.names(deps)}. They may stop working."
            if QMessageBox.question(self, "Uninstall extension", msg) == QMessageBox.Yes:
                note = self.manager.uninstall(ext_id)
                if note:
                    QMessageBox.information(self, "Uninstalled", note)
        elif action == "toggle":
            self.manager.set_enabled(ext_id, not self.manager.is_enabled(ext_id))
        elif action == "update":
            self.manager.apply_update(ext_id)
        elif action == "repair":
            self.manager.repair(ext_id)
        self.refresh()
