# Designing windows

Instead of writing every button in code, you can **draw your window in a visual designer** and keep the code for what happens when it's used. Py Design Studio has its own designer built in, and works with the toolkits' own designers too.

| Language | Toolkit | Form file | Py Design Studio's designer | External designer |
|---|---|---|---|---|
| Python | Qt (PySide6) | `.ui` | ✓ | **Qt Designer** |
| C++ | Qt 6 | `.ui` | ✓ | **Qt Designer** |
| Java | JavaFX | `.fxml` | ✓ | **Scene Builder** |
| C# | Avalonia | `.axaml` | ✓ | — |

## Start a designer project

1. **File → New Project…**, pick the language, and choose the template **Desktop GUI App — visual designer**.
2. Py Design Studio creates a form (e.g. `mainwindow.ui`) and the code that loads it, with a working example: a text field and a **Say Hello** button.
3. When the project opens, Py Design Studio offers the extensions it needs to build and run it (for example **JavaFX**). Py Design Studio's own designer needs nothing extra.
4. Press **Ctrl+F5** to run it.

![New Project with the visual designer template](../screenshots/28_new_designer_project.png)

## Py Design Studio's own designer

**Double-click a form** in the Explorer and it opens in Py Design Studio's designer, inside Py Design Studio:

![Py Design Studio's designer with a Qt form](../screenshots/12_designer_qt.png)

- **Left: the palette.** Drag a widget onto the form, or double-click it to add it to the selected container. A blue line or box shows where it will go.
- **Middle: the form.** Click a widget to select it, drag it to move it, right-click for more. Select the window and drag its corner handle to resize it.
- **Right, top: the object tree.** Every widget and container in the window; click one to select it.
- **Right, bottom: properties.** Name, text, placeholder, items, minimum and maximum, tooltip, enabled, and the layout of containers. Names must be unique and start with a letter.

**Layouts.** The window, **Panels** and **Group Boxes** arrange their widgets in one of four ways: **Vertical** (one under another), **Horizontal** (side by side), **Grid** (rows and columns), or **Free** (place anywhere). Change it under *Layout* in Properties, or right-click → *Layout*. In vertical and horizontal layouts the arrow keys move a widget earlier or later. In a grid, drop beside a widget to start a new column, or between rows to insert a row. In a free layout, widgets snap to an 8-pixel grid and to the edges of other widgets; the arrow keys move the selected widget 1 pixel (Shift: 8 pixels), and the corner handle resizes it.

![Free layout in an Avalonia form](../screenshots/16_designer_avalonia_free.png)

While you drag in a free layout, pink **alignment guides** show when the widget lines up with another one:

![Alignment guides](../screenshots/30_designer_alignment_guides.png)

**Toolbar:**

| Button | Does |
|---|---|
| ↶ ↷ | Undo / Redo (Ctrl+Z / Ctrl+Y) |
| 🗑 ⧉ | Delete (Del) / Duplicate (Ctrl+D) the selected widget |
| ⚡ Event Handler | Add (or open) the selected widget's event handler: see below |
| ▶ Preview | Try the window: type, tick and click as in the real app |
| Open in External Designer | Qt Designer or Scene Builder (Qt and JavaFX forms) |
| ‹/› Code | The form's text (XML). The **◧ Design** button beside the tabs brings you back |

![Preview](../screenshots/13_designer_preview.png)

The designer and the text are **the same document**: changes in either show in the other, the tab gets the unsaved dot, and **Ctrl+S** saves the form. Anything the designer doesn't edit itself (a tab widget, a table, menus and actions, custom attributes) is kept exactly as it was and shown as *Other widget*; you can still move or delete it.

![JavaFX form in a grid](../screenshots/15_designer_javafx.png)

**Event handlers.** **Double-click a widget** (or ⚡ Event Handler). Py Design Studio saves the form, adds an empty handler for the widget's main event (*clicked*, *toggled*, *onAction*, *Click*…) to your code if it isn't there yet, and opens the code at it. For other events, use **Connect Widgets to Code…** below.

If a form isn't valid XML, Py Design Studio opens it in Code view and says what's wrong; fix it and click ◧ Design.

## Using an external designer

![Qt Designer with a Py Design Studio project's form](../screenshots/22_external_qt_designer.png)

Right-click a form → **Open in External Designer** (or the toolbar button) to use **Qt Designer** (`.ui`) or **Scene Builder** (`.fxml`). Design the window there and **save**. Py Design Studio notices the save and reloads the form. If the designer isn't installed, Py Design Studio offers to install it.

Right-click a form in the Explorer for:
- **Open in Py Design Studio Designer**
- **Open in External Designer**
- **Open as Text**
- **Connect Widgets to Code…** (below)

The same actions are in the **Edit** menu for the open form. To choose what double-click does (Py Design Studio's designer, the external designer, or text), change **Preferences → Editor → Open form files**.

## Connecting widgets to code

Give your widgets names in the designer (in Py Design Studio's designer: *Name*; Qt Designer: *objectName*; Scene Builder: *fx:id*). Then right-click the form → **Connect Widgets to Code…**:

![Connect Widgets to Code](../screenshots/29_connect_widgets.png)

1. Every named widget is listed with the events it offers: *clicked*, *textChanged*, *toggled*, *onAction*, *Click*, and so on. Events that already have code are ticked and greyed.
2. Tick the ones you want and click **Add Handlers**.
3. Py Design Studio writes an empty handler for each, connects it, and opens the code at the first one. Fill in what should happen.

| Toolkit | What Py Design Studio writes |
|---|---|
| Python + Qt | `self.ui.<widget>.<signal>.connect(...)` and a method `on_<widget>_<signal>` |
| C++ + Qt | A slot `on_<widget>_<signal>()` in the header and the .cpp. Qt connects it automatically |
| JavaFX | `onAction="#on<Widget>Action"` in the .fxml and an `@FXML` method in the controller |
| Avalonia | `Click="On<Widget>Click"` (or the event's name) in the .axaml and a method in the code-behind |

Py Design Studio finds the code by convention: Python, the `.py` file that loads the form; C++, `<form>.h` and `<form>.cpp`; JavaFX, the form's `fx:controller` class; Avalonia, `<form>.axaml.cs`. The starter projects include small marker comments (e.g. `# --- Py Design Studio: handlers ---`) that show where new code goes. Keep them.

## Building, running and packaging

- **Python:** the form is loaded when the program starts, so changes show on the next Run. **Build** checks that every form is valid.
- **C++:** CMake turns the form into code (`AUTOUIC`) during the build.
- **Java:** Py Design Studio adds JavaFX to the build and copies `.fxml` files next to the compiled classes.
- **C#:** forms are compiled with the project.
- **Packaging** includes the forms (Python bundles `.ui` files; Java puts `.fxml` in the app). JavaFX apps can be packaged as a Linux .deb for now; the .deb installs JavaFX (`openjfx`) with them.

## Good to know

- **Qt Designer** is installed from PySide6 into Py Design Studio's own tools folder, the same on Linux, Windows and macOS (about 600 MB on disk).
- **Scene Builder** comes from Flathub on Linux (for your user, no password), winget on Windows, and Homebrew on macOS.
- Avalonia has no standalone designer of its own; Py Design Studio's designer edits `.axaml` files. Preview draws them with Qt widgets, so Run shows Avalonia's own look.
- Py Design Studio's designer covers the common widgets. For special widgets (tables, tab pages, menus) use the external designer or Code view; Py Design Studio keeps them when you edit the rest.
