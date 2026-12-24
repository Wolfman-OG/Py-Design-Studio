"""The Design view of a form: palette | canvas | object tree + properties, with a toolbar and undo/redo.
It edits a model.Form; after every change the form's text is sent to the editor document (so saving, the
unsaved-changes dot and Git work as usual)."""
from PySide6.QtCore import QMimeData, QSize, Qt, Signal
from PySide6.QtGui import QDrag, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QSplitter, QToolButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from pycode.designer.builtin import model as M
from pycode.designer.builtin.canvas import MIME, FormCanvas, FormRenderer

PALETTE = {"Display": ["Label", "ListBox", "ProgressBar"],
           "Buttons": ["Button", "CheckBox", "RadioButton"],
           "Input": ["TextField", "TextArea", "ComboBox", "SpinBox", "Slider"],
           "Containers": ["Panel", "GroupBox", "Spacer"]}
LABELS = {"Label": "Label", "Button": "Button", "CheckBox": "Check Box", "RadioButton": "Radio Button",
          "TextField": "Text Field", "TextArea": "Text Area", "ComboBox": "Drop-down List", "SpinBox": "Number Box",
          "Slider": "Slider", "ListBox": "List", "ProgressBar": "Progress Bar", "GroupBox": "Group Box",
          "Panel": "Panel (layout)", "Spacer": "Spacer", "Window": "Window", "Unknown": "Other widget"}
TOOLKIT = {"qt": "Qt", "fx": "JavaFX", "av": "Avalonia"}


class Palette(QTreeWidget):
    def __init__(self, fmt: str, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setRootIsDecorated(False)
        self.setIndentation(8)
        for group, kinds in PALETTE.items():
            g = QTreeWidgetItem([group])
            g.setFlags(Qt.ItemIsEnabled)
            f = g.font(0)
            f.setBold(True)
            g.setFont(0, f)
            self.addTopLevelItem(g)
            for k in kinds:
                native = M.KINDS[k][{"qt": 0, "fx": 1, "av": 2}[fmt]]
                item = QTreeWidgetItem([LABELS[k]])
                item.setData(0, Qt.UserRole, k)
                item.setToolTip(0, f"{native} — drag onto the form, or double-click to add")
                g.addChild(item)
            g.setExpanded(True)

    def startDrag(self, _actions):
        item = self.currentItem()
        kind = item.data(0, Qt.UserRole) if item else None
        if not kind:
            return
        mime = QMimeData()
        mime.setData(MIME, kind.encode())
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.CopyAction)


class FormDesignerView(QWidget):
    text_changed = Signal(str)            # the form's new text (after each change)
    code_view_requested = Signal()
    handler_requested = Signal(str)       # widget name: add/open its default event handler
    external_requested = Signal()

    def __init__(self, fmt: str, parent=None):
        super().__init__(parent)
        self.fmt = fmt
        self.form: M.Form | None = None
        self.undo_stack: list[str] = []
        self.redo_stack: list[str] = []
        self.error = ""

        bar = QHBoxLayout()
        bar.setContentsMargins(6, 4, 6, 4)
        self.title = QLabel()
        self.title.setObjectName("SidebarTitle")
        bar.addWidget(self.title)
        bar.addStretch()
        self.btn = {}
        for key, text, tip, slot in (("undo", "↶", "Undo (Ctrl+Z)", self.undo), ("redo", "↷", "Redo (Ctrl+Y)", self.redo),
                                     ("delete", "🗑", "Delete (Del)", lambda: self._delete(self.canvas.selected)),
                                     ("dup", "⧉", "Duplicate (Ctrl+D)", lambda: self._duplicate(self.canvas.selected)),
                                     ("handler", "⚡ Event Handler", "Add or open the selected widget's event handler",
                                      lambda: self._handler(self.canvas.selected)),
                                     ("preview", "▶ Preview", "Try the window", self.preview),
                                     ("external", "Open in External Designer", "Qt Designer / Scene Builder",
                                      self.external_requested.emit),
                                     ("code", "‹/› Code", "Show the form's text", self.code_view_requested.emit)):
            b = QToolButton(text=text, toolTip=tip)
            b.clicked.connect(slot)
            bar.addWidget(b)
            self.btn[key] = b
        self.btn["external"].setVisible(fmt in ("qt", "fx"))
        from pycode.help.viewer import help_button
        bar.addWidget(help_button(self, "15-designing-windows.md", anchor="pycodes-own-designer"))

        self.palette = Palette(fmt)
        self.palette.itemDoubleClicked.connect(self._palette_add)
        self.canvas = FormCanvas()
        scroll = QScrollArea()
        scroll.setWidget(self.canvas)
        scroll.setWidgetResizable(True)
        scroll.setObjectName("DesignScroll")
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Object", "Type"])
        self.tree.setColumnWidth(0, 150)
        self.tree.itemClicked.connect(lambda item: self.canvas.select(item.data(0, Qt.UserRole)))
        self.props_host = QScrollArea()
        self.props_host.setWidgetResizable(True)
        right = QSplitter(Qt.Vertical)
        right.addWidget(self.tree)
        right.addWidget(self.props_host)
        right.setSizes([220, 380])
        split = QSplitter()
        split.addWidget(self.palette)
        split.addWidget(scroll)
        split.addWidget(right)
        split.setSizes([170, 640, 290])
        split.setStretchFactor(1, 1)
        self.message = QLabel()
        self.message.setObjectName("PhaseNote")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(bar)
        layout.addWidget(split, 1)
        layout.addWidget(self.message)

        c = self.canvas
        c.selection_changed.connect(self._selected)
        c.activated.connect(self._handler)
        c.add_handler.connect(self._handler)
        c.insert_new.connect(self._insert_new)
        c.move_node.connect(self._move)
        c.resize_node.connect(self._resize)
        c.delete_node.connect(self._delete)
        c.duplicate_node.connect(self._duplicate)
        c.reorder_node.connect(self._reorder)
        c.nudge_node.connect(self._nudge)
        c.relayout.connect(self._relayout)
        for keys, slot in (("Ctrl+Z", self.undo), ("Ctrl+Y", self.redo), ("Ctrl+Shift+Z", self.redo)):
            sc = QShortcut(QKeySequence(keys), self)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(slot)
        self._update_buttons()

    # ---- loading --------------------------------------------------------------------------------
    def load(self, text: str, keep_selection: bool = True) -> bool:
        """Show a form's text. Returns False (and keeps the old form) when it can't be read."""
        try:
            form = M.read(text, self.fmt)
        except M.FormFormatError as exc:
            self.error = str(exc)
            self.message.setText(f"⚠ {exc} Fix it in Code view.")
            return False
        old_name = self._selected_name() if keep_selection else ""
        self.error = ""
        self.form = form
        self._last_text = M.write(form)
        sel = next((n.uid for n in form.root.walk() if old_name and n.name == old_name), form.root.uid)
        self._refresh(sel)
        self.title.setText(f"DESIGN — {TOOLKIT[self.fmt]} form")
        self.message.setText("Drag widgets from the left onto the form · double-click a widget for its event handler "
                             "· right-click for more")
        return True

    def text(self) -> str:
        return M.write(self.form) if self.form else ""

    def _selected_name(self) -> str:
        if not self.form:
            return ""
        node = self.form.find(self.canvas.selected)
        return node.name if node else ""

    # ---- changing the form -------------------------------------------------------------------------
    def commit(self, change, select_name: str | None = None):
        """Apply change(form) with undo, then refresh and send the new text."""
        if not self.form:
            return
        before = M.write(self.form)
        keep = select_name if select_name is not None else self._selected_name()
        change(self.form)
        self.form.renumber()
        after = M.write(self.form)
        if after == before:
            self._refresh(self.canvas.selected)
            return
        self.undo_stack.append(before)
        del self.undo_stack[:-200]
        self.redo_stack.clear()
        sel = next((n.uid for n in self.form.root.walk() if keep and n.name == keep), self.form.root.uid)
        self._refresh(sel)
        self._last_text = after
        self.text_changed.emit(after)

    def _restore(self, text: str):
        keep = self._selected_name()
        self.form = M.read(text, self.fmt)
        sel = next((n.uid for n in self.form.root.walk() if n.name == keep), self.form.root.uid)
        self._refresh(sel)
        self._last_text = text
        self.text_changed.emit(text)

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(M.write(self.form))
            self._restore(self.undo_stack.pop())

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(M.write(self.form))
            self._restore(self.redo_stack.pop())

    def _refresh(self, selected: int):
        self.canvas.set_form(self.form, selected)
        self._fill_tree()
        self._update_buttons()

    def _update_buttons(self):
        self.btn["undo"].setEnabled(bool(self.undo_stack))
        self.btn["redo"].setEnabled(bool(self.redo_stack))

    def _node(self, uid: int) -> M.Node | None:
        return self.form.find(uid) if self.form and uid else None

    @staticmethod
    def _detach(form: M.Form, node: M.Node):
        parent = form.parent_of(node)
        if parent is None:
            return None, -1
        i = parent.children.index(node)
        parent.children.remove(node)
        return parent, i

    def _place(self, form: M.Form, node: M.Node, t, old_parent=None, old_index=-1):
        target = form.find(t.container) if not isinstance(t.container, M.Node) else t.container
        if t.mode == "index":
            index = t.index
            if old_parent is target and old_index >= 0 and old_index < index:
                index -= 1
            node.cell = {}
            target.children.insert(max(0, min(index, len(target.children))), node)
        elif t.mode in ("cell", "row"):
            if t.mode == "row":
                for c in target.children:
                    if c.cell.get("row", 0) >= t.row:
                        c.cell["row"] = c.cell.get("row", 0) + 1
            node.cell = {"row": t.row, "col": t.col}
            target.children.append(node)
        else:
            from pycode.designer.builtin.canvas import default_size
            w, h = (node.cell.get("w"), node.cell.get("h")) if node.cell.get("w") else default_size(node)
            node.cell = {"x": t.x, "y": t.y, "w": w, "h": h}
            target.children.append(node)

    def _insert_new(self, kind: str, t):
        name = self.form.unique_name(kind)

        def change(form):
            node = M.new_node(form, kind)
            node.name = name
            self._place(form, node, t)
        self.commit(change, select_name=name)

    def _palette_add(self, item, _col):
        kind = item.data(0, Qt.UserRole)
        if not kind or not self.form:
            return
        node = self._node(self.canvas.selected) or self.form.root
        while node.kind not in M.CONTAINERS:
            node = self.form.parent_of(node)
        from pycode.designer.builtin.canvas import Target
        if node.layout == "grid":
            row = max([c.cell.get("row", 0) for c in node.children] or [-1]) + 1
            t = Target(node.uid, "cell", row=row, col=0)
        elif node.layout == "free":
            y = max([c.cell.get("y", 0) + c.cell.get("h", 30) for c in node.children] or [0]) + 8
            t = Target(node.uid, "pos", x=16, y=y)
        else:
            t = Target(node.uid, "index", index=len(node.children))
        self._insert_new(kind, t)

    def _move(self, uid: int, t):
        node = self._node(uid)
        if not node:
            return
        name = node.name

        def change(form):
            n = form.find(uid)
            target = form.find(t.container)
            if target is None or target is n or target in list(n.walk()):
                return
            parent, index = self._detach(form, n)
            self._place(form, n, t, parent, index)
        self.commit(change, select_name=name)

    def _resize(self, uid: int, x: int, y: int, w: int, h: int):
        def change(form):
            n = form.find(uid)
            if n is form.root:
                n.props["width"], n.props["height"] = max(160, w), max(100, h - (self.canvas.title.height()
                                                                                  if self.canvas.title else 0))
            else:
                n.cell.update({"x": x, "y": y, "w": w, "h": h})
        self.commit(change)

    def _delete(self, uid: int):
        node = self._node(uid)
        if not node or node is self.form.root:
            return
        parent = self.form.parent_of(node)
        pname = parent.name if parent else ""
        self.commit(lambda form: self._detach(form, form.find(uid)), select_name=pname)

    def _duplicate(self, uid: int):
        node = self._node(uid)
        if not node or node is self.form.root:
            return
        import copy
        taken = set(self.form.names())
        new_names = {}

        def change(form):
            n = form.find(uid)
            parent = form.parent_of(n)
            dup = copy.deepcopy(n)
            for d in dup.walk():
                if d.name:
                    base, i = d.name.rstrip("0123456789") or d.name, 2
                    while f"{base}{i}" in taken:
                        i += 1
                    taken.add(f"{base}{i}")
                    new_names[d.uid] = d.name = f"{base}{i}"
            if parent.layout == "free":
                dup.cell["x"] = dup.cell.get("x", 0) + 16
                dup.cell["y"] = dup.cell.get("y", 0) + 16
            elif parent.layout == "grid":
                dup.cell["row"] = max(c.cell.get("row", 0) for c in parent.children) + 1
            parent.children.insert(parent.children.index(n) + 1, dup)
        self.commit(change)
        first = next(iter(new_names.values()), None)
        if first:
            sel = next((x.uid for x in self.form.root.walk() if x.name == first), 0)
            if sel:
                self.canvas.select(sel)

    def _reorder(self, uid: int, step: int):
        def change(form):
            n = form.find(uid)
            parent = form.parent_of(n)
            if parent is None:
                return
            if parent.layout == "grid":
                key = "row" if parent.layout else "row"
                n.cell[key] = max(0, n.cell.get(key, 0) + step)
                return
            i = parent.children.index(n)
            j = max(0, min(len(parent.children) - 1, i + step))
            parent.children.insert(j, parent.children.pop(i))
        self.commit(change)

    def _nudge(self, uid: int, dx: int, dy: int):
        def change(form):
            n = form.find(uid)
            n.cell["x"] = max(0, n.cell.get("x", 0) + dx)
            n.cell["y"] = max(0, n.cell.get("y", 0) + dy)
        self.commit(change)

    def _relayout(self, uid: int, layout: str):
        from pycode.designer.builtin.canvas import default_size

        def change(form):
            n = form.find(uid)
            old = n.layout
            if old == layout:
                return
            widgets = self.canvas.r.widgets
            for i, c in enumerate(n.children):
                if layout == "free":
                    w = widgets.get(c.uid)
                    g = w.geometry() if w is not None else None
                    dw, dh = default_size(c)
                    c.cell = {"x": g.x() if g else 16, "y": g.y() if g else 16 + i * 36,
                              "w": g.width() if g else dw, "h": g.height() if g else dh}
                elif layout == "grid":
                    c.cell = {"row": i, "col": 0}
                else:
                    c.cell = {}
            if layout != "free":
                order = sorted(n.children, key=lambda c: (c.cell.get("row", 0), c.cell.get("y", 0)) if old in
                               ("grid", "free") else 0)
                if old in ("grid", "free"):
                    n.children[:] = order
            n.layout = layout
        self.commit(change)

    def _handler(self, uid: int):
        node = self._node(uid)
        if not node or node.kind in ("Window", "Spacer", "Panel", "GroupBox", "Unknown"):
            self.message.setText("Event handlers are for widgets such as buttons, text fields and check boxes.")
            return
        if not node.name:
            self.message.setText("Give the widget a name first (in Properties).")
            return
        self.handler_requested.emit(node.name)

    # ---- object tree ---------------------------------------------------------------------------------
    def _fill_tree(self):
        self.tree.blockSignals(True)
        self.tree.clear()

        def add(node, parent_item):
            label = node.name or "(no name)"
            kind = LABELS.get(node.kind, node.kind) if node.kind != "Unknown" else node.native
            item = QTreeWidgetItem([label, kind])
            item.setData(0, Qt.UserRole, node.uid)
            if parent_item is None:
                self.tree.addTopLevelItem(item)
            else:
                parent_item.addChild(item)
            for c in node.children:
                add(c, item)
            item.setExpanded(True)
            if node.uid == self.canvas.selected:
                self.tree.setCurrentItem(item)
        add(self.form.root, None)
        self.tree.blockSignals(False)

    # ---- properties -----------------------------------------------------------------------------------
    def _selected(self, uid: int):
        node = self._node(uid)
        it = self._tree_item(uid)
        if it is not None:
            self.tree.blockSignals(True)
            self.tree.setCurrentItem(it)
            self.tree.blockSignals(False)
        self._build_props(node)

    def _tree_item(self, uid: int):
        def find(item):
            if item.data(0, Qt.UserRole) == uid:
                return item
            for i in range(item.childCount()):
                r = find(item.child(i))
                if r:
                    return r
            return None
        for i in range(self.tree.topLevelItemCount()):
            r = find(self.tree.topLevelItem(i))
            if r:
                return r
        return None

    def _build_props(self, node: M.Node | None):
        page = QWidget()
        form = QFormLayout(page)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.props_host.setWidget(page)
        if node is None:
            return
        head = QLabel(f"<b>{LABELS.get(node.kind, node.kind) if node.kind != 'Unknown' else node.native}</b>"
                      + (f"  <span style='color:gray'>{self._native(node)}</span>" if node.kind != "Unknown" else ""))
        form.addRow(head)
        uid = node.uid

        def setter(key, cast=lambda v: v, where="props"):
            def apply(value):
                def change(f):
                    n = f.find(uid)
                    target = n.props if where == "props" else n.cell
                    target[key] = cast(value)
                self.commit(change)
            return apply

        def line(label, key, value, where="props"):
            e = QLineEdit(str(value if value is not None else ""))
            e.editingFinished.connect(lambda: e.text() != str(value if value is not None else "") and
                                      setter(key, where=where)(e.text()))
            form.addRow(label, e)
            return e

        def number(label, key, value, lo=-100000, hi=100000, where="props"):
            s = QSpinBox()
            s.setRange(lo, hi)
            s.setValue(int(value or 0))
            s.setKeyboardTracking(False)
            s.valueChanged.connect(lambda v: setter(key, int, where)(v))
            form.addRow(label, s)

        if node.kind == "Unknown":
            form.addRow(QLabel("This widget isn't edited in Py Design Studio's designer, but it's kept as it is. "
                               "Move or delete it here, or edit it in Code view."))
            form.itemAt(form.rowCount() - 1, QFormLayout.SpanningRole).widget().setWordWrap(True)
            return
        name = QLineEdit(node.name)

        def rename():
            new = name.text().strip()
            if new == node.name:
                return
            if not M.is_identifier(new) or new in self.form.names():
                self.message.setText(f"⚠ “{new}” can't be used: names must be unique and start with a letter "
                                     "(letters, digits and _ only).")
                name.setText(node.name)
                return

            def change(f):
                f.find(uid).name = new
            self.commit(change, select_name=new)
        name.editingFinished.connect(rename)
        form.addRow("Name:" if node.kind != "Window" else "Class name:", name)
        p = node.props
        if node.kind == "Window":
            line("Title:", "title", p.get("title", ""))
            number("Width:", "width", p.get("width", 420), 100, 4000)
            number("Height:", "height", p.get("height", 300), 80, 4000)
        if node.kind in M.TEXT_KINDS and node.kind != "TextArea":
            line("Text:", "text", p.get("text", ""))
        if node.kind in ("TextField", "TextArea"):
            line("Placeholder:", "placeholder", p.get("placeholder", ""))
        if node.kind == "GroupBox":
            line("Title:", "title", p.get("title", ""))
        if node.kind in ("CheckBox", "RadioButton"):
            cb = QCheckBox()
            cb.setChecked(bool(p.get("checked")))
            cb.toggled.connect(lambda v: setter("checked", bool)(v))
            form.addRow("Checked:", cb)
        if node.kind in M.RANGE_KINDS:
            number("Minimum:", "minimum", p.get("minimum", 0))
            number("Maximum:", "maximum", p.get("maximum", 100))
            number("Value:", "value", p.get("value", 0))
        if node.kind in M.ITEM_KINDS:
            items = QPlainTextEdit("\n".join(map(str, p.get("items", []))))
            items.setMaximumHeight(90)
            items.setPlaceholderText("One item per line")
            apply = QPushButton("Apply Items")
            apply.clicked.connect(lambda: setter("items")([s for s in items.toPlainText().splitlines() if s.strip()]))
            form.addRow("Items:", items)
            form.addRow("", apply)
        if node.kind == "Spacer":
            o = QComboBox()
            o.addItems(["vertical", "horizontal"])
            o.setCurrentText(p.get("orientation", "vertical"))
            o.currentTextChanged.connect(lambda v: setter("orientation")(v))
            form.addRow("Direction:", o)
        if node.kind in M.CONTAINERS:
            lay = QComboBox()
            keys = list(M.LAYOUT_LABELS)
            lay.addItems([M.LAYOUT_LABELS[k] for k in keys])
            lay.setCurrentIndex(keys.index(node.layout) if node.layout in keys else 0)
            lay.currentIndexChanged.connect(lambda i: self._relayout(uid, keys[i]))
            form.addRow("Layout:", lay)
            if node.layout in ("vbox", "hbox"):
                number("Spacing:", "spacing", p.get("spacing", 6 if self.fmt == "qt" else 10), 0, 200)
        if node.kind not in ("Window", "Spacer"):
            line("Tooltip:", "tooltip", p.get("tooltip", ""))
            en = QCheckBox()
            en.setChecked(p.get("enabled", True) is not False)
            en.toggled.connect(lambda v: setter("enabled", bool)(v))
            form.addRow("Enabled:", en)
        parent = self.form.parent_of(node)
        if parent is not None and parent.layout == "grid":
            number("Row:", "row", node.cell.get("row", 0), 0, 200, where="cell")
            number("Column:", "col", node.cell.get("col", 0), 0, 50, where="cell")
            number("Column span:", "colspan", node.cell.get("colspan", 1), 1, 50, where="cell")
        if parent is not None and parent.layout == "free":
            for label, key in (("X:", "x"), ("Y:", "y"), ("Width:", "w"), ("Height:", "h")):
                number(label, key, node.cell.get(key, 0), 0, 4000, where="cell")
        if node.kind not in ("Window", "Spacer", "Panel", "GroupBox"):
            b = QPushButton("⚡ Event Handler…")
            b.clicked.connect(lambda: self._handler(uid))
            form.addRow("", b)

    def _native(self, node: M.Node) -> str:
        if node.kind == "Window":
            return node.native or ""
        if node.kind == "Panel" and self.fmt != "qt":
            return {"fx": {"vbox": "VBox", "hbox": "HBox", "grid": "GridPane", "free": "Pane"},
                    "av": {"vbox": "StackPanel", "hbox": "StackPanel", "grid": "Grid", "free": "Canvas"}}[self.fmt][node.layout]
        return M.KINDS.get(node.kind, ("",) * 3)[{"qt": 0, "fx": 1, "av": 2}[self.fmt]]

    # ---- preview ------------------------------------------------------------------------------------------
    def preview(self):
        if not self.form:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Preview — {self.form.root.props.get('title') or self.form.root.name}")
        lay = QVBoxLayout(dlg)
        if self.fmt == "qt":
            from PySide6.QtCore import QBuffer, QByteArray
            from PySide6.QtUiTools import QUiLoader
            self._ui_bytes = QByteArray(self.text().encode("utf-8"))   # must outlive the buffer
            buf = QBuffer(self._ui_bytes)
            buf.open(QBuffer.ReadOnly)
            w = QUiLoader().load(buf, None)
            if w is not None:
                w.setWindowFlags(Qt.Widget)        # a loaded QMainWindow/QDialog becomes a child of the preview
                w.setParent(dlg, Qt.Widget)
            if w is None:
                w = FormRenderer(live=True).build(self.form.root)
            lay.addWidget(w)
        else:
            lay.addWidget(FormRenderer(live=True).build(self.form.root))
            note = QLabel(f"Preview drawn with Qt widgets; Run the app to see {TOOLKIT[self.fmt]}'s own look.")
            note.setObjectName("PhaseNote")
            lay.addWidget(note)
        dlg.resize(QSize(int(self.form.root.props.get("width") or 420), int(self.form.root.props.get("height") or 300)))
        self._preview = dlg
        dlg.show()
