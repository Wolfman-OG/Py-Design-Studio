"""First-launch "Choose Your Extensions" screen (also: Extensions → Run Setup Again)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout)

from pycode.extensions import manifest as mf


class SetupWizard(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Choose Your Extensions")
        self.resize(760, 600)
        self._updating = False
        self._items: dict[str, QTreeWidgetItem] = {}

        heading = QLabel("<h2 style='margin:0'>Choose Your Extensions</h2>"
                         "<p>Pick the languages and tools you want now. You can add or remove any of them "
                         "later from the Extensions panel, and Py Design Studio can also offer them when a project needs them.</p>")
        heading.setWordWrap(True)
        self.totals = QLabel()
        self.totals.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        picks = QHBoxLayout()
        picks.addWidget(QLabel("Quick picks:"))
        for name, ids in list(manager.registry.quick_picks.items()) + [("Everything", None)]:
            btn = QPushButton(name.replace("&", "&&"))
            btn.clicked.connect(lambda _=False, i=ids: self._quick_pick(i))
            picks.addWidget(btn)
        picks.addStretch()

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Extension", "Download", "Description"])
        self.tree.setColumnWidth(0, 230)
        self.tree.setColumnWidth(1, 80)
        self.tree.setRootIsDecorated(True)
        self.tree.setUniformRowHeights(True)
        self._fill()
        self.tree.itemChanged.connect(self._on_changed)

        select_all = QPushButton("Select All")
        select_all.clicked.connect(lambda: self._quick_pick(None))
        clear = QPushButton("Clear")
        clear.clicked.connect(self._clear)
        skip = QPushButton("Skip for now")
        skip.clicked.connect(self.reject)
        self.install_btn = QPushButton("Install Selected")
        self.install_btn.setDefault(True)
        self.install_btn.clicked.connect(self.accept)
        bottom = QHBoxLayout()
        bottom.addWidget(select_all)
        bottom.addWidget(clear)
        bottom.addStretch()
        bottom.addWidget(skip)
        bottom.addWidget(self.install_btn)

        head_row = QHBoxLayout()
        head_row.addWidget(heading, 1)
        layout = QVBoxLayout(self)
        layout.addLayout(head_row)
        layout.addLayout(picks)
        layout.addWidget(self.tree, 1)
        layout.addWidget(self.totals)
        layout.addLayout(bottom)
        self._update_totals()

    # ---- tree -----------------------------------------------------------
    def _fill(self):
        by_cat = {c: [] for c in mf.CATEGORIES}
        for m in self.manager.registry.all():
            by_cat.setdefault(m["category"], []).append(m)
        for cat, items in by_cat.items():
            if not items:
                continue
            parent = QTreeWidgetItem(self.tree, [cat])
            parent.setFlags(parent.flags() | Qt.ItemIsAutoTristate | Qt.ItemIsUserCheckable)
            parent.setCheckState(0, Qt.Unchecked)
            parent.setFirstColumnSpanned(False)
            font = parent.font(0)
            font.setBold(True)
            parent.setFont(0, font)
            for m in sorted(items, key=lambda m: m["name"].lower()):
                size = (m.get("size") or {}).get("download_mb", 0)
                child = QTreeWidgetItem(parent, [m["name"], f"{size} MB" if size else "—", m.get("description", "")])
                child.setData(0, Qt.UserRole, m["id"])
                child.setToolTip(2, m.get("description", ""))
                child.setFlags(child.flags() | Qt.ItemIsUserCheckable)
                if self.manager.is_installed(m["id"]):
                    child.setText(0, m["name"] + "  (installed)")
                    child.setCheckState(0, Qt.Checked)
                    child.setFlags(child.flags() & ~Qt.ItemIsEnabled)
                else:
                    child.setCheckState(0, Qt.Unchecked)
                self._items[m["id"]] = child
            parent.setExpanded(True)

    def _on_changed(self, item, column):
        if self._updating or column != 0:
            return
        ext_id = item.data(0, Qt.UserRole)
        if ext_id and item.checkState(0) == Qt.Checked:
            self._updating = True
            to_install, _ = self.manager.resolve([ext_id])
            for dep in to_install:            # tick dependencies automatically
                dep_item = self._items.get(dep)
                if dep_item:
                    dep_item.setCheckState(0, Qt.Checked)
            self._updating = False
        self._update_totals()

    def _quick_pick(self, ids):
        self._updating = True
        for ext_id, item in self._items.items():
            if item.flags() & Qt.ItemIsEnabled and (ids is None or ext_id in ids):
                item.setCheckState(0, Qt.Checked)
        if ids:
            for dep in self.manager.resolve(ids)[0]:
                if dep in self._items:
                    self._items[dep].setCheckState(0, Qt.Checked)
        self._updating = False
        self._update_totals()

    def _clear(self):
        self._updating = True
        for item in self._items.values():
            if item.flags() & Qt.ItemIsEnabled:
                item.setCheckState(0, Qt.Unchecked)
        self._updating = False
        self._update_totals()

    def selected(self) -> list[str]:
        return [i for i, item in self._items.items()
                if item.flags() & Qt.ItemIsEnabled and item.checkState(0) == Qt.Checked]

    def _update_totals(self):
        chosen = self.selected()
        download = disk = 0
        for ext_id in chosen:
            size = (self.manager.manifest(ext_id) or {}).get("size") or {}
            download += size.get("download_mb", 0)
            disk += size.get("disk_mb", 0)

        def fmt(mb):
            return f"{mb / 1024:.1f} GB" if mb >= 1024 else f"{mb} MB"

        self.totals.setText(f"{len(chosen)} selected  ·  Download: up to {fmt(download)}  ·  Disk: up to {fmt(disk)}"
                            "<br><span style='color:gray'>Tools already on your computer are reused and not downloaded again.</span>")
        self.install_btn.setEnabled(bool(chosen))
