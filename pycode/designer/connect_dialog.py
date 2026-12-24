"""Right-click a form → "Connect Widgets to Code…": tick events, Py Design Studio writes the handlers."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QMessageBox, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout)

from pycode.designer import forms


class ConnectDialog(QDialog):
    def __init__(self, window, form: str):
        super().__init__(window)
        self.w = window
        self.form = form
        self.binding = forms.find_binding(form, window.folder or "")       # raises FormError
        self.setWindowTitle(f"Connect Widgets to Code — {os.path.basename(form)}")
        self.resize(620, 520)
        rel = lambda p: os.path.relpath(p, window.folder) if window.folder and p.startswith(window.folder) else p
        files = rel(self.binding.code) + (f" and {rel(self.binding.header)}" if self.binding.header else "")
        info = QLabel(f"Tick the events to handle. Py Design Studio adds a handler for each to <b>{files}</b> "
                      f"({forms.TOOLKIT[os.path.splitext(form)[1].lower()]}). Ticked and greyed: already connected.")
        info.setWordWrap(True)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Widget / event", "Handler"])
        self.tree.setColumnWidth(0, 300)
        count = 0
        for wdg in forms.widgets(form):
            if not wdg.events:
                continue
            parent = QTreeWidgetItem([f"{wdg.name}   ({wdg.cls})", ""])
            for event, _detail in wdg.events:
                item = QTreeWidgetItem([event, forms.handler_name(self.binding, wdg.name, event)])
                item.setData(0, Qt.UserRole, (wdg.name, wdg.cls, event))
                done = forms.is_connected(self.binding, wdg.name, event)
                item.setCheckState(0, Qt.Checked if done else Qt.Unchecked)
                if done:
                    item.setFlags(item.flags() & ~Qt.ItemIsEnabled)
                parent.addChild(item)
                count += 1
            self.tree.addTopLevelItem(parent)
            parent.setExpanded(True)
        if not count:
            self.tree.addTopLevelItem(QTreeWidgetItem(["No widgets with events in this form yet. Add buttons, text "
                                                       "fields… in the designer and give them names."]))
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Add Handlers")
        buttons.accepted.connect(self._apply)
        buttons.rejected.connect(self.reject)
        from pycode.help.viewer import add_help_to_buttons
        add_help_to_buttons(self, buttons, "15-designing-windows.md", "connecting-widgets-to-code")
        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(self.tree, 1)
        layout.addWidget(buttons)

    def selected(self) -> list[tuple[str, str, str]]:
        out = []
        for i in range(self.tree.topLevelItemCount()):
            parent = self.tree.topLevelItem(i)
            for j in range(parent.childCount()):
                item = parent.child(j)
                if item.flags() & Qt.ItemIsEnabled and item.checkState(0) == Qt.Checked:
                    out.append(item.data(0, Qt.UserRole))
        return out

    def _apply(self):
        items = self.selected()
        if not items:
            self.accept()
            return
        changed_files = [self.binding.code, self.binding.header, self.binding.form]
        dirty = [d.title for d in self.w.editor.docs.values() if d.dirty and d.path in changed_files]
        if dirty:
            QMessageBox.warning(self, "Connect Widgets", f"Save {', '.join(dirty)} first.")
            return
        try:
            changes = forms.connect(self.binding, items)
        except forms.FormError as exc:
            QMessageBox.warning(self, "Connect Widgets", str(exc))
            return
        for path, text in changes.items():
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
        self.w.editor.reload_from_disk()
        first = forms.handler_name(self.binding, items[0][0], items[0][2])
        self.w.open_path(self.binding.code)
        self._goto(self.binding.code, first)
        self.w.statusBar().showMessage(f"Added {len(items)} handler(s) to {os.path.basename(self.binding.code)}.", 6000)
        self.accept()

    def _goto(self, path: str, name: str):
        try:
            for n, line in enumerate(open(path, encoding="utf-8"), 1):
                if f"{name}(" in line and ("def " in line or "void " in line):
                    self.w.editor.goto(path, n)
                    return
        except OSError:
            pass
