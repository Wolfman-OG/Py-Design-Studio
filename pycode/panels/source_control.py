"""Source Control sidebar (Ctrl+Shift+G): changes, staging, commit, push/pull, branch."""
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QMenu, QPlainTextEdit, QPushButton, QStackedWidget,
                               QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

LETTERS = {"M": ("M", "#e2c08d", "Modified"), "A": ("A", "#73c991", "Added"), "D": ("D", "#c74e39", "Deleted"),
           "R": ("R", "#73c991", "Renamed"), "C": ("C", "#73c991", "Copied"), "?": ("U", "#73c991", "Untracked"),
           "U": ("!", "#f14c4c", "Conflict"), "T": ("T", "#e2c08d", "Type changed")}


class SourceControlPanel(QWidget):
    open_diff = Signal(object, bool)       # FileChange, staged?
    open_file = Signal(str)
    clone_requested = Signal()
    publish_requested = Signal()
    sign_in_requested = Signal()

    def __init__(self, scm, account, parent=None):
        super().__init__(parent)
        self.scm = scm
        self.account = account

        title = QLabel("SOURCE CONTROL")
        title.setObjectName("SidebarTitle")
        refresh = QToolButton(text="⟳", toolTip="Refresh")
        refresh.clicked.connect(scm.refresh)
        more = QToolButton(text="⋯", toolTip="More actions")
        more.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(more)
        menu.addAction("Pull", scm.pull)
        menu.addAction("Push", scm.push)
        menu.addAction("Fetch", scm.fetch)
        menu.addSeparator()
        menu.addAction("Stage All Changes", scm.stage_all)
        menu.addAction("Unstage All", scm.unstage_all)
        menu.addSeparator()
        menu.addAction("Create Branch…", lambda: scm.create_branch())
        menu.addAction("Publish to GitHub…", self.publish_requested)
        more.setMenu(menu)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 4, 0)
        top.addWidget(title, 1)
        top.addWidget(refresh)
        top.addWidget(more)
        from pycode.help.viewer import help_button
        top.addWidget(help_button(self, "07-git-and-github.md"))

        # ---- repo page ----
        self.branch_label = QLabel()
        self.branch_label.setObjectName("PhaseNote")
        self.message = QPlainTextEdit()
        self.message.setPlaceholderText("Message (Ctrl+Enter to commit)")
        self.message.setFixedHeight(64)
        QShortcut(QKeySequence("Ctrl+Return"), self.message, activated=self._commit)

        self.commit_btn = QToolButton(text="✓  Commit")
        self.commit_btn.setPopupMode(QToolButton.MenuButtonPopup)
        self.commit_btn.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.commit_btn.setSizePolicy(self.commit_btn.sizePolicy().horizontalPolicy().Expanding,
                                      self.commit_btn.sizePolicy().verticalPolicy())
        self.commit_btn.clicked.connect(self._commit)
        cmenu = QMenu(self.commit_btn)
        cmenu.addAction("Commit", self._commit)
        cmenu.addAction("Commit && Push", lambda: self._commit(push=True))
        cmenu.addAction("Commit All (stage everything)", lambda: self._commit(stage_everything=True))
        self.commit_btn.setMenu(cmenu)
        self.sync_btn = QPushButton("⇅ Sync")
        self.sync_btn.setToolTip("Pull from GitHub, then push your commits")
        self.sync_btn.clicked.connect(scm.sync)
        buttons = QHBoxLayout()
        buttons.addWidget(self.commit_btn, 1)
        buttons.addWidget(self.sync_btn)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.setRootIsDecorated(True)
        self.tree.setIndentation(10)
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.itemDoubleClicked.connect(self._double_clicked)

        self.stage_btn = QPushButton("+ Stage")
        self.unstage_btn = QPushButton("− Unstage")
        self.discard_btn = QPushButton("↶ Discard")
        self.stage_btn.clicked.connect(lambda: self.scm.stage([c.path for c, _ in self._selected()]))
        self.unstage_btn.clicked.connect(lambda: self.scm.unstage([c.path for c, s in self._selected() if s]))
        self.discard_btn.clicked.connect(lambda: self.scm.discard([c for c, s in self._selected() if not s]))
        row = QHBoxLayout()
        for b in (self.stage_btn, self.unstage_btn, self.discard_btn):
            row.addWidget(b)

        repo = QWidget()
        rl = QVBoxLayout(repo)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.branch_label)
        rl.addWidget(self.message)
        rl.addLayout(buttons)
        rl.addWidget(self.tree, 1)
        rl.addLayout(row)

        # ---- not-a-repo page ----
        empty = QWidget()
        el = QVBoxLayout(empty)
        self.empty_note = QLabel()
        self.empty_note.setWordWrap(True)
        self.init_btn = QPushButton("Initialize Repository")
        self.init_btn.clicked.connect(lambda: scm.init())
        publish = QPushButton("Publish to GitHub…")
        publish.clicked.connect(self.publish_requested)
        clone = QPushButton("Clone Repository…")
        clone.clicked.connect(self.clone_requested)
        for w in (self.empty_note, self.init_btn, publish, clone):
            el.addWidget(w)
        el.addStretch()

        self.pages = QStackedWidget()
        self.pages.addWidget(empty)
        self.pages.addWidget(repo)

        self.account_label = QLabel()
        self.account_label.setObjectName("PhaseNote")
        self.account_label.setWordWrap(True)
        self.sign_in_btn = QPushButton("Sign in to GitHub…")
        self.sign_in_btn.clicked.connect(self.sign_in_requested)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 4)
        layout.addLayout(top)
        layout.addWidget(self.pages, 1)
        layout.addWidget(self.account_label)
        layout.addWidget(self.sign_in_btn)

        scm.status_changed.connect(self.show_status)
        scm.busy_changed.connect(self._busy)
        account.changed.connect(self._update_account)
        self._update_account()
        self.show_status(scm.status)

    # ---- display -------------------------------------------------------------------
    def _update_account(self):
        if self.account.signed_in:
            self.account_label.setText(f"GitHub: signed in as {self.account.username}")
            self.sign_in_btn.hide()
        else:
            self.account_label.setText("GitHub: not signed in (needed to push, pull private repos and publish).")
            self.sign_in_btn.show()

    def show_status(self, st):
        if not self.scm.available:
            self.empty_note.setText("Git isn't installed. Source Control needs it. Use the Install Git button "
                                    "in the bar above the editor, or the Extensions panel (Tools → Git).")
            self.init_btn.setEnabled(False)
            self.pages.setCurrentIndex(0)
            return
        if not st.is_repo:
            self.empty_note.setText("Open a folder to use Source Control." if not self.scm.folder else
                                    "This folder isn't a Git repository yet.")
            self.init_btn.setEnabled(bool(self.scm.folder))
            self.pages.setCurrentIndex(0)
            return
        self.pages.setCurrentIndex(1)
        branch = st.branch or "(detached)"
        sync = ""
        if st.upstream:
            sync = f"   ↑{st.ahead} ↓{st.behind}"
        elif st.remote_url:
            sync = "   (not pushed yet)"
        remote = "" if st.remote_url else "   · no GitHub remote"
        self.branch_label.setText(f"⎇ {branch}{sync}{remote}")
        self.sync_btn.setText(f"⇅ Sync {('↑' + str(st.ahead)) if st.ahead else ''}{(' ↓' + str(st.behind)) if st.behind else ''}".strip())
        self.tree.clear()
        groups = (("MERGE CONFLICTS", st.conflicts, False), ("STAGED CHANGES", st.staged, True),
                  ("CHANGES", st.unstaged, False))
        for title, changes, staged in groups:
            if not changes and title != "CHANGES":
                continue
            group = QTreeWidgetItem([f"{title}  ({len(changes)})", ""])
            font = group.font(0)
            font.setBold(True)
            group.setFont(0, font)
            group.setFlags(group.flags() & ~Qt.ItemIsSelectable)
            self.tree.addTopLevelItem(group)
            for change in sorted(changes, key=lambda c: c.path.lower()):
                code = change.index if staged else change.work
                if change.conflicted:
                    code = "U"
                letter, color, tip = LETTERS.get(code, (code, "#cccccc", code))
                folder, name = os.path.split(change.path)
                item = QTreeWidgetItem([f"{name}   {folder}" if folder else name, letter])
                item.setForeground(1, QColor(color))
                item.setForeground(0, QColor(color) if code in ("D",) else item.foreground(0))
                item.setToolTip(0, f"{change.path} — {tip}" + (f" (from {change.orig_path})" if change.orig_path else ""))
                item.setData(0, Qt.UserRole, (change, staged))
                group.addChild(item)
            group.setExpanded(True)
        self.tree.resizeColumnToContents(1)
        self.tree.setColumnWidth(0, max(160, self.tree.viewport().width() - 40))
        if not st.changes:
            self.tree.addTopLevelItem(QTreeWidgetItem(["No changes. Everything is committed. ✓", ""]))

    def _busy(self, busy: bool, text: str):
        for w in (self.commit_btn, self.sync_btn, self.stage_btn, self.unstage_btn, self.discard_btn):
            w.setEnabled(not busy)
        if busy:
            self.branch_label.setText(text)

    # ---- actions ------------------------------------------------------------------------
    def _selected(self):
        out = []
        for item in self.tree.selectedItems():
            data = item.data(0, Qt.UserRole)
            if data:
                out.append(data)
        return out

    def _commit(self, push: bool = False, stage_everything: bool = False):
        text = self.message.toPlainText().strip()
        self.scm.commit(text, push=push, stage_everything=stage_everything, then=self.message.clear)

    def _double_clicked(self, item, _col):
        data = item.data(0, Qt.UserRole)
        if data:
            self.open_diff.emit(*data)

    def _context_menu(self, pos):
        item = self.tree.itemAt(pos)
        data = item.data(0, Qt.UserRole) if item else None
        if not data:
            return
        if item not in self.tree.selectedItems():
            self.tree.setCurrentItem(item)
        change, staged = data
        sel = self._selected()
        menu = QMenu(self)
        menu.addAction("Open Changes (diff)", lambda: self.open_diff.emit(change, staged))
        if change.work != "D":
            menu.addAction("Open File", lambda: self.open_file.emit(os.path.join(self.scm.root, change.path)))
        menu.addSeparator()
        if staged:
            menu.addAction("Unstage", lambda: self.scm.unstage([c.path for c, s in sel if s]))
        else:
            menu.addAction("Stage", lambda: self.scm.stage([c.path for c, _ in sel]))
            menu.addAction("Discard Changes", lambda: self.scm.discard([c for c, s in sel if not s]))
        menu.exec(self.tree.viewport().mapToGlobal(pos))
