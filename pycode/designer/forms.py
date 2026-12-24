"""Form files and their code: which widgets a form has, which events they offer, which code file belongs to
the form, and generating event handlers ("Connect Widgets to Code…"). No Qt here.

  .ui     Qt Designer        Python (PySide6, QUiLoader) or C++ (uic; slots named on_<widget>_<signal>)
  .fxml   Scene Builder      Java (JavaFX controller, onAction="#handler")
  .axaml  Avalonia XAML      C# (code-behind, Click="Handler")
"""
import glob
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

FORM_TYPES = (".ui", ".fxml", ".axaml")
DESIGNER_FOR = {".ui": "qt-designer", ".fxml": "scene-builder"}      # extension that opens each form type
TOOLKIT = {".ui": "Qt", ".fxml": "JavaFX", ".axaml": "Avalonia"}

# Qt: widget class -> [(signal, C++ parameters)]
QT_SIGNALS = {
    "QPushButton": [("clicked", "")], "QToolButton": [("clicked", "")], "QCommandLinkButton": [("clicked", "")],
    "QCheckBox": [("toggled", "bool checked")], "QRadioButton": [("toggled", "bool checked")],
    "QLineEdit": [("textChanged", "const QString &text"), ("returnPressed", "")],
    "QTextEdit": [("textChanged", "")], "QPlainTextEdit": [("textChanged", "")],
    "QComboBox": [("currentIndexChanged", "int index")],
    "QSpinBox": [("valueChanged", "int value")], "QSlider": [("valueChanged", "int value")],
    "QDial": [("valueChanged", "int value")], "QDoubleSpinBox": [("valueChanged", "double value")],
    "QListWidget": [("currentRowChanged", "int row"), ("itemDoubleClicked", "QListWidgetItem *item")],
    "QTableWidget": [("cellClicked", "int row, int column")],
    "QTabWidget": [("currentChanged", "int index")], "QDateEdit": [("dateChanged", "const QDate &date")],
    "QAction": [("triggered", "")],
}
QT_INCLUDES = {"QListWidgetItem": "<QListWidgetItem>", "QDate": "<QDate>"}
FX_ACTION = {"Button", "ToggleButton", "CheckBox", "RadioButton", "Hyperlink", "MenuItem", "CheckMenuItem",
             "RadioMenuItem", "TextField", "PasswordField", "ComboBox", "ChoiceBox", "DatePicker", "ColorPicker",
             "SplitMenuButton", "MenuButton"}
# Avalonia: control -> [(event, args type, namespace)]
AV_EVENTS = {
    "Button": [("Click", "RoutedEventArgs", "Avalonia.Interactivity")],
    "ToggleButton": [("Click", "RoutedEventArgs", "Avalonia.Interactivity")],
    "RepeatButton": [("Click", "RoutedEventArgs", "Avalonia.Interactivity")],
    "MenuItem": [("Click", "RoutedEventArgs", "Avalonia.Interactivity")],
    "CheckBox": [("IsCheckedChanged", "RoutedEventArgs", "Avalonia.Interactivity")],
    "RadioButton": [("IsCheckedChanged", "RoutedEventArgs", "Avalonia.Interactivity")],
    "ToggleSwitch": [("IsCheckedChanged", "RoutedEventArgs", "Avalonia.Interactivity")],
    "TextBox": [("TextChanged", "TextChangedEventArgs", "Avalonia.Controls")],
    "ComboBox": [("SelectionChanged", "SelectionChangedEventArgs", "Avalonia.Controls")],
    "ListBox": [("SelectionChanged", "SelectionChangedEventArgs", "Avalonia.Controls")],
    "Slider": [("ValueChanged", "RangeBaseValueChangedEventArgs", "Avalonia.Controls.Primitives")],
}

PY_CONN_START = "# --- Py Design Studio: connections (start) ---"
PY_CONN_END = "# --- Py Design Studio: connections (end) ---"
PY_HANDLERS = "# --- Py Design Studio: handlers ---"
CPP_SLOTS_END = "// Py Design Studio: slots (end)"
HANDLERS_MARK = "// Py Design Studio: handlers"


def _mark(text: str, marker: str) -> str:
    """The marker as it appears in this code: projects made with PyCode 1.0.0 say "PyCode:" instead of
    "Py Design Studio:". "" when neither is there."""
    if marker in text:
        return marker
    old = marker.replace("Py Design Studio:", "PyCode:")
    return old if old in text else ""


class FormError(Exception):
    pass


@dataclass
class Widget:
    name: str
    cls: str
    events: list = field(default_factory=list)       # [(event name, detail)]


@dataclass
class Binding:
    """A form plus the code that belongs to it."""
    form: str
    kind: str                     # "python" | "cpp" | "java" | "csharp"
    code: str                     # the file handlers go into
    header: str = ""              # C++: the .h file
    detail: str = ""              # Java: controller class


def is_form(path: str) -> bool:
    return bool(path) and path.lower().endswith(FORM_TYPES)


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


# ---- reading forms ---------------------------------------------------------------------------
def widgets(form: str) -> list[Widget]:
    ext = os.path.splitext(form)[1].lower()
    try:
        root = ET.fromstring(_read(form))
    except (ET.ParseError, OSError) as exc:
        raise FormError(f"{os.path.basename(form)} isn't a valid form file: {exc}")
    out = []
    if ext == ".ui":
        for el in root.iter():
            if el.tag in ("widget", "action") and el.get("name"):
                cls = el.get("class", "QAction") if el.tag == "widget" else "QAction"
                out.append(Widget(el.get("name"), cls, list(QT_SIGNALS.get(cls, []))))
    elif ext == ".fxml":
        fx_id = "{http://javafx.com/fxml}id"
        for el in root.iter():
            name = el.get(fx_id) or el.get("fx:id")
            if name:
                tag = el.tag.split("}")[-1]
                out.append(Widget(name, tag, [("onAction", "ActionEvent")] if tag in FX_ACTION else []))
    elif ext == ".axaml":
        for el in root.iter():
            name = el.get("Name") or el.get("{http://schemas.microsoft.com/winfx/2006/xaml}Name")
            if name:
                tag = el.tag.split("}")[-1]
                out.append(Widget(name, tag, [(e, a) for e, a, _ in AV_EVENTS.get(tag, [])]))
    return out


def handler_name(binding: Binding, widget: str, event: str) -> str:
    if binding.kind in ("python", "cpp"):
        return f"on_{widget}_{event}"                     # Qt's auto-connection naming
    cap = widget[:1].upper() + widget[1:]
    if binding.kind == "java":
        return f"on{cap}Action"
    return f"On{cap}{event}"


# ---- which code belongs to a form ----------------------------------------------------------------
def find_binding(form: str, project: str = "") -> Binding:
    ext = os.path.splitext(form)[1].lower()
    folder = os.path.dirname(form)
    base = os.path.splitext(os.path.basename(form))[0]
    if ext == ".ui":
        header, source = os.path.join(folder, base + ".h"), os.path.join(folder, base + ".cpp")
        if os.path.isfile(header) and os.path.isfile(source):
            return Binding(form, "cpp", source, header=header)
        name = os.path.basename(form)
        for py in sorted(glob.glob(os.path.join(project or folder, "**", "*.py"), recursive=True)):
            if "/.venv/" in py.replace("\\", "/") or "/build/" in py.replace("\\", "/"):
                continue
            try:
                if name in _read(py):
                    return Binding(form, "python", py)
            except OSError:
                pass
        raise FormError(f"No code file uses {name}. Python: load it with QUiLoader in a .py file. "
                        f"C++: create {base}.h and {base}.cpp next to it.")
    if ext == ".fxml":
        m = re.search(r'fx:controller\s*=\s*"([\w.$]+)"', _read(form))
        if not m:
            raise FormError(f"{os.path.basename(form)} has no fx:controller. Set the controller class in Scene "
                            "Builder (Document → Controller).")
        cls = m.group(1).split(".")[-1]
        for java in sorted(glob.glob(os.path.join(project or folder, "**", cls + ".java"), recursive=True)):
            return Binding(form, "java", java, detail=m.group(1))
        raise FormError(f"The controller {m.group(1)} ({cls}.java) wasn't found in the project.")
    if ext == ".axaml":
        cs = form + ".cs"
        if os.path.isfile(cs):
            return Binding(form, "csharp", cs)
        raise FormError(f"The code-behind file {os.path.basename(cs)} wasn't found next to the form.")
    raise FormError("Not a form file.")


def is_connected(binding: Binding, widget: str, event: str) -> bool:
    code = _read(binding.code)
    if binding.kind == "python":
        return f"self.ui.{widget}.{event}.connect(" in code or f"{widget}.{event}.connect(" in code
    if binding.kind == "cpp":
        return f"on_{widget}_{event}(" in _read(binding.header)
    form = _read(binding.form)
    el = _element(form, widget, binding.kind)
    if not el:
        return False
    attr = "onAction" if binding.kind == "java" else event
    return re.search(rf'\b{attr}\s*=', el.group(0)) is not None


def _element(text: str, widget: str, kind: str):
    attr = r'fx:id' if kind == "java" else r'(?:x:)?Name'
    return re.search(rf'<[\w.:]+\b[^>]*?\b{attr}\s*=\s*"{re.escape(widget)}"[^>]*?/?>', text, re.S)


# ---- generating handlers -------------------------------------------------------------------------
def connect(binding: Binding, items: list[tuple[str, str, str]]) -> dict[str, str]:
    """items: [(widget, widget class, event)]. Returns {path: new text} for the files to change (not written).
    Raises FormError when the code doesn't have Py Design Studio's markers and can't be changed safely."""
    gen = {"python": _python, "cpp": _cpp, "java": _java, "csharp": _csharp}[binding.kind]
    return gen(binding, items)


def _params(cpp: str) -> list[str]:
    return [p.strip().split()[-1].lstrip("*&") for p in cpp.split(",") if p.strip()]


def _signal_params(cls: str, signal: str) -> str:
    return next((p for s, p in QT_SIGNALS.get(cls, []) if s == signal), "")


def _line_indent(text: str, marker: str) -> tuple[int, str]:
    for i, line in enumerate(text.splitlines()):
        if marker in line:
            return i, line[: len(line) - len(line.lstrip())]
    return -1, ""


def _python(b: Binding, items) -> dict[str, str]:
    text = _read(b.code)
    conn_end, handlers = _mark(text, PY_CONN_END), _mark(text, PY_HANDLERS)
    if not conn_end or not handlers:
        raise FormError(f"{os.path.basename(b.code)} doesn't have the markers ({PY_CONN_END!r} and "
                        f"{PY_HANDLERS!r}), so it can't be changed automatically. Add them, or connect by hand.")
    lines = text.splitlines()
    for widget, cls, signal in items:
        name = handler_name(b, widget, signal)
        if f"self.ui.{widget}.{signal}.connect(" not in "\n".join(lines):
            i, ind = _line_indent("\n".join(lines), conn_end)
            lines.insert(i, f"{ind}self.ui.{widget}.{signal}.connect(self.{name})")
        if f"def {name}(" not in "\n".join(lines):
            i, ind = _line_indent("\n".join(lines), handlers)
            params = "".join(f", {p}" for p in _params(_signal_params(cls, signal)))
            lines[i + 1:i + 1] = ["", f"{ind}def {name}(self{params}):",
                                  f"{ind}    pass  # TODO: what happens when {widget} {_describe(signal)}"]
    return {b.code: "\n".join(lines) + "\n"}


def _describe(event: str) -> str:
    return {"clicked": "is clicked", "triggered": "is chosen", "toggled": "is ticked or unticked",
            "textChanged": "text changes", "returnPressed": "gets Enter", "valueChanged": "value changes",
            "currentIndexChanged": "selection changes", "onAction": "is used", "Click": "is clicked",
            "TextChanged": "text changes", "SelectionChanged": "selection changes",
            "IsCheckedChanged": "is ticked or unticked"}.get(event, f"fires {event}")


def _cpp(b: Binding, items) -> dict[str, str]:
    header, source = _read(b.header), _read(b.code)
    slots_end = _mark(header, CPP_SLOTS_END)
    if not slots_end:
        raise FormError(f"{os.path.basename(b.header)} doesn't have the marker ({CPP_SLOTS_END!r} inside "
                        "'private slots:'), so it can't be changed automatically.")
    m = re.search(r"class\s+(\w+)\s*:\s*public", header)
    cls_name = m.group(1) if m else "MainWindow"
    hlines = header.splitlines()
    for widget, cls, signal in items:
        name = handler_name(b, widget, signal)
        params = _signal_params(cls, signal)
        if f"{name}(" not in "\n".join(hlines):
            i, ind = _line_indent("\n".join(hlines), slots_end)
            hlines.insert(i, f"{ind}void {name}({params});")
            for typ, inc in QT_INCLUDES.items():
                if typ in params and f"#include {inc}" not in "\n".join(hlines):
                    j = max((k for k, l in enumerate(hlines) if l.startswith("#include")), default=0)
                    hlines.insert(j + 1, f"#include {inc}")
        if f"{cls_name}::{name}(" not in source:
            unused = "".join(f"    Q_UNUSED({p});\n" for p in _params(params))
            source = source.rstrip() + (f"\n\nvoid {cls_name}::{name}({params})\n{{\n{unused}"
                                        f"    // TODO: what happens when {widget} {_describe(signal)}\n}}\n")
    return {b.header: "\n".join(hlines) + "\n", b.code: source}


def _insert_method(code: str, method: str) -> str:
    if _mark(code, HANDLERS_MARK):
        i, ind = _line_indent(code, _mark(code, HANDLERS_MARK))
        lines = code.splitlines()
        lines[i:i] = [ind + l if l else "" for l in method.splitlines()] + [""]
        return "\n".join(lines) + "\n"
    # no marker: before the class's closing brace
    end = code.rstrip().rfind("}")
    if re.search(r"^\s*namespace\s+[\w.]+\s*\{", code, re.M) and not re.search(r"^\s*namespace\s+[\w.]+\s*;", code, re.M):
        end = code.rstrip()[:end].rstrip().rfind("}")          # block namespace: the class brace is the one before
    body = "\n".join("    " + l if l else "" for l in method.splitlines())
    return code[:end].rstrip() + "\n\n" + body + "\n" + code[end:]


def _add_import(code: str, line: str, kind: str) -> str:
    if line in code:
        return code
    imports = [m.end() for m in re.finditer(r"^(import|using)\s[^\n]*\n", code, re.M)]
    pos = imports[-1] if imports else 0
    return code[:pos] + line + "\n" + code[pos:]


def _set_attr(form: str, widget: str, kind: str, attr: str, value: str) -> str:
    el = _element(form, widget, kind)
    if not el:
        raise FormError(f"{widget} wasn't found in the form.")
    tag = el.group(0)
    if re.search(rf'\b{attr}\s*=', tag):
        return form
    end = len(tag) - (2 if tag.endswith("/>") else 1)
    new_tag = tag[:end].rstrip() + f' {attr}="{value}"' + tag[end:]
    return form[:el.start()] + new_tag + form[el.end():]


def _java(b: Binding, items) -> dict[str, str]:
    form, code = _read(b.form), _read(b.code)
    for widget, cls, event in items:
        name = handler_name(b, widget, event)
        form = _set_attr(form, widget, "java", "onAction", f"#{name}")
        if f" {name}(" not in code:
            code = _insert_method(code, f"@FXML\nprivate void {name}(ActionEvent event) {{\n"
                                        f"    // TODO: what happens when {widget} {_describe(event)}\n}}")
    code = _add_import(code, "import javafx.event.ActionEvent;", "java")
    code = _add_import(code, "import javafx.fxml.FXML;", "java")
    return {b.form: form, b.code: code}


def _csharp(b: Binding, items) -> dict[str, str]:
    form, code = _read(b.form), _read(b.code)
    for widget, cls, event in items:
        name = handler_name(b, widget, event)
        args, ns = next(((a, n) for e, a, n in AV_EVENTS.get(cls, []) if e == event), ("RoutedEventArgs",
                                                                                      "Avalonia.Interactivity"))
        form = _set_attr(form, widget, "csharp", event, name)
        if f" {name}(" not in code:
            code = _insert_method(code, f"private void {name}(object? sender, {args} e)\n{{\n"
                                        f"    // TODO: what happens when {widget} {_describe(event)}\n}}")
        code = _add_import(code, f"using {ns};", "csharp")
    return {b.form: form, b.code: code}
