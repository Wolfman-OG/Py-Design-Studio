"""Help → User Guide (F1): a window with the guide's pages, search, and a Keyboard Shortcuts page."""
import html
import os
import re

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImageReader, QKeySequence, QTextDocument
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QSplitter,
                               QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from pycode.help import guide

SHORTCUTS_PAGE = "shortcuts"
MAX_IMAGE_WIDTH = 640
EDITOR_KEYS = [
    ("Suggestions", "Ctrl+Space"), ("Accept AI suggestion / dismiss", "Tab / Esc"), ("Ask AI for a suggestion", "Alt+\\"),
    ("Find / Replace", "Ctrl+F / Ctrl+H"), ("Go to line", "Ctrl+G"), ("Comment lines", "Ctrl+/"),
    ("Select next match (multi-cursor)", "Ctrl+D"), ("Move line up / down", "Alt+↑ / Alt+↓"),
    ("Copy line up / down", "Shift+Alt+↑ / Shift+Alt+↓"), ("Delete line", "Ctrl+Shift+K"),
    ("Go to definition", "F12"), ("Find all references", "Shift+F12"), ("Rename symbol", "F2"),
    ("Format document", "Shift+Alt+F"), ("Fold / unfold", "Ctrl+Shift+[ / Ctrl+Shift+]"),
    ("Toggle breakpoint (or click the margin)", "F9"),
]
DESIGNER_KEYS = [("Undo / Redo", "Ctrl+Z / Ctrl+Y"), ("Delete the selected widget", "Delete"),
                 ("Duplicate the selected widget", "Ctrl+D"),
                 ("Free layout: move the selected widget 1 px (Shift: 8 px)", "Arrow keys"),
                 ("Other layouts: move earlier / later", "Arrow keys"),
                 ("Select the container", "Escape"), ("Event handler", "Double-click / Enter")]
TERMINAL_KEYS = [("Copy / paste in the terminal", "Ctrl+Shift+C / Ctrl+Shift+V"),
                 ("Stop the running program", "Ctrl+C")]


def open_help_from(widget, page: str, anchor: str = ""):
    """Open the User Guide from any panel or dialog (finds Py Design Studio's main window above it)."""
    w = widget
    while w is not None and not hasattr(w, "open_help"):
        w = w.parentWidget()
    if w is not None:
        w.open_help(page, anchor)


def help_button(owner, page: str, anchor: str = "", tip: str = "Help") -> QToolButton:
    """A small "?" button that opens the User Guide at a page."""
    btn = QToolButton(text="?")
    btn.setToolTip(f"{tip} (opens the User Guide)")
    btn.setAutoRaise(True)
    btn.clicked.connect(lambda: open_help_from(owner, page, anchor))
    return btn


def add_help_to_buttons(dialog, buttons, page: str, anchor: str = ""):
    """Add a Help button to a dialog's QDialogButtonBox."""
    from PySide6.QtWidgets import QDialogButtonBox
    buttons.addButton(QDialogButtonBox.Help)
    buttons.helpRequested.connect(lambda: open_help_from(dialog, page, anchor))


class HelpWindow(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self.setWindowTitle("Py Design Studio User Guide")
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.resize(1100, 760)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search the guide…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._search)
        self.list = QListWidget()
        self.list.itemClicked.connect(self._item_clicked)
        self.list.currentItemChanged.connect(lambda cur, _prev: cur and self._item_clicked(cur))
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.anchorClicked.connect(self._link)
        back = QToolButton(text="◀")
        back.setToolTip("Back")
        back.clicked.connect(self._back)
        self.title = QLabel()
        self.title.setObjectName("SidebarTitle")
        self.history: list[tuple[str, str]] = []
        self.current = ""

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self.search)
        ll.addWidget(self.list, 1)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.addWidget(back)
        top.addWidget(self.title, 1)
        rl.addLayout(top)
        rl.addWidget(self.view, 1)
        split = QSplitter()
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([280, 820])
        layout = QVBoxLayout(self)
        layout.addWidget(split)
        self._fill_pages()

    # ---- page list / search ----------------------------------------------------------------
    def _fill_pages(self):
        self.list.blockSignals(True)
        self.list.clear()
        for p in guide.pages():
            item = QListWidgetItem(p["title"])
            item.setData(Qt.UserRole, (p["file"], ""))
            self.list.addItem(item)
        item = QListWidgetItem("Keyboard Shortcuts")
        item.setData(Qt.UserRole, (SHORTCUTS_PAGE, ""))
        self.list.addItem(item)
        self.list.blockSignals(False)
        self._select_current()

    def _search(self, text: str):
        if not text.strip():
            self._fill_pages()
            return
        self.list.blockSignals(True)
        self.list.clear()
        results = guide.search(text)
        for r in results:
            where = f"{r['title']}" + (f" › {r['heading']}" if r["heading"] else "")
            item = QListWidgetItem(f"{where}\n{r['snippet']}")
            item.setToolTip(r["snippet"])
            item.setData(Qt.UserRole, (r["file"], guide.anchor_for(r["heading"]) if r["heading"] else ""))
            item.setSizeHint(QSize(0, 48))
            self.list.addItem(item)
        if not results:
            item = QListWidgetItem("No matches. Try fewer or different words.")
            item.setFlags(Qt.NoItemFlags)
            self.list.addItem(item)
        self.list.blockSignals(False)

    def _item_clicked(self, item):
        data = item.data(Qt.UserRole)
        if data:
            self.show_page(data[0], data[1])
            if self.search.text().strip():
                self.view.find(self.search.text().split()[0])

    def _select_current(self):
        for i in range(self.list.count()):
            data = self.list.item(i).data(Qt.UserRole)
            if data and data[0] == self.current:
                self.list.blockSignals(True)
                self.list.setCurrentRow(i)
                self.list.blockSignals(False)
                return

    # ---- showing a page ----------------------------------------------------------------------
    def show_page(self, file: str, anchor: str = "", remember: bool = True):
        if remember and self.current and (not self.history or self.history[-1][0] != self.current):
            self.history.append((self.current, ""))
        self.current = file
        if file == SHORTCUTS_PAGE:
            self.title.setText("Keyboard Shortcuts")
            self.view.document().setBaseUrl(QUrl())
            self.view.setHtml(self._shortcuts_html())
        else:
            page = next((p for p in guide.pages() if p["file"] == file), None)
            if not page:
                return
            self.title.setText(page["title"])
            self.view.setHtml(self._page_html(page))
        self._select_current()
        if anchor:
            self.view.scrollToAnchor(anchor)
        else:
            self.view.verticalScrollBar().setValue(0)

    def _page_html(self, page: dict) -> str:
        doc = QTextDocument()
        doc.setMarkdown(guide.read(page["file"]))
        text = doc.toHtml()
        folder = os.path.dirname(page["path"])

        def image(m):
            src = m.group(1)
            path = os.path.normpath(os.path.join(folder, src))
            width = MAX_IMAGE_WIDTH
            size = QImageReader(path).size()
            if size.isValid():
                width = min(size.width(), MAX_IMAGE_WIDTH)
            return f'<img src="{QUrl.fromLocalFile(path).toString()}" width="{width}"'
        text = re.sub(r'<img src="([^"]+)"', image, text)
        # anchors for headings, so links like page.md#run-configuration work
        text = re.sub(r"(<h[23][^>]*>)(.*?)(</h[23]>)",
                      lambda m: f'{m.group(1)}<a name="{guide.anchor_for(re.sub("<[^>]+>", "", m.group(2)))}"></a>'
                                f"{m.group(2)}{m.group(3)}", text, flags=re.S)
        return text

    def _shortcuts_html(self) -> str:
        rows = []

        def walk(menu, path):
            for act in menu.actions():
                if act.menu():
                    walk(act.menu(), path + [act.menu().title().replace("&", "")])
                elif not act.isSeparator() and not act.shortcut().isEmpty():
                    rows.append((" › ".join(path), act.text().replace("&", "").replace("…", ""),
                                 act.shortcut().toString(QKeySequence.NativeText)))
        for act in self.w.menuBar().actions():
            if act.menu():
                walk(act.menu(), [act.menu().title().replace("&", "")])
        out = ["<h1>Keyboard Shortcuts</h1>", "<h2>Menus</h2>", "<table cellpadding='4'>"]
        for menu, name, keys in rows:
            out.append(f"<tr><td><b>{html.escape(keys)}</b></td><td>{html.escape(name)}</td>"
                       f"<td style='color:gray'>{html.escape(menu)}</td></tr>")
        out.append("</table><h2>In the editor</h2><table cellpadding='4'>")
        for name, keys in EDITOR_KEYS:
            out.append(f"<tr><td><b>{html.escape(keys)}</b></td><td>{html.escape(name)}</td></tr>")
        out.append("</table><h2>In Py Design Studio's designer</h2><table cellpadding='4'>")
        for name, keys in DESIGNER_KEYS:
            out.append(f"<tr><td><b>{html.escape(keys)}</b></td><td>{html.escape(name)}</td></tr>")
        out.append("</table><h2>In the terminal</h2><table cellpadding='4'>")
        for name, keys in TERMINAL_KEYS:
            out.append(f"<tr><td><b>{html.escape(keys)}</b></td><td>{html.escape(name)}</td></tr>")
        out.append("</table><p>On macOS, Ctrl is ⌘ for most shortcuts.</p>")
        return "".join(out)

    # ---- links ---------------------------------------------------------------------------------
    def _link(self, url: QUrl):
        if url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)
            return
        target = url.toString()
        if target.startswith("#"):
            self.view.scrollToAnchor(target[1:])
            return
        name = os.path.basename(url.path() or target.split("#")[0])
        if name.endswith(".md"):
            self.show_page(name, url.fragment())

    def _back(self):
        if self.history:
            file, anchor = self.history.pop()
            self.show_page(file, anchor, remember=False)
