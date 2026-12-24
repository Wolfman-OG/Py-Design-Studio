"""A toolkit-neutral form model, read from and written to Qt .ui, JavaFX .fxml and Avalonia .axaml.

The designer edits the parts it understands (common widgets, layouts, their main properties). Everything else
is kept as it was and written back unchanged: menus, actions, styles, resources, unknown widgets, unknown
properties and attributes. No Qt here.
"""
import copy
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

LAYOUTS = ("vbox", "hbox", "grid", "free")
LAYOUT_LABELS = {"vbox": "Vertical", "hbox": "Horizontal", "grid": "Grid", "free": "Free (drag anywhere)"}

# neutral kind -> (Qt class, JavaFX tag, Avalonia tag, palette group, default free-layout size)
KINDS = {
    "Label":       ("QLabel", "Label", "TextBlock", "Display", (120, 24)),
    "Button":      ("QPushButton", "Button", "Button", "Buttons", (110, 32)),
    "CheckBox":    ("QCheckBox", "CheckBox", "CheckBox", "Buttons", (140, 24)),
    "RadioButton": ("QRadioButton", "RadioButton", "RadioButton", "Buttons", (140, 24)),
    "TextField":   ("QLineEdit", "TextField", "TextBox", "Input", (200, 28)),
    "TextArea":    ("QPlainTextEdit", "TextArea", "TextBox", "Input", (240, 100)),
    "ComboBox":    ("QComboBox", "ComboBox", "ComboBox", "Input", (160, 28)),
    "SpinBox":     ("QSpinBox", "Spinner", "NumericUpDown", "Input", (100, 28)),
    "Slider":      ("QSlider", "Slider", "Slider", "Input", (180, 24)),
    "ListBox":     ("QListWidget", "ListView", "ListBox", "Display", (200, 120)),
    "ProgressBar": ("QProgressBar", "ProgressBar", "ProgressBar", "Display", (200, 20)),
    "GroupBox":    ("QGroupBox", "TitledPane", "Expander", "Containers", (240, 140)),
    "Panel":       ("QWidget", "VBox", "StackPanel", "Containers", (240, 120)),
    "Spacer":      ("spacer", "Region", "Panel", "Containers", (20, 20)),
}
CONTAINERS = ("Window", "GroupBox", "Panel")
TEXT_KINDS = ("Label", "Button", "CheckBox", "RadioButton", "TextField", "TextArea")
RANGE_KINDS = ("SpinBox", "Slider", "ProgressBar")
ITEM_KINDS = ("ComboBox", "ListBox")
DEFAULT_TEXT = {"Label": "Label", "Button": "Button", "CheckBox": "Check box", "RadioButton": "Option",
                "GroupBox": "Group"}
NAME_PREFIX = {"Label": "label", "Button": "button", "CheckBox": "checkBox", "RadioButton": "radioButton",
               "TextField": "lineEdit", "TextArea": "textEdit", "ComboBox": "comboBox", "SpinBox": "spinBox",
               "Slider": "slider", "ListBox": "listBox", "ProgressBar": "progressBar", "GroupBox": "groupBox",
               "Panel": "panel", "Spacer": "spacer"}


class FormFormatError(Exception):
    pass


@dataclass
class Node:
    kind: str                                   # neutral kind, "Window", or "Unknown"
    name: str = ""
    props: dict = field(default_factory=dict)   # text, placeholder, checked, items, minimum, maximum, value,
    #                                             title, tooltip, enabled, width, height, orientation
    children: list = field(default_factory=list)
    layout: str = ""                            # containers: vbox | hbox | grid | free
    cell: dict = field(default_factory=dict)    # in grid parents: row, col, rowspan, colspan; in free: x, y, w, h
    native: str = ""                            # original class/tag (Unknown widgets, subclasses like QToolButton)
    keep: list = field(default_factory=list)    # preserved XML (ET elements) for things the designer doesn't edit
    attrs: dict = field(default_factory=dict)   # preserved attributes (fx/av) / layout attributes (Qt)
    layout_keep: list = field(default_factory=list)   # Qt: preserved layout properties
    layout_name: str = ""
    bare: bool = False                          # Qt: a layout with no widget of its own
    uid: int = 0

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


@dataclass
class Form:
    fmt: str                                    # "qt" | "fx" | "av"
    root: Node
    extra: dict = field(default_factory=dict)   # format-specific preserved parts

    def names(self) -> set:
        return {n.name for n in self.root.walk() if n.name}

    def unique_name(self, kind: str) -> str:
        prefix = NAME_PREFIX.get(kind, "widget")
        if self.fmt == "av":
            prefix = prefix[0].upper() + prefix[1:]
        taken, i = self.names(), 1
        while f"{prefix}{i}" in taken:
            i += 1
        return f"{prefix}{i}"

    def find(self, uid: int) -> Node | None:
        return next((n for n in self.root.walk() if n.uid == uid), None)

    def parent_of(self, node: Node) -> Node | None:
        return next((n for n in self.root.walk() if node in n.children), None)

    def renumber(self):
        for i, n in enumerate(self.root.walk(), 1):
            n.uid = i

    def clone(self) -> "Form":
        return copy.deepcopy(self)


def new_node(form: Form, kind: str) -> Node:
    node = Node(kind, form.unique_name(kind))
    if kind in DEFAULT_TEXT:
        node.props["title" if kind == "GroupBox" else "text"] = DEFAULT_TEXT[kind]
    if kind in ("GroupBox", "Panel"):
        node.layout = "vbox"
    if kind in RANGE_KINDS:
        node.props.update(minimum=0, maximum=100, value=0)
    if kind in ITEM_KINDS:
        node.props["items"] = ["Item 1", "Item 2"]
    if kind == "Spacer":
        node.props["orientation"] = "vertical"
    return node


def is_identifier(name: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name or ""))


# ---- XML helpers ---------------------------------------------------------------------------------
def esc(text) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def serialize(el: ET.Element, indent: str = "", step: str = " ") -> str:
    """Element → text with predictable indentation (names already cleaned of namespaces)."""
    attrs = "".join(f' {k}="{esc(v)}"' for k, v in el.attrib.items())
    kids = list(el)
    text = (el.text or "").strip()
    if not kids and not text:
        return f"{indent}<{el.tag}{attrs}/>\n"
    if not kids:
        return f"{indent}<{el.tag}{attrs}>{esc(text)}</{el.tag}>\n"
    out = f"{indent}<{el.tag}{attrs}>\n"
    if text:
        out += f"{indent}{step}{esc(text)}\n"
    for k in kids:
        out += serialize(k, indent + step, step)
    return out + f"{indent}</{el.tag}>\n"


NS_FX = "http://javafx.com/fxml"
NS_X = "http://schemas.microsoft.com/winfx/2006/xaml"


def _clean(el: ET.Element):
    """Strip namespaces: {fxml}id → fx:id, {xaml}Name → x:Name, default namespace → none."""
    def name(n):
        if n.startswith("{"):
            ns, local = n[1:].split("}", 1)
            if ns.startswith(NS_FX):
                return "fx:" + local
            if ns == NS_X:
                return "x:" + local
            return local
        return n
    for e in el.iter():
        if isinstance(e.tag, str):
            e.tag = name(e.tag)
            e.attrib = {name(k): v for k, v in e.attrib.items()}


def _parse(text: str) -> ET.Element:
    try:
        return ET.fromstring(text)
    except ET.ParseError as exc:
        raise FormFormatError(f"The form isn't valid XML: {exc}")


def detect_format(path: str) -> str:
    p = path.lower()
    return "qt" if p.endswith(".ui") else "fx" if p.endswith(".fxml") else "av" if p.endswith(".axaml") else ""


def read(text: str, fmt: str) -> Form:
    form = {"qt": _read_qt, "fx": _read_fx, "av": _read_av}[fmt](text)
    form.renumber()
    return form


def write(form: Form) -> str:
    return {"qt": _write_qt, "fx": _write_fx, "av": _write_av}[form.fmt](form)


def _bool(text) -> bool:
    return str(text).strip().lower() == "true"


def _int(text, default=0) -> int:
    try:
        return int(float(str(text).strip()))
    except (TypeError, ValueError):
        return default


# =============================================================================================
# Qt Designer .ui
# =============================================================================================
QT_KIND = {v[0]: k for k, v in KINDS.items() if k not in ("Panel", "Spacer")}
QT_KIND.update({"QToolButton": "Button", "QCommandLinkButton": "Button", "QTextEdit": "TextArea",
                "QDoubleSpinBox": "SpinBox", "QDial": "Slider", "QFrame": "Panel", "QWidget": "Panel",
                "QListView": "ListBox"})
QT_LAYOUT = {"QVBoxLayout": "vbox", "QHBoxLayout": "hbox", "QGridLayout": "grid", "QFormLayout": "grid"}
QT_LAYOUT_CLASS = {"vbox": "QVBoxLayout", "hbox": "QHBoxLayout", "grid": "QGridLayout"}
QT_PROPS = {"text": "text", "placeholderText": "placeholder", "checked": "checked", "title": "title",
            "toolTip": "tooltip", "enabled": "enabled", "minimum": "minimum", "maximum": "maximum",
            "value": "value", "plainText": "text"}


def _qt_value(prop: ET.Element):
    v = next(iter(prop), None)
    if v is None:
        return None
    if v.tag == "string":
        return v.text or ""
    if v.tag == "bool":
        return _bool(v.text)
    if v.tag == "number":
        return _int(v.text)
    if v.tag == "double":
        return _int(v.text)
    if v.tag == "enum":
        return v.text or ""
    return None


def _qt_prop(name: str, value, kind: str = "string") -> ET.Element:
    p = ET.Element("property", {"name": name})
    if isinstance(value, bool):
        ET.SubElement(p, "bool").text = "true" if value else "false"
    elif isinstance(value, int):
        ET.SubElement(p, "number").text = str(value)
    elif kind == "enum":
        ET.SubElement(p, "enum").text = value
    else:
        ET.SubElement(p, "string").text = str(value)
    return p


def _read_qt(text: str) -> Form:
    ui = _parse(text)
    top = ui.find("widget")
    if top is None:
        raise FormFormatError("This .ui file has no top-level widget.")
    form = Form("qt", Node("Window", top.get("name", "Form")))
    root = form.root
    root.native = top.get("class", "QWidget")
    form.extra["ui_attrs"] = dict(ui.attrib)
    form.extra["ui_rest"] = [e for e in ui if e.tag not in ("widget",)]       # class, resources, connections…
    central = top
    for p in top.findall("property"):
        name = p.get("name")
        if name == "windowTitle":
            root.props["title"] = _qt_value(p)
        elif name == "geometry":
            r = p.find("rect")
            if r is not None:
                root.props["width"] = _int(r.findtext("width"), 400)
                root.props["height"] = _int(r.findtext("height"), 300)
        else:
            root.keep.append(p)
    if root.native == "QMainWindow":
        central = top.find("widget[@name='centralwidget']")
        if central is None:
            central = next((w for w in top.findall("widget") if w.get("class") == "QWidget"), None)
        form.extra["central_name"] = central.get("name") if central is not None else "centralwidget"
        form.extra["main_rest"] = [e for e in top if e is not central and e.tag != "property"]
        if central is None:
            root.layout = "free"
            return form
    else:
        form.extra["main_rest"] = [e for e in top if e.tag not in ("property", "layout", "widget")]
    _qt_container(central, root, is_root=True)
    return form


def _qt_container(el: ET.Element, node: Node, is_root=False):
    lay = el.find("layout")
    if lay is not None:
        _qt_layout(lay, node)
    else:
        node.layout = "free"
        for child in el.findall("widget"):
            n = _qt_widget(child)
            node.children.append(n)
        if not is_root:
            pass


def _qt_layout(lay: ET.Element, node: Node):
    node.layout = QT_LAYOUT.get(lay.get("class"), "vbox")
    node.layout_name = lay.get("name", "")
    node.attrs = {"layout_class": lay.get("class")} if lay.get("class") == "QFormLayout" else {}
    node.layout_keep = [p for p in lay.findall("property")]
    for item in lay.findall("item"):
        cell = {}
        for k in ("row", "column", "rowspan", "colspan"):
            if item.get(k) is not None:
                cell["col" if k == "column" else k] = _int(item.get(k))
        inner = next(iter(item), None)
        if inner is None:
            continue
        if inner.tag == "widget":
            n = _qt_widget(inner)
        elif inner.tag == "spacer":
            n = Node("Spacer", inner.get("name", "spacer"))
            for p in inner.findall("property"):
                if p.get("name") == "orientation":
                    n.props["orientation"] = "horizontal" if "Horizontal" in (_qt_value(p) or "") else "vertical"
                else:
                    n.keep.append(p)
        elif inner.tag == "layout":
            n = Node("Panel", inner.get("name", "layout"), bare=True)
            _qt_layout(inner, n)
        else:
            continue
        if node.layout == "grid":
            n.cell = cell
        node.children.append(n)


def _qt_widget(el: ET.Element) -> Node:
    cls = el.get("class", "QWidget")
    kind = QT_KIND.get(cls)
    if kind is None:
        return Node("Unknown", el.get("name", ""), native=cls, keep=[el])
    n = Node(kind, el.get("name", ""), native=cls)
    for p in el.findall("property"):
        name = p.get("name")
        if name in QT_PROPS and _qt_value(p) is not None:
            n.props[QT_PROPS[name]] = _qt_value(p)
        elif name == "geometry":
            r = p.find("rect")
            if r is not None:
                n.cell = {"x": _int(r.findtext("x")), "y": _int(r.findtext("y")),
                          "w": _int(r.findtext("width"), 100), "h": _int(r.findtext("height"), 30)}
        elif name == "orientation" and kind == "Slider":
            n.props["orientation"] = "vertical" if "Vertical" in (_qt_value(p) or "") else "horizontal"
        else:
            n.keep.append(p)
    if kind in ITEM_KINDS:
        n.props["items"] = [i.findtext("property/string") or "" for i in el.findall("item")]
    if kind in ("GroupBox", "Panel"):
        _qt_container(el, n)
    else:
        n.keep += [e for e in el if e.tag not in ("property", "item")]
    return n


def _write_qt(form: Form) -> str:
    root = form.root
    ui = ET.Element("ui", form.extra.get("ui_attrs") or {"version": "4.0"})
    rest = list(form.extra.get("ui_rest", []))
    cls_el = next((e for e in rest if e.tag == "class"), None)
    if cls_el is None:
        cls_el = ET.Element("class")
        rest.insert(0, cls_el)
    cls_el.text = root.name
    ui.append(cls_el)
    top = ET.SubElement(ui, "widget", {"class": root.native or "QWidget", "name": root.name})
    geo = ET.SubElement(top, "property", {"name": "geometry"})
    rect = ET.SubElement(geo, "rect")
    for k, v in (("x", 0), ("y", 0), ("width", root.props.get("width", 400)), ("height", root.props.get("height", 300))):
        ET.SubElement(rect, k).text = str(v)
    if root.props.get("title") is not None:
        top.append(_qt_prop("windowTitle", root.props["title"]))
    top.extend(root.keep)
    if root.native == "QMainWindow":
        central = ET.SubElement(top, "widget", {"class": "QWidget", "name": form.extra.get("central_name", "centralwidget")})
        _qt_write_container(central, root)
        top.extend(form.extra.get("main_rest", []))
    else:
        _qt_write_container(top, root)
        top.extend(form.extra.get("main_rest", []))
    for e in rest:
        if e is not cls_el:
            ui.append(e)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + serialize(ui)


def _qt_write_container(el: ET.Element, node: Node):
    if node.layout == "free":
        for c in node.children:
            el.append(_qt_write_widget(c, free=True))
        return
    el.append(_qt_write_layout(node))


def _qt_write_layout(node: Node) -> ET.Element:
    cls = node.attrs.get("layout_class") if node.layout == "grid" and node.attrs.get("layout_class") else \
        QT_LAYOUT_CLASS.get(node.layout, "QVBoxLayout")
    lay = ET.Element("layout", {"class": cls, "name": node.layout_name or f"{node.name or 'main'}Layout"})
    lay.extend(node.layout_keep)
    for c in node.children:
        attrs = {}
        if node.layout == "grid":
            attrs = {"row": str(c.cell.get("row", 0)), "column": str(c.cell.get("col", 0))}
            for k in ("rowspan", "colspan"):
                if c.cell.get(k, 1) != 1:
                    attrs[k] = str(c.cell[k])
        item = ET.SubElement(lay, "item", attrs)
        if c.kind == "Spacer":
            sp = ET.SubElement(item, "spacer", {"name": c.name})
            horizontal = c.props.get("orientation") == "horizontal"
            sp.append(_qt_prop("orientation", "Qt::Horizontal" if horizontal else "Qt::Vertical", "enum"))
            if not any(k.get("name") == "sizeHint" for k in c.keep):
                hint = ET.SubElement(sp, "property", {"name": "sizeHint", "stdset": "0"})
                size = ET.SubElement(hint, "size")
                ET.SubElement(size, "width").text = "40" if horizontal else "20"
                ET.SubElement(size, "height").text = "20" if horizontal else "40"
            sp.extend(c.keep)
        elif c.bare:
            item.append(_qt_write_layout(c))
        else:
            item.append(_qt_write_widget(c))
    return lay


def _qt_write_widget(n: Node, free=False) -> ET.Element:
    if n.kind == "Unknown":
        el = copy.deepcopy(n.keep[0])
        if free and n.cell:
            _qt_geometry(el, n.cell)
        return el
    cls = n.native if n.native and QT_KIND.get(n.native) == n.kind else KINDS[n.kind][0]
    el = ET.Element("widget", {"class": cls, "name": n.name})
    if free and n.cell:
        _qt_geometry(el, n.cell)
    if n.kind == "Slider":
        el.append(_qt_prop("orientation", "Qt::Vertical" if n.props.get("orientation") == "vertical"
                           else "Qt::Horizontal", "enum"))
    for key, prop in (("title", "title"), ("text", "plainText" if cls == "QPlainTextEdit" else "text"),
                      ("placeholder", "placeholderText"), ("checked", "checked"), ("minimum", "minimum"),
                      ("maximum", "maximum"), ("value", "value"), ("tooltip", "toolTip"), ("enabled", "enabled")):
        if key in n.props and n.props[key] not in (None, "") and not (key == "enabled" and n.props[key] is True):
            if key == "text" and n.kind == "TextArea" and cls not in ("QPlainTextEdit", "QTextEdit"):
                continue
            el.append(_qt_prop(prop, n.props[key]))
    el.extend(n.keep)
    for text in n.props.get("items", []) if n.kind in ITEM_KINDS else []:
        item = ET.SubElement(el, "item")
        item.append(_qt_prop("text", text))
    if n.kind in ("GroupBox", "Panel"):
        _qt_write_container(el, n)
    return el


def _qt_geometry(el: ET.Element, cell: dict):
    for p in el.findall("property"):
        if p.get("name") == "geometry":
            el.remove(p)
    geo = ET.Element("property", {"name": "geometry"})
    rect = ET.SubElement(geo, "rect")
    for k, key in (("x", "x"), ("y", "y"), ("width", "w"), ("height", "h")):
        ET.SubElement(rect, k).text = str(int(cell.get(key, 0)))
    el.insert(0, geo)


# =============================================================================================
# JavaFX .fxml
# =============================================================================================
FX_KIND = {v[1]: k for k, v in KINDS.items() if k not in ("Panel", "Spacer")}
FX_KIND.update({"ToggleButton": "Button", "Hyperlink": "Button", "PasswordField": "TextField",
                "ChoiceBox": "ComboBox"})
FX_LAYOUT = {"VBox": "vbox", "HBox": "hbox", "GridPane": "grid", "Pane": "free", "AnchorPane": "free"}
FX_LAYOUT_TAG = {"vbox": "VBox", "hbox": "HBox", "grid": "GridPane", "free": "Pane"}
FX_PACKAGE = {"Insets": "javafx.geometry", "Region": "javafx.scene.layout", "VBox": "javafx.scene.layout",
              "HBox": "javafx.scene.layout", "GridPane": "javafx.scene.layout", "Pane": "javafx.scene.layout",
              "AnchorPane": "javafx.scene.layout", "FXCollections": "javafx.collections", "String": "java.lang"}


def _fx_import(tag: str) -> str:
    return f"{FX_PACKAGE.get(tag, 'javafx.scene.control')}.{tag}"


def _read_fx(text: str) -> Form:
    imports = re.findall(r"<\?import\s+([\w.*]+)\s*\?>", text)
    el = _parse(text)
    _clean(el)
    form = Form("fx", Node("Window", el.get("fx:id", "root")), {"imports": imports})
    root = form.root
    root.native = el.tag
    root.attrs = {k: v for k, v in el.attrib.items() if k not in ("fx:id", "prefWidth", "prefHeight", "spacing")}
    if el.get("prefWidth"):
        root.props["width"] = _int(el.get("prefWidth"), 420)
    if el.get("prefHeight"):
        root.props["height"] = _int(el.get("prefHeight"), 260)
    if el.get("spacing"):
        root.props["spacing"] = _int(el.get("spacing"))
    _fx_container(el, root)
    return form


def _fx_children(el: ET.Element) -> list:
    kids = []
    for c in el:
        if c.tag == "children":
            kids += list(c)
        elif c.tag in ("padding", "columnConstraints", "rowConstraints", "content", "items") or "." in c.tag:
            continue
        else:
            kids.append(c)
    return kids


def _fx_container(el: ET.Element, node: Node):
    node.layout = FX_LAYOUT.get(el.tag, "vbox")
    node.keep = [c for c in el if c.tag in ("padding", "columnConstraints", "rowConstraints") or
                 ("." in c.tag and c.tag != "children")]
    for c in _fx_children(el):
        n = _fx_node(c, node.layout)
        if n:
            node.children.append(n)


def _fx_node(el: ET.Element, parent_layout: str) -> Node | None:
    tag = el.tag
    attrs = dict(el.attrib)
    name = attrs.pop("fx:id", "")
    cell = {}
    for k, key in (("GridPane.rowIndex", "row"), ("GridPane.columnIndex", "col"), ("GridPane.rowSpan", "rowspan"),
                   ("GridPane.columnSpan", "colspan")):
        if k in attrs:
            cell[key] = _int(attrs.pop(k))
    if parent_layout == "free":
        for k, key in (("layoutX", "x"), ("layoutY", "y"), ("prefWidth", "w"), ("prefHeight", "h")):
            if k in attrs:
                cell[key] = _int(attrs.pop(k))
    if tag == "Region" and not list(el):
        n = Node("Spacer", name or "spacer", attrs=attrs, cell=cell)
        n.props["orientation"] = "horizontal" if attrs.pop("HBox.hgrow", None) else "vertical"
        attrs.pop("VBox.vgrow", None)
        return n
    if tag in FX_LAYOUT:
        n = Node("Panel", name, native=tag, cell=cell)
        _fx_container(el, n)
        n.attrs = {k: v for k, v in attrs.items() if k != "spacing"}
        if "spacing" in attrs:
            n.props["spacing"] = _int(attrs["spacing"])
        return n
    kind = FX_KIND.get(tag)
    if kind is None:
        return Node("Unknown", name, native=tag, keep=[el], cell=cell)
    n = Node(kind, name, native=tag, cell=cell)
    for key, attr in (("text", "text"), ("placeholder", "promptText"), ("tooltip", "_tooltip")):
        if attr in attrs:
            n.props[key] = attrs.pop(attr)
    if "selected" in attrs:
        n.props["checked"] = _bool(attrs.pop("selected"))
    if "disable" in attrs:
        n.props["enabled"] = not _bool(attrs.pop("disable"))
    for key in ("min", "max", "value", "progress"):
        if key in attrs:
            v = attrs.pop(key)
            target = {"min": "minimum", "max": "maximum", "progress": "value"}.get(key, key)
            n.props[target] = int(float(v) * 100) if key == "progress" else _int(v)
    if kind == "GroupBox":
        n.props["title"] = n.props.pop("text", "")
        content = el.find("content")
        inner = next(iter(content), None) if content is not None else None
        if inner is not None and inner.tag in FX_LAYOUT:
            _fx_container(inner, n)
            n.attrs["_inner"] = inner.tag
        else:
            n.layout = "vbox"
    if kind in ITEM_KINDS:
        items = el.find("items")
        if items is not None:
            n.props["items"] = [s.get("fx:value", "") for s in items.iter("String")]
            n.keep = [c for c in el if c.tag != "items"]
        else:
            n.props["items"] = []
            n.keep = list(el)
    elif kind != "GroupBox":
        n.keep = list(el)
    n.attrs = attrs
    return n


def _write_fx(form: Form) -> str:
    root = form.root
    used = set()
    tag = FX_LAYOUT_TAG.get(root.layout, "VBox") if root.native in FX_LAYOUT or not root.native else root.native
    if root.native in FX_LAYOUT and FX_LAYOUT.get(root.native) != root.layout:
        tag = FX_LAYOUT_TAG[root.layout]
    el = ET.Element(tag)
    used.add(tag)
    attrs = dict(root.attrs)
    if root.name and root.name != "root":
        el.set("fx:id", root.name)
    if root.props.get("spacing") is not None and root.layout in ("vbox", "hbox"):
        el.set("spacing", str(root.props["spacing"]))
    if root.props.get("width"):
        el.set("prefWidth", str(root.props["width"]))
    if root.props.get("height"):
        el.set("prefHeight", str(root.props["height"]))
    for k, v in attrs.items():
        el.set(k, v)
    el.attrib.setdefault("xmlns", "http://javafx.com/javafx/21")
    el.attrib.setdefault("xmlns:fx", "http://javafx.com/fxml/1")
    _fx_fill(el, root, used)
    imports = list(dict.fromkeys(form.extra.get("imports", [])))
    for t in sorted(used):
        imp = _fx_import(t)
        if imp not in imports and f"{imp.rsplit('.', 1)[0]}.*" not in imports:
            imports.append(imp)
    head = '<?xml version="1.0" encoding="UTF-8"?>\n\n' + "".join(f"<?import {i}?>\n" for i in sorted(imports)) + "\n"
    return head + serialize(el, step="   ")


def _fx_fill(el: ET.Element, node: Node, used: set):
    for k in node.keep:
        el.append(k)
        for e in k.iter():
            if isinstance(e.tag, str) and e.tag[:1].isupper():
                used.add(e.tag)
    for c in node.children:
        el.append(_fx_write_node(c, node.layout, used))


def _fx_write_node(n: Node, parent_layout: str, used: set) -> ET.Element:
    if n.kind == "Unknown":
        e = copy.deepcopy(n.keep[0])
        used.add(e.tag)
        _fx_cell(e, n, parent_layout)
        return e
    if n.kind == "Spacer":
        e = ET.Element("Region")
        used.add("Region")
        if n.name and not n.name.startswith("spacer"):
            e.set("fx:id", n.name)
        e.set("HBox.hgrow" if n.props.get("orientation") == "horizontal" else "VBox.vgrow", "ALWAYS")
        _fx_cell(e, n, parent_layout)
        return e
    if n.kind == "Panel":
        tag = FX_LAYOUT_TAG.get(n.layout, "VBox")
        e = ET.Element(tag)
        used.add(tag)
        if n.name:
            e.set("fx:id", n.name)
        if n.props.get("spacing") is not None and n.layout in ("vbox", "hbox"):
            e.set("spacing", str(n.props["spacing"]))
        for k, v in n.attrs.items():
            e.set(k, v)
        _fx_cell(e, n, parent_layout)
        _fx_fill(e, n, used)
        return e
    tag = n.native if n.native and FX_KIND.get(n.native) == n.kind else KINDS[n.kind][1]
    e = ET.Element(tag)
    used.add(tag)
    if n.name:
        e.set("fx:id", n.name)
    p = n.props
    if n.kind == "GroupBox":
        e.set("text", str(p.get("title", "")))
    elif p.get("text") not in (None, "") and n.kind in TEXT_KINDS:
        e.set("text", str(p["text"]))
    if p.get("placeholder"):
        e.set("promptText", str(p["placeholder"]))
    if p.get("checked"):
        e.set("selected", "true")
    if p.get("enabled") is False:
        e.set("disable", "true")
    if n.kind == "Slider":
        e.set("min", str(p.get("minimum", 0)))
        e.set("max", str(p.get("maximum", 100)))
        e.set("value", str(p.get("value", 0)))
    elif n.kind == "ProgressBar":
        e.set("progress", f"{p.get('value', 0) / 100:g}")
    elif n.kind == "SpinBox":
        e.set("min", str(p.get("minimum", 0)))
        e.set("max", str(p.get("maximum", 100)))
        e.set("initialValue", str(p.get("value", 0)))
    for k, v in n.attrs.items():
        if not k.startswith("_") and k not in ("initialValue",):
            e.set(k, v)
    _fx_cell(e, n, parent_layout)
    for k in n.keep:
        e.append(k)
    if n.kind in ITEM_KINDS and p.get("items"):
        items = ET.SubElement(e, "items")
        coll = ET.SubElement(items, "FXCollections", {"fx:factory": "observableArrayList"})
        used.update({"FXCollections", "String"})
        for t in p["items"]:
            ET.SubElement(coll, "String", {"fx:value": t})
    if n.kind == "GroupBox":
        content = ET.SubElement(e, "content")
        inner_tag = FX_LAYOUT_TAG.get(n.layout, "VBox")
        inner = ET.SubElement(content, inner_tag, {"spacing": "8.0"} if n.layout in ("vbox", "hbox") else {})
        used.add(inner_tag)
        _fx_fill(inner, n, used)
    return e


def _fx_cell(e: ET.Element, n: Node, parent_layout: str):
    if parent_layout == "grid":
        for key, attr in (("row", "GridPane.rowIndex"), ("col", "GridPane.columnIndex"),
                          ("rowspan", "GridPane.rowSpan"), ("colspan", "GridPane.columnSpan")):
            if n.cell.get(key) not in (None, 0) or (key in ("row", "col") and key in n.cell):
                if key in ("rowspan", "colspan") and n.cell.get(key, 1) == 1:
                    continue
                e.set(attr, str(n.cell.get(key, 0)))
    elif parent_layout == "free" and n.cell:
        e.set("layoutX", str(n.cell.get("x", 0)))
        e.set("layoutY", str(n.cell.get("y", 0)))
        if n.kind != "Unknown":
            e.set("prefWidth", str(n.cell.get("w", 100)))
            e.set("prefHeight", str(n.cell.get("h", 30)))


# =============================================================================================
# Avalonia .axaml
# =============================================================================================
AV_KIND = {v[2]: k for k, v in KINDS.items() if k not in ("Panel", "Spacer", "TextArea")}
AV_KIND.update({"ToggleButton": "Button", "RepeatButton": "Button", "ToggleSwitch": "CheckBox"})
AV_LAYOUT_TAG = {"vbox": "StackPanel", "hbox": "StackPanel", "grid": "Grid", "free": "Canvas"}


def _read_av(text: str) -> Form:
    el = _parse(text)
    _clean(el)
    form = Form("av", Node("Window", el.get("x:Class", "MainWindow").split(".")[-1]))
    root = form.root
    root.native = el.tag
    attrs = dict(el.attrib)
    if "Title" in attrs:
        root.props["title"] = attrs.pop("Title")
    for k, key in (("Width", "width"), ("Height", "height")):
        if k in attrs:
            root.props[key] = _int(attrs.pop(k))
    root.attrs = attrs
    content = [c for c in el if "." not in c.tag]
    root.keep = [c for c in el if "." in c.tag]                    # Window.Styles etc.
    if len(content) == 1 and content[0].tag in ("StackPanel", "Grid", "Canvas"):
        panel = content[0]
        form.extra["panel_attrs"] = {k: v for k, v in panel.attrib.items()
                                     if k not in ("Orientation", "Spacing", "RowDefinitions", "ColumnDefinitions")}
        _av_container(panel, root)
    else:
        root.layout = "vbox"
        form.extra["panel_attrs"] = {"Margin": "20", "Spacing": "10"}
        for c in content:
            n = _av_node(c, "vbox")
            if n:
                root.children.append(n)
    return form


def _av_container(el: ET.Element, node: Node):
    if el.tag == "Grid":
        node.layout = "grid"
        node.attrs.update({k: el.get(k) for k in ("RowDefinitions", "ColumnDefinitions") if el.get(k)})
    elif el.tag == "Canvas":
        node.layout = "free"
    else:
        node.layout = "hbox" if el.get("Orientation") == "Horizontal" else "vbox"
    if el.get("Spacing"):
        node.props["spacing"] = _int(el.get("Spacing"))
    node.keep += [c for c in el if "." in c.tag]
    for c in el:
        if "." in c.tag:
            continue
        n = _av_node(c, node.layout)
        if n:
            node.children.append(n)


def _av_node(el: ET.Element, parent_layout: str) -> Node | None:
    tag = el.tag
    attrs = dict(el.attrib)
    name = attrs.pop("Name", "") or attrs.pop("x:Name", "")
    cell = {}
    for k, key in (("Grid.Row", "row"), ("Grid.Column", "col"), ("Grid.RowSpan", "rowspan"),
                   ("Grid.ColumnSpan", "colspan")):
        if k in attrs:
            cell[key] = _int(attrs.pop(k))
    if parent_layout == "free":
        for k, key in (("Canvas.Left", "x"), ("Canvas.Top", "y"), ("Width", "w"), ("Height", "h")):
            if k in attrs:
                cell[key] = _int(attrs.pop(k))
    if tag == "Panel" and attrs.get("Tag") == "spacer":
        attrs.pop("Tag")
        n = Node("Spacer", name or "spacer", cell=cell)
        n.props["orientation"] = "horizontal" if "Width" in attrs else "vertical"
        attrs.pop("Width", None)
        attrs.pop("Height", None)
        n.attrs = attrs
        return n
    if tag in ("StackPanel", "Grid", "Canvas"):
        n = Node("Panel", name, native=tag, cell=cell)
        n.attrs = {k: v for k, v in attrs.items() if k not in ("Orientation", "Spacing", "RowDefinitions",
                                                                 "ColumnDefinitions")}
        _av_container(el, n)
        return n
    if tag == "TextBox" and _bool(attrs.get("AcceptsReturn", "")):
        kind = "TextArea"
        attrs.pop("AcceptsReturn")
    else:
        kind = AV_KIND.get(tag)
    if kind is None:
        return Node("Unknown", name, native=tag, keep=[el], cell=cell)
    n = Node(kind, name, native=tag, cell=cell)
    text_attr = {"Label": "Text", "TextField": "Text", "TextArea": "Text"}.get(kind, "Content")
    if text_attr in attrs:
        n.props["text"] = attrs.pop(text_attr)
    if "Watermark" in attrs:
        n.props["placeholder"] = attrs.pop("Watermark")
    if "IsChecked" in attrs:
        n.props["checked"] = _bool(attrs.pop("IsChecked"))
    if "IsEnabled" in attrs:
        n.props["enabled"] = _bool(attrs.pop("IsEnabled"))
    if "ToolTip.Tip" in attrs:
        n.props["tooltip"] = attrs.pop("ToolTip.Tip")
    for k, key in (("Minimum", "minimum"), ("Maximum", "maximum"), ("Value", "value")):
        if k in attrs:
            n.props[key] = _int(attrs.pop(k))
    if kind == "GroupBox":
        n.props["title"] = attrs.pop("Header", "")
        inner = next((c for c in el if "." not in c.tag), None)
        if inner is not None and inner.tag in ("StackPanel", "Grid", "Canvas"):
            _av_container(inner, n)
        else:
            n.layout = "vbox"
        n.keep = [c for c in el if "." in c.tag]
    elif kind in ITEM_KINDS:
        items = [c for c in el if c.tag in ("ComboBoxItem", "ListBoxItem")]
        n.props["items"] = [c.get("Content", "") for c in items]
        n.keep = [c for c in el if c not in items]
    else:
        n.keep = list(el)
    n.attrs = attrs
    return n


def _write_av(form: Form) -> str:
    root = form.root
    el = ET.Element(root.native or "Window")
    el.set("xmlns", root.attrs.get("xmlns", "https://github.com/avaloniaui"))
    el.set("xmlns:x", root.attrs.get("xmlns:x", "http://schemas.microsoft.com/winfx/2006/xaml"))
    for k, v in root.attrs.items():
        if k not in ("xmlns", "xmlns:x"):
            el.set(k, v)
    if root.props.get("title") is not None:
        el.set("Title", str(root.props["title"]))
    for k, key in (("Width", "width"), ("Height", "height")):
        if root.props.get(key):
            el.set(k, str(root.props[key]))
    el.extend(root.keep)
    panel = ET.SubElement(el, AV_LAYOUT_TAG.get(root.layout, "StackPanel"))
    for k, v in (form.extra.get("panel_attrs") or {"Margin": "20"}).items():
        panel.set(k, v)
    _av_fill(panel, root)
    return serialize(el, step="    ")


def _av_layout_attrs(e: ET.Element, n: Node):
    if n.layout == "hbox":
        e.set("Orientation", "Horizontal")
    if n.layout in ("vbox", "hbox"):
        e.set("Spacing", str(n.props.get("spacing", 10)))
    if n.layout == "grid":
        rows = max([c.cell.get("row", 0) + c.cell.get("rowspan", 1) for c in n.children] or [1])
        cols = max([c.cell.get("col", 0) + c.cell.get("colspan", 1) for c in n.children] or [1])
        e.set("RowDefinitions", n.attrs.get("RowDefinitions") if n.attrs.get("RowDefinitions") and n.attrs["RowDefinitions"].count(",") + 1 >= rows
              else ",".join(["Auto"] * rows))
        e.set("ColumnDefinitions", n.attrs.get("ColumnDefinitions")
              if n.attrs.get("ColumnDefinitions") and n.attrs["ColumnDefinitions"].count(",") + 1 >= cols else ",".join(["*"] * cols))


def _av_fill(e: ET.Element, node: Node):
    _av_layout_attrs(e, node)
    e.extend([k for k in node.keep if node.kind != "Window"])
    for c in node.children:
        e.append(_av_write_node(c, node.layout))


def _av_cell(e: ET.Element, n: Node, parent_layout: str):
    if parent_layout == "grid":
        for key, attr in (("row", "Grid.Row"), ("col", "Grid.Column"), ("rowspan", "Grid.RowSpan"),
                          ("colspan", "Grid.ColumnSpan")):
            if key in n.cell and not (key in ("rowspan", "colspan") and n.cell[key] == 1):
                e.set(attr, str(n.cell[key]))
    elif parent_layout == "free" and n.cell:
        e.set("Canvas.Left", str(n.cell.get("x", 0)))
        e.set("Canvas.Top", str(n.cell.get("y", 0)))
        if n.kind != "Unknown":
            e.set("Width", str(n.cell.get("w", 100)))
            e.set("Height", str(n.cell.get("h", 30)))


def _av_write_node(n: Node, parent_layout: str) -> ET.Element:
    if n.kind == "Unknown":
        e = copy.deepcopy(n.keep[0])
        _av_cell(e, n, parent_layout)
        return e
    if n.kind == "Spacer":
        e = ET.Element("Panel", {"Tag": "spacer"})
        if n.name and not n.name.lower().startswith("spacer"):
            e.set("Name", n.name)
        e.set("Width" if n.props.get("orientation") == "horizontal" else "Height", "16")
        _av_cell(e, n, parent_layout)
        return e
    if n.kind == "Panel":
        e = ET.Element(AV_LAYOUT_TAG.get(n.layout, "StackPanel"))
        if n.name:
            e.set("Name", n.name)
        for k, v in n.attrs.items():
            if k not in ("RowDefinitions", "ColumnDefinitions"):
                e.set(k, v)
        _av_cell(e, n, parent_layout)
        _av_fill(e, n)
        return e
    tag = "TextBox" if n.kind == "TextArea" else (n.native if n.native and AV_KIND.get(n.native) == n.kind
                                                    else KINDS[n.kind][2])
    e = ET.Element(tag)
    if n.name:
        e.set("Name", n.name)
    p = n.props
    if n.kind == "GroupBox":
        e.set("Header", str(p.get("title", "")))
        e.set("IsExpanded", n.attrs.get("IsExpanded", "True"))
    elif p.get("text") not in (None, ""):
        e.set("Text" if n.kind in ("Label", "TextField", "TextArea") else "Content", str(p["text"]))
    if n.kind == "TextArea":
        e.set("AcceptsReturn", "True")
    if p.get("placeholder"):
        e.set("Watermark", str(p["placeholder"]))
    if p.get("checked"):
        e.set("IsChecked", "True")
    if p.get("enabled") is False:
        e.set("IsEnabled", "False")
    if p.get("tooltip"):
        e.set("ToolTip.Tip", str(p["tooltip"]))
    if n.kind in RANGE_KINDS:
        e.set("Minimum", str(p.get("minimum", 0)))
        e.set("Maximum", str(p.get("maximum", 100)))
        e.set("Value", str(p.get("value", 0)))
    for k, v in n.attrs.items():
        if k not in ("IsExpanded",):
            e.set(k, v)
    _av_cell(e, n, parent_layout)
    e.extend(n.keep)
    if n.kind in ITEM_KINDS:
        item_tag = "ComboBoxItem" if n.kind == "ComboBox" else "ListBoxItem"
        for t in p.get("items", []):
            ET.SubElement(e, item_tag, {"Content": t})
    if n.kind == "GroupBox":
        inner = ET.SubElement(e, AV_LAYOUT_TAG.get(n.layout, "StackPanel"))
        _av_fill(inner, n)
    return e
