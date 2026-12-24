"""Installation History: what each extension install changed, and undoing it.

Opens by itself when an install was interrupted (the app closed, crashed or lost power) or stopped
part-way (failed or cancelled), showing what was done, what failed and what never ran, with
Undo These Changes / Try Again / Keep As Is. Also opened from Extensions → History….
"""
import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QSplitter, QTextBrowser, QVBoxLayout)

from pycode import __app_name__
from pycode.extensions import journal as jr


class InstallHistoryDialog(QDialog):
    def __init__(self, manager, select: str = "", parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Installation History")
        self.resize(820, 520)

        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setObjectName("Banner")
        self.banner.hide()

        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._show)
        self.details = QTextBrowser()
        split = QSplitter()
        split.addWidget(self.list)
        split.addWidget(self.details)
        split.setSizes([260, 560])

        self.btn_undo = QPushButton("Undo These Changes")
        self.btn_undo.setToolTip("Remove what this installation added: packages that weren't on the computer before, "
                                 "and folders it created")
        self.btn_retry = QPushButton("Try Again")
        self.btn_keep = QPushButton("Keep As Is")
        self.btn_keep.setToolTip("Leave the changes in place and stop reminding me")
        self.btn_undo.clicked.connect(self._undo)
        self.btn_retry.clicked.connect(self._retry)
        self.btn_keep.clicked.connect(self._keep)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        from pycode.help.viewer import help_button
        row = QHBoxLayout()
        row.addWidget(help_button(self, "03-extensions.md", anchor="installation-history"))
        row.addWidget(self.btn_undo)
        row.addWidget(self.btn_retry)
        row.addWidget(self.btn_keep)
        row.addStretch()
        row.addWidget(buttons)

        layout = QVBoxLayout(self)
        layout.addWidget(self.banner)
        layout.addWidget(split, 1)
        layout.addLayout(row)

        manager.rollback_finished.connect(self._rolled_back)
        manager.busy_changed.connect(lambda *_: self._update_buttons())
        self.fill(select)

    # ---- list ---------------------------------------------------------------------------------
    def fill(self, select: str = ""):
        self.list.clear()
        records = list(reversed(self.manager.journal.records))
        for rec in records:
            label = jr.STATE_LABEL.get(rec["state"], rec["state"])
            item = QListWidgetItem(f"{rec['name']}\n{rec['started'].replace('T', '  ')} · {label}")
            item.setData(Qt.UserRole, rec["id"])
            if rec["state"] in ("interrupted", "failed", "cancelled") and jr.has_changes(rec) and not rec.get("dismissed"):
                f = item.font()
                f.setBold(True)
                item.setFont(f)
            self.list.addItem(item)
        if not records:
            self.details.setHtml("<p>No extensions have been installed yet.</p>")
        row = next((i for i, r in enumerate(records) if r["id"] == select), 0)
        if records:
            self.list.setCurrentRow(row)
        rec = self.manager.journal.find(select) if select else None
        if rec is not None and rec["state"] in ("interrupted", "failed", "cancelled"):
            what = {"interrupted": f"was interrupted: {__app_name__} closed before it finished",
                    "failed": "stopped because a step failed", "cancelled": "was cancelled"}[rec["state"]]
            self.banner.setText(f"⚠ <b>The installation of {html.escape(rec['name'])} {what}.</b> Below is what had "
                                "already changed on this computer. You can undo those changes, try the installation "
                                "again, or keep things as they are.")
            self.banner.show()
        self._update_buttons()

    def current(self) -> dict | None:
        item = self.list.currentItem()
        return self.manager.journal.find(item.data(Qt.UserRole)) if item else None

    def _show(self, *_):
        rec = self.current()
        if rec is None:
            return
        state = jr.STATE_LABEL.get(rec["state"], rec["state"])
        out = [f"<h3>{html.escape(rec['name'])} {html.escape(rec.get('version', ''))}</h3>",
               f"<p><b>{state}</b> · started {rec['started'].replace('T', ' ')}"
               + (f" · ended {rec['ended'].replace('T', ' ')}" if rec.get("ended") else "")
               + (f" · undone {rec['rolled_back'].replace('T', ' ')}" if rec.get("rolled_back") else "") + "</p>"]
        if rec.get("message"):
            out.append(f"<p><i>{html.escape(rec['message'])}</i></p>")
        out.append("<h4>Steps</h4><table cellpadding='3'>")
        for step in rec["steps"]:
            icon = jr.STEP_ICON.get(step["state"], "•")
            label = jr.STEP_LABEL.get(step["state"], step["state"])
            out.append(f"<tr><td valign='top'>{icon}</td><td><b>{html.escape(step['description'])}</b> "
                       f"<span style='color:gray'>— {label}</span>")
            if step.get("message") and step["state"] in ("failed", "stopped"):
                out.append(f"<br><span style='color:#d16969'>{html.escape(step['message'])}</span>")
            for change in step.get("changes") or []:
                out.append(f"<br>&nbsp;&nbsp;→ {html.escape(change)}")
            out.append("</td></tr>")
        out.append("</table>")
        undo = jr.undo_steps(rec)
        if rec["state"] == "rolled_back":
            out.append("<p>These changes were undone.</p>")
        elif undo:
            out.append("<h4>Undo These Changes would</h4><ul>")
            for u in undo:
                out.append(f"<li>{html.escape(describe_undo(u))}</li>")
            if rec["state"] == "finished":
                out.append(f"<li>Uninstall the extension from {__app_name__}</li>")
            out.append("</ul><p style='color:gray'>Only things this installation added are removed: packages that "
                       "were already on the computer are left alone. Removing system packages asks for your "
                       "password.</p>")
        elif rec["state"] == "finished":
            out.append("<p>This installation didn't add packages or folders (the tool was already on the computer). "
                       "Undo only uninstalls the extension.</p>")
        else:
            out.append("<p>Nothing on this computer was changed.</p>")
        self.details.setHtml("".join(out))
        self._update_buttons()

    def _update_buttons(self):
        rec = self.current()
        busy = self.manager.busy
        can_undo = bool(rec) and rec["state"] != "rolled_back" and (bool(jr.undo_steps(rec)) or rec["state"] == "finished")
        self.btn_undo.setEnabled(can_undo and not busy)
        self.btn_retry.setEnabled(bool(rec) and rec["state"] in ("interrupted", "failed", "cancelled", "rolled_back")
                                  and not busy)
        self.btn_keep.setEnabled(bool(rec) and rec["state"] in ("interrupted", "failed", "cancelled")
                                 and not rec.get("dismissed"))
        self.btn_undo.setToolTip("Wait for the current installation to finish" if busy and can_undo
                                 else self.btn_undo.toolTip())

    # ---- actions ------------------------------------------------------------------------------
    def _undo(self):
        rec = self.current()
        if rec is None:
            return
        lines = "\n".join("• " + describe_undo(u) for u in jr.undo_steps(rec))
        if rec["state"] == "finished":
            lines += f"\n• Uninstall {rec['name']} from {__app_name__}"
        if QMessageBox.question(self, "Undo These Changes", f"This will:\n\n{lines}\n\nContinue?") != QMessageBox.Yes:
            return
        problem = self.manager.rollback(rec["id"])
        if problem:
            QMessageBox.information(self, "Undo These Changes", problem)
        self._update_buttons()

    def _rolled_back(self, rec_id: str, ok: bool, message: str):
        self.fill(rec_id)
        self.banner.setText(("✓ " if ok else "✗ ") + html.escape(message)
                            + ("" if ok else " See the Output panel for details; you can try Undo again."))
        self.banner.show()

    def _retry(self):
        rec = self.current()
        if rec is None:
            return
        if rec["state"] != "rolled_back":
            self.manager.journal.dismiss(rec)
        self.manager.repair(rec["extension"])
        self.accept()

    def _keep(self):
        rec = self.current()
        if rec is not None:
            self.manager.journal.dismiss(rec)
            self.fill(rec["id"])
            self.banner.setText("The changes were kept. You can still undo them here later.")
            self.banner.show()


def describe_undo(step: dict) -> str:
    kind = step["kind"]
    if kind == "apt_remove":
        return "Remove system packages (apt): " + ", ".join(step["packages"])
    if kind == "dnf_remove":
        return "Remove system packages (dnf): " + ", ".join(step["packages"])
    if kind == "winget_uninstall":
        return f"Uninstall with winget: {step['id']}"
    if kind == "brew_uninstall":
        return "Uninstall with Homebrew: " + ", ".join(step["packages"])
    if kind == "brew_cask_uninstall":
        return "Uninstall app with Homebrew: " + ", ".join(step["packages"])
    if kind == "remove_paths":
        return "Delete: " + ", ".join(step["paths"])
    return kind
