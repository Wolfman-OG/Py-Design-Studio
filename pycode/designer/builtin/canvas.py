"""The design canvas: the form drawn with real widgets, under a transparent overlay that handles selection,
drag and drop (from the palette and to move widgets), resizing, the keyboard and the right-click menu."""
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QMenu, QPlainTextEdit, QProgressBar, QPushButton, QRadioButton,
                               QSizePolicy, QSlider, QSpinBox, QVBoxLayout, QWidget)

from pycode.designer.builtin import model as M

MIME = "application/x-pycode-widget"
SNAP = 8
ACCENT = QColor("#0e7fd8")


@dataclass
class Target:
    container: int            # uid of the container
    mode: str                 # "index" | "cell" | "row" | "pos"
    index: int = 0
    row: int = 0
    col: int = 0
    x: int = 0
    y: int = 0
    rect: QRect = None        # drop indicator, canvas coordinates
    line: bool = False        # draw as a line (linear layouts)
    guides: list = None       # alignment guides (free layout): [(x1, y1, x2, y2)] in canvas coordinates


GUIDE_REACH = 6


def align(raw_x: int, raw_y: int, w: int, h: int, others: list, grid_x: int, grid_y: int):
    """Snap a w×h box near (raw_x, raw_y) to the other widgets' left/centre/right and top/middle/bottom.
    Returns (x, y, guides); without a match each axis keeps its grid position."""
    best_x = best_y = None
    for g in others:
        for edge, offset in ((g.left(), 0), (g.left() + g.width() // 2, w // 2), (g.left() + g.width(), w),
                             (g.left() + g.width() + SNAP, 0)):
            d = abs(raw_x + offset - edge)
            if d <= GUIDE_REACH and (best_x is None or d < best_x[0]):
                best_x = (d, edge - offset, edge)
        for edge, offset in ((g.top(), 0), (g.top() + g.height() // 2, h // 2), (g.top() + g.height(), h),
                             (g.top() + g.height() + SNAP, 0)):
            d = abs(raw_y + offset - edge)
            if d <= GUIDE_REACH and (best_y is None or d < best_y[0]):
                best_y = (d, edge - offset, edge)
    x = max(0, best_x[1]) if best_x else grid_x
    y = max(0, best_y[1]) if best_y else grid_y
    guides = []
    if best_x:
        top = min([y] + [g.top() for g in others if best_x[2] in (g.left(), g.left() + g.width() // 2,
                                                                 g.left() + g.width(), g.left() + g.width() + SNAP)])
        bottom = max([y + h] + [g.top() + g.height() for g in others])
        guides.append((best_x[2], top - 4, best_x[2], bottom + 4))
    if best_y:
        left = min([x] + [g.left() for g in others])
        right = max([x + w] + [g.left() + g.width() for g in others])
        guides.append((left - 4, best_y[2], right + 4, best_y[2]))
    return x, y, guides


class SpacerWidget(QWidget):
    def __init__(self, horizontal: bool, parent=None):
        super().__init__(parent)
        self.horizontal = horizontal
        if horizontal:
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.setMinimumSize(40, 16)
        else:
            self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
            self.setMinimumSize(16, 24)

    def sizeHint(self):
        return QSize(40, 16) if self.horizontal else QSize(16, 40)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setPen(QPen(QColor("#3b8eea"), 1, Qt.DashLine))
        r = self.rect().adjusted(2, 2, -2, -2)
        if self.horizontal:
            y = r.center().y()
            p.drawLine(r.left(), y, r.right(), y)
            p.drawLine(r.left(), y - 4, r.left(), y + 4)
            p.drawLine(r.right(), y - 4, r.right(), y + 4)
        else:
            x = r.center().x()
            p.drawLine(x, r.top(), x, r.bottom())
            p.drawLine(x - 4, r.top(), x + 4, r.top())
            p.drawLine(x - 4, r.bottom(), x + 4, r.bottom())


def make_layout(kind: str):
    return {"vbox": QVBoxLayout, "hbox": QHBoxLayout, "grid": QGridLayout}.get(kind, lambda: None)()


def build_widget(node: M.Node, live: bool = False) -> QWidget:
    """A real widget that looks like the node (also used by Preview with live=True)."""
    k, p = node.kind, node.props
    if k == "Label":
        w = QLabel(str(p.get("text", "")))
    elif k == "Button":
        w = QPushButton(str(p.get("text", "")))
    elif k == "CheckBox":
        w = QCheckBox(str(p.get("text", "")))
        w.setChecked(bool(p.get("checked")))
    elif k == "RadioButton":
        w = QRadioButton(str(p.get("text", "")))
        w.setChecked(bool(p.get("checked")))
    elif k == "TextField":
        w = QLineEdit(str(p.get("text", "")))
        w.setPlaceholderText(str(p.get("placeholder", "")))
    elif k == "TextArea":
        w = QPlainTextEdit(str(p.get("text", "")))
        w.setPlaceholderText(str(p.get("placeholder", "")))
    elif k in ("ComboBox", "ListBox"):
        w = QComboBox() if k == "ComboBox" else QListWidget()
        w.addItems([str(i) for i in p.get("items", [])])
    elif k == "SpinBox":
        w = QSpinBox()
        w.setRange(int(p.get("minimum", 0)), int(p.get("maximum", 100)))
        w.setValue(int(p.get("value", 0)))
    elif k == "Slider":
        w = QSlider(Qt.Vertical if p.get("orientation") == "vertical" else Qt.Horizontal)
        w.setRange(int(p.get("minimum", 0)), int(p.get("maximum", 100)))
        w.setValue(int(p.get("value", 0)))
    elif k == "ProgressBar":
        w = QProgressBar()
        w.setRange(int(p.get("minimum", 0)), int(p.get("maximum", 100)))
        w.setValue(int(p.get("value", 0)))
    elif k == "Spacer":
        w = SpacerWidget(p.get("orientation") == "horizontal")
        if live:
            w.setVisible(True)
    elif k == "GroupBox":
        w = QGroupBox(str(p.get("title", "")))
    elif k in ("Panel", "Window"):
        w = QFrame()
        if not live and k == "Panel":
            w.setObjectName("DesignPanel")
            w.setStyleSheet("#DesignPanel { border: 1px dashed #7a8ca3; }")
    else:
        w = QLabel(f"  {node.native or 'Widget'}  {node.name}  ")
        w.setStyleSheet("background:#e8e8e8; color:#444; border:1px solid #999;")
        w.setToolTip("This widget isn't editable in Py Design Studio's designer, but it's kept as it is.")
    if p.get("tooltip"):
        w.setToolTip(str(p["tooltip"]))
    if p.get("enabled") is False:
        w.setEnabled(False)
    return w


def default_size(node: M.Node) -> tuple[int, int]:
    return M.KINDS.get(node.kind, (None, None, None, None, (120, 30)))[4]


class FormRenderer:
    """Builds the widget tree for a form. Keeps uid → widget and uid → content (where children go)."""

    def __init__(self, live: bool = False):
        self.live = live
        self.widgets: dict[int, QWidget] = {}
        self.contents: dict[int, QWidget] = {}

    def build(self, node: M.Node) -> QWidget:
        w = build_widget(node, self.live)
        w.setProperty("uid", node.uid)
        self.widgets[node.uid] = w
        if node.kind in M.CONTAINERS:
            self.contents[node.uid] = w
            self._fill(w, node)
        elif node.kind == "Unknown" and node.cell and "w" in node.cell:
            w.resize(node.cell["w"], node.cell["h"])
        return w

    def _fill(self, content: QWidget, node: M.Node):
        if node.layout == "free":
            right = bottom = 0
            for c in node.children:
                cw = self.build(c)
                cw.setParent(content)
                dw, dh = default_size(c)
                x, y = c.cell.get("x", 10), c.cell.get("y", 10)
                ww, hh = c.cell.get("w", dw), c.cell.get("h", dh)
                cw.setGeometry(x, y, ww, hh)
                right, bottom = max(right, x + ww), max(bottom, y + hh)
            content.setMinimumSize(max(right + 20, 120), max(bottom + 20, 80))
            return
        lay = make_layout(node.layout)
        content.setLayout(lay)
        if node.kind == "Panel":
            lay.setContentsMargins(6, 6, 6, 6)
        if node.props.get("spacing") is not None:
            lay.setSpacing(int(node.props["spacing"]))
        for c in node.children:
            cw = self.build(c)
            if node.layout == "grid":
                lay.addWidget(cw, c.cell.get("row", 0), c.cell.get("col", 0), c.cell.get("rowspan", 1),
                              c.cell.get("colspan", 1))
            else:
                lay.addWidget(cw)
        if node.layout == "grid" and node.children:
            # rows keep their natural height (like Qt's form layouts and XAML "Auto" rows); spare room goes below
            last = max(c.cell.get("row", 0) + c.cell.get("rowspan", 1) for c in node.children)
            if not any(c.kind in ("Spacer", "TextArea", "ListBox")
                       for c in node.children):
                lay.setRowStretch(last, 1)
            for col in range(max(c.cell.get("col", 0) + c.cell.get("colspan", 1) for c in node.children)):
                lay.setColumnStretch(col, 1)
        if not node.children and not self.live:
            hint = QLabel("Drop widgets here")
            hint.setAlignment(Qt.AlignCenter)
            hint.setStyleSheet("color:#8a8a8a; font-style:italic;")
            hint.setMinimumSize(120, 50)
            if node.layout == "grid":
                lay.addWidget(hint, 0, 0)
            else:
                lay.addWidget(hint)


class Overlay(QWidget):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.c = canvas
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)

    def paintEvent(self, _e):
        p = QPainter(self)
        c = self.c
        sel = c.selected_rect()
        if sel is not None:
            p.setPen(QPen(ACCENT, 2))
            p.drawRect(sel.adjusted(-1, -1, 0, 0))
            if c.resizable_selected():
                p.fillRect(c.handle_rect(), ACCENT)
        if c.resize_preview is not None:
            p.setPen(QPen(ACCENT, 1, Qt.DashLine))
            p.drawRect(c.resize_preview)
        t = c.target
        if t is not None and t.rect is not None:
            if t.line:
                p.setPen(QPen(ACCENT, 3))
                r = t.rect
                if r.width() >= r.height():
                    p.drawLine(r.left(), r.center().y(), r.right(), r.center().y())
                else:
                    p.drawLine(r.center().x(), r.top(), r.center().x(), r.bottom())
            else:
                p.setPen(QPen(ACCENT, 2, Qt.DashLine))
                p.fillRect(t.rect, QColor(14, 127, 216, 40))
                p.drawRect(t.rect)
            for x1, y1, x2, y2 in t.guides or []:
                p.setPen(QPen(QColor("#e83e8c"), 1))
                p.drawLine(x1, y1, x2, y2)

    # ---- mouse ----------------------------------------------------------------------------
    def mousePressEvent(self, e):
        self.setFocus()
        self.c.press(e.position().toPoint(), e.button())

    def mouseMoveEvent(self, e):
        self.c.move(e.position().toPoint(), e.buttons())

    def mouseReleaseEvent(self, e):
        self.c.release(e.position().toPoint())

    def mouseDoubleClickEvent(self, e):
        uid = self.c.uid_at(e.position().toPoint())
        if uid:
            self.c.activated.emit(uid)

    def contextMenuEvent(self, e):
        self.c.context_menu(e.pos(), e.globalPos())

    def keyPressEvent(self, e):
        if not self.c.key(e):
            super().keyPressEvent(e)

    # ---- drops from the palette -------------------------------------------------------------
    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasFormat(MIME):
            self.c.target = self.c.drop_target(e.position().toPoint())
            self.update()
            e.acceptProposedAction()

    def dragLeaveEvent(self, _e):
        self.c.target = None
        self.update()

    def dropEvent(self, e):
        kind = bytes(e.mimeData().data(MIME)).decode()
        t = self.c.drop_target(e.position().toPoint())
        self.c.target = None
        if t:
            self.c.insert_new.emit(kind, t)
        e.acceptProposedAction()
        self.update()


class FormCanvas(QWidget):
    selection_changed = Signal(int)
    activated = Signal(int)                 # double-click
    insert_new = Signal(str, object)        # kind, Target
    move_node = Signal(int, object)         # uid, Target
    resize_node = Signal(int, int, int, int, int)   # uid, x, y, w, h (free layout) — root: 0, 0, w, h
    delete_node = Signal(int)
    duplicate_node = Signal(int)
    reorder_node = Signal(int, int)         # uid, -1 | +1
    nudge_node = Signal(int, int, int)      # uid, dx, dy (free layout)
    relayout = Signal(int, str)             # container uid, layout
    add_handler = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.form: M.Form | None = None
        self.r = FormRenderer()
        self.frame: QFrame | None = None
        self.title: QLabel | None = None
        self.selected = 0
        self.target: Target | None = None
        self.resize_preview: QRect | None = None
        self._press: QPoint | None = None
        self._drag_uid = 0
        self._resizing = False
        self.overlay = Overlay(self)

    # ---- building ----------------------------------------------------------------------------
    def set_form(self, form: M.Form, selected: int = 0):
        self.form = form
        if self.frame is not None:
            self.frame.hide()
            self.frame.deleteLater()
        self.r = FormRenderer()
        self.frame = QFrame(self)
        self.frame.setObjectName("FormFrame")
        self.frame.setStyleSheet("#FormFrame { border: 1px solid #6b7b8c; background: palette(window); }"
                                 "#FormTitle { background: #3c6e9e; color: white; padding: 4px 8px; }")
        fl = QVBoxLayout(self.frame)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)
        self.title = QLabel(str(form.root.props.get("title") or form.root.name))
        self.title.setObjectName("FormTitle")
        fl.addWidget(self.title)
        body = self.r.build(form.root)
        body.setAutoFillBackground(True)
        if form.root.layout != "free" and body.layout() is not None:
            body.layout().setContentsMargins(12, 12, 12, 12)
        fl.addWidget(body, 1)
        w = int(form.root.props.get("width") or 420)
        h = int(form.root.props.get("height") or 300)
        self.frame.move(24, 24)
        self.frame.resize(max(w, self.frame.minimumSizeHint().width()), max(h, self.frame.minimumSizeHint().height()))
        self.frame.show()
        self.selected = selected if form.find(selected) else form.root.uid
        self._resize_self()
        self.overlay.raise_()
        self.overlay.update()
        self.selection_changed.emit(self.selected)

    def _resize_self(self):
        size = QSize(self.frame.x() + self.frame.width() + 60, self.frame.y() + self.frame.height() + 60)
        self.setMinimumSize(size)
        self.overlay.setGeometry(0, 0, max(size.width(), self.width()), max(size.height(), self.height()))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.overlay.setGeometry(self.rect())

    # ---- geometry helpers -------------------------------------------------------------------------
    def widget_rect(self, uid: int) -> QRect | None:
        if self.form and uid == self.form.root.uid:
            return self.frame.geometry()
        w = self.r.widgets.get(uid)
        if w is None or not w.isVisible():
            return None
        return QRect(w.mapTo(self, QPoint(0, 0)), w.size())

    def selected_rect(self):
        return self.widget_rect(self.selected) if self.selected else None

    def parent_layout(self, uid: int) -> str:
        node = self.form.find(uid) if self.form else None
        parent = self.form.parent_of(node) if node else None
        return parent.layout if parent else ""

    def resizable_selected(self) -> bool:
        if not self.form or not self.selected:
            return False
        return self.selected == self.form.root.uid or self.parent_layout(self.selected) == "free"

    def handle_rect(self) -> QRect:
        r = self.selected_rect() or QRect()
        return QRect(r.right() - 4, r.bottom() - 4, 9, 9)

    def uid_at(self, pos: QPoint) -> int:
        if self.frame is None:
            return 0
        fpos = self.frame.mapFrom(self, pos)
        if not self.frame.rect().contains(fpos):
            return 0
        w = self.frame.childAt(fpos)
        while w is not None and w is not self.frame:
            uid = w.property("uid")
            if uid:
                return int(uid)
            w = w.parentWidget()
        return self.form.root.uid

    # ---- drop targets ------------------------------------------------------------------------------
    def drop_target(self, pos: QPoint, moving: int = 0) -> Target | None:
        uid = self.uid_at(pos)
        if not uid:
            return None
        node = self.form.find(uid)
        moving_node = self.form.find(moving) if moving else None
        # the container under the mouse: the widget itself if it's a container, otherwise its parent
        while node is not None and (node.kind not in M.CONTAINERS or node is moving_node or
                                    (moving_node is not None and node in list(moving_node.walk()))):
            node = self.form.parent_of(node)
        if node is None:
            return None
        content = self.r.contents.get(node.uid)
        if content is None:
            return None
        local = content.mapFrom(self, pos)
        kids = [(c, self.r.widgets.get(c.uid)) for c in node.children if c is not moving_node]
        kids = [(c, w) for c, w in kids if w is not None]
        origin = content.mapTo(self, QPoint(0, 0))
        if node.layout in ("vbox", "hbox"):
            vertical = node.layout == "vbox"
            idx = sum(1 for _, w in kids if (w.geometry().center().y() if vertical else w.geometry().center().x())
                      < (local.y() if vertical else local.x()))
            real_index = idx if moving_node is None else self._index_with(node, kids, idx)
            if vertical:
                y = kids[idx - 1][1].geometry().bottom() + 3 if idx > 0 else (kids[0][1].geometry().top() - 3 if kids else 8)
                if idx < len(kids) and idx > 0:
                    y = (kids[idx - 1][1].geometry().bottom() + kids[idx][1].geometry().top()) // 2
                rect = QRect(origin.x() + 6, origin.y() + y - 1, max(content.width() - 12, 40), 3)
            else:
                x = kids[idx - 1][1].geometry().right() + 3 if idx > 0 else (kids[0][1].geometry().left() - 3 if kids else 8)
                if idx < len(kids) and idx > 0:
                    x = (kids[idx - 1][1].geometry().right() + kids[idx][1].geometry().left()) // 2
                rect = QRect(origin.x() + x - 1, origin.y() + 6, 3, max(content.height() - 12, 24))
            return Target(node.uid, "index", index=real_index, rect=rect, line=True)
        if node.layout == "grid":
            cols, rows = {}, {}
            for c, w in kids:
                g = w.geometry()
                cols.setdefault(c.cell.get("col", 0), [g.left(), g.right()])
                cols[c.cell.get("col", 0)] = [min(cols[c.cell.get("col", 0)][0], g.left()),
                                               max(cols[c.cell.get("col", 0)][1], g.right())]
                rows.setdefault(c.cell.get("row", 0), [g.top(), g.bottom()])
                rows[c.cell.get("row", 0)] = [min(rows[c.cell.get("row", 0)][0], g.top()),
                                               max(rows[c.cell.get("row", 0)][1], g.bottom())]
            col = next((k for k, (a, b) in sorted(cols.items()) if local.x() <= b + 3), (max(cols) + 1) if cols else 0)
            if cols and col == max(cols):   # the right-hand fifth of the last column starts a new column
                a, b = cols[col]
                if local.x() > b - max(24, (b - a) // 5):
                    col += 1
            row = next((k for k, (a, b) in sorted(rows.items()) if local.y() <= b + 3), (max(rows) + 1) if rows else 0)
            occupied = any(c.cell.get("row", 0) == row and c.cell.get("col", 0) == col for c, _ in kids)
            x0, x1 = cols.get(col, [max([b for _, b in cols.values()] or [0]) + 6, max([b for _, b in cols.values()] or [0]) + 90])
            y0, y1 = rows.get(row, [max([b for _, b in rows.values()] or [0]) + 6, max([b for _, b in rows.values()] or [0]) + 30])
            if occupied:
                rect = QRect(origin.x() + 6, origin.y() + y0 - 3, max(content.width() - 12, 40), 3)
                return Target(node.uid, "row", row=row, col=col, rect=rect, line=True)
            rect = QRect(origin.x() + x0, origin.y() + y0, max(x1 - x0, 40), max(y1 - y0, 20))
            return Target(node.uid, "cell", row=row, col=col, rect=rect)
        # free: snap to the 8-px grid, or to the edges and centres of the other widgets (alignment guides)
        w, h = default_size(moving_node) if moving_node else (110, 30)
        if moving_node is not None and moving_node.cell.get("w"):
            w, h = moving_node.cell["w"], moving_node.cell["h"]
        raw_x, raw_y = max(0, local.x() - 10), max(0, local.y() - 10)
        x, y = round(raw_x / SNAP) * SNAP, round(raw_y / SNAP) * SNAP
        x, y, guides = align(raw_x, raw_y, w, h, [g.geometry() for _, g in kids], x, y)
        lines = [(origin.x() + a, origin.y() + b, origin.x() + c, origin.y() + d) for a, b, c, d in guides]
        return Target(node.uid, "pos", x=x, y=y, rect=QRect(origin.x() + x, origin.y() + y, w, h), guides=lines)

    def _index_with(self, node, kids_without, idx):
        """Index in node.children (which still contains the moving node) for an index among the others."""
        if idx >= len(kids_without):
            return len(node.children)
        return node.children.index(kids_without[idx][0])

    # ---- interaction ----------------------------------------------------------------------------------
    def select(self, uid: int):
        self.selected = uid
        self.overlay.update()
        self.selection_changed.emit(uid)

    def press(self, pos: QPoint, button):
        if self.resizable_selected() and self.handle_rect().adjusted(-3, -3, 3, 3).contains(pos):
            self._resizing = True
            self._press = pos
            return
        uid = self.uid_at(pos)
        if not uid:
            return
        self.select(uid)
        if button == Qt.LeftButton and uid != self.form.root.uid:
            self._press, self._drag_uid = pos, uid

    def move(self, pos: QPoint, buttons):
        if self._resizing:
            r = self.selected_rect()
            self.resize_preview = QRect(r.topLeft(), QPoint(max(pos.x(), r.left() + 20), max(pos.y(), r.top() + 16)))
            self.overlay.update()
            return
        if self._press is not None and buttons & Qt.LeftButton and self._drag_uid:
            if (pos - self._press).manhattanLength() > 6:
                self.target = self.drop_target(pos, moving=self._drag_uid)
                self.overlay.update()
        elif self.resizable_selected() and self.handle_rect().adjusted(-3, -3, 3, 3).contains(pos):
            self.overlay.setCursor(Qt.SizeFDiagCursor)
        else:
            self.overlay.unsetCursor()

    def release(self, pos: QPoint):
        if self._resizing:
            self._resizing = False
            r = self.resize_preview
            self.resize_preview = None
            if r is not None:
                if self.selected == self.form.root.uid:
                    title_h = self.title.height() if self.title else 0
                    self.resize_node.emit(self.selected, 0, 0, round(r.width() / SNAP) * SNAP,
                                          round((r.height() - title_h) / SNAP) * SNAP + title_h)
                else:
                    node = self.form.find(self.selected)
                    self.resize_node.emit(self.selected, node.cell.get("x", 0), node.cell.get("y", 0),
                                          max(16, round(r.width() / SNAP) * SNAP), max(12, round(r.height() / SNAP) * SNAP))
            self.overlay.update()
            return
        if self.target is not None and self._drag_uid:
            self.move_node.emit(self._drag_uid, self.target)
        self.target = None
        self._press, self._drag_uid = None, 0
        self.overlay.update()

    def key(self, e) -> bool:
        uid = self.selected
        if not uid or not self.form:
            return False
        root = uid == self.form.root.uid
        k, mod = e.key(), e.modifiers()
        if k in (Qt.Key_Delete, Qt.Key_Backspace) and not root:
            self.delete_node.emit(uid)
        elif k == Qt.Key_D and mod & Qt.ControlModifier and not root:
            self.duplicate_node.emit(uid)
        elif k in (Qt.Key_Return, Qt.Key_Enter) and not root:
            self.activated.emit(uid)
        elif k == Qt.Key_Escape:
            parent = self.form.parent_of(self.form.find(uid))
            if parent:
                self.select(parent.uid)
        elif k in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right) and not root:
            step = SNAP if mod & Qt.ShiftModifier else 1
            if self.parent_layout(uid) == "free":
                dx = {Qt.Key_Left: -step, Qt.Key_Right: step}.get(k, 0)
                dy = {Qt.Key_Up: -step, Qt.Key_Down: step}.get(k, 0)
                self.nudge_node.emit(uid, dx, dy)
            else:
                self.reorder_node.emit(uid, -1 if k in (Qt.Key_Up, Qt.Key_Left) else 1)
        else:
            return False
        return True

    def context_menu(self, pos: QPoint, global_pos: QPoint):
        uid = self.uid_at(pos)
        if not uid:
            return
        self.select(uid)
        node = self.form.find(uid)
        root = uid == self.form.root.uid
        menu = QMenu(self)
        if node.kind not in ("Spacer", "Unknown", "Panel", "GroupBox", "Window"):
            menu.addAction("Add Event Handler…", lambda: self.add_handler.emit(uid))
            menu.addSeparator()
        if node.kind in M.CONTAINERS:
            lay = menu.addMenu("Layout")
            for key, label in M.LAYOUT_LABELS.items():
                act = lay.addAction(label, lambda k=key: self.relayout.emit(uid, k))
                act.setCheckable(True)
                act.setChecked(node.layout == key)
        if not root:
            menu.addAction("Move Up / Left", lambda: self.reorder_node.emit(uid, -1))
            menu.addAction("Move Down / Right", lambda: self.reorder_node.emit(uid, 1))
            menu.addSeparator()
            menu.addAction("Duplicate\tCtrl+D", lambda: self.duplicate_node.emit(uid))
            menu.addAction("Delete\tDel", lambda: self.delete_node.emit(uid))
        menu.exec(global_pos)
