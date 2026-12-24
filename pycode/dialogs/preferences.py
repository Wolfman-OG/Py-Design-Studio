"""Preferences dialog. Changes apply immediately and are saved automatically.

Pages for later phases (Extensions, AI & MCP) are shown but disabled so the
layout is final from day one.
"""
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QGroupBox, QHBoxLayout, QLabel, QListWidget, QPushButton,
                               QRadioButton, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)


def _phase_note(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("PhaseNote")
    label.setWordWrap(True)
    return label


class PreferencesDialog(QDialog):
    setup_requested = Signal()
    connect_requested = Signal()
    check_updates_requested = Signal()
    help_requested = Signal(str)

    def __init__(self, settings, manager=None, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.manager = manager
        self.setWindowTitle("Preferences")
        self.resize(760, 600)

        self.pages = QListWidget()
        self.pages.setFixedWidth(170)
        self.stack = QStackedWidget()
        for name, page in (("Appearance", self._appearance()),
                           ("Code Completion", self._completion()),
                           ("Editor", self._editor()),
                           ("Extensions", self._extensions()),
                           ("AI Models", self._ai_models()),
                           ("AI & MCP", self._ai())):
            self.pages.addItem(name)
            self.stack.addWidget(page)
        self.pages.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.pages.setCurrentRow(0)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.accept)

        body = QHBoxLayout()
        body.addWidget(self.pages)
        body.addWidget(self.stack, 1)
        layout = QVBoxLayout(self)
        layout.addLayout(body)
        layout.addWidget(_phase_note("Changes are applied and saved immediately."))
        bottom = QHBoxLayout()
        help_btn = QPushButton("Help")
        help_btn.setToolTip("Open the User Guide for this page")
        help_btn.clicked.connect(lambda: self.help_requested.emit(
            self.pages.currentItem().text() if self.pages.currentItem() else ""))
        bottom.addWidget(help_btn)
        bottom.addStretch()
        bottom.addWidget(buttons)
        layout.addLayout(bottom)

    def show_page(self, name: str):
        items = self.pages.findItems(name, Qt.MatchExactly)
        if items:
            self.pages.setCurrentItem(items[0])

    # ---- pages ----------------------------------------------------------
    def _appearance(self) -> QWidget:
        page = QWidget()
        box = QGroupBox("Theme")
        group = QButtonGroup(page)
        vbox = QVBoxLayout(box)
        current = self.settings.get("appearance.theme")
        options = [("light", "Light"), ("dark", "Dark"), ("system", "Follow system")]
        themes = self.manager.themes() if self.manager else []
        options += [(f"ext:{t['id']}", f"{t['name']}  (extension)") for t in themes]
        for value, text in options:
            radio = QRadioButton(text)
            radio.setChecked(current == value)
            radio.toggled.connect(lambda on, v=value: on and self.settings.set("appearance.theme", v))
            group.addButton(radio)
            vbox.addWidget(radio)
        layout = QVBoxLayout(page)
        layout.addWidget(box)
        layout.addWidget(_phase_note("More themes are available in the Extensions panel (category: Themes)."))
        layout.addWidget(self._app_icon_box())
        layout.addStretch()
        return page

    def _app_icon_box(self) -> QGroupBox:
        from pycode import app_icon
        st = self.settings
        config_dir = os.path.dirname(st.path)
        box = QGroupBox("App icon")
        row = QHBoxLayout(box)
        preview = QLabel()
        preview.setFixedSize(64, 64)
        preview.setAlignment(Qt.AlignCenter)
        text = QLabel()
        text.setWordWrap(True)

        def refresh():
            path = app_icon.current_png(st, config_dir)
            preview.setPixmap(QPixmap(path).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            custom = path != app_icon.DEFAULT_PNG
            text.setText(("Your own image." if custom else "Py Design Studio's standard icon.") +
                         " Shown on the window, the taskbar/dock and the About box. App-menu launchers and "
                         "shortcuts follow it once Py Design Studio is installed with its installer.")
            reset.setEnabled(custom)

        def choose():
            from PySide6.QtWidgets import QFileDialog, QMessageBox
            path, _ = QFileDialog.getOpenFileName(self, "Choose an image for Py Design Studio's icon", os.path.expanduser("~"),
                                                  app_icon.FILTER)
            if not path:
                return
            ok, message = app_icon.prepare(path, config_dir)
            if ok:
                n = int(str(st.get("appearance.app_icon", "custom:0")).partition(":")[2] or 0) + 1
                st.set("appearance.app_icon", f"custom:{n}")
                refresh()
                if message != "Icon updated.":
                    QMessageBox.information(self, "App icon", message)
            else:
                QMessageBox.warning(self, "App icon", message)

        def do_reset():
            app_icon.reset(config_dir)
            st.set("appearance.app_icon", "")
            refresh()

        choose_btn = QPushButton("Choose Image…")
        choose_btn.clicked.connect(choose)
        reset = QPushButton("Reset to Default")
        reset.clicked.connect(do_reset)
        buttons = QVBoxLayout()
        buttons.addWidget(choose_btn)
        buttons.addWidget(reset)
        buttons.addStretch()
        row.addWidget(preview)
        row.addWidget(text, 1)
        row.addLayout(buttons)
        refresh()
        return box

    def _completion(self) -> QWidget:
        page = QWidget()
        auto = QCheckBox("Auto Code Completion")
        auto.setChecked(self.settings.get("editor.auto_completion"))
        auto.toggled.connect(lambda on: self.settings.set("editor.auto_completion", on))
        info = QLabel("When ON, suggestions pop up as you type. When OFF, press Ctrl+Space to ask for them.\n\n"
                      "Phase 1 suggests keywords and words from the open file (JavaScript gets full "
                      "suggestions). Phase 8 adds language servers for every language.")
        info.setWordWrap(True)

        ai = QGroupBox("AI line completion")
        form = QFormLayout(ai)
        on = QCheckBox("Suggest the rest of the line with AI (grey text)")
        on.setChecked(bool(self.settings.get("ai.line_completion")))
        on.toggled.connect(lambda v: self.settings.set("ai.line_completion", v))
        form.addRow(on)
        form.addRow(QLabel("Tab accepts · Esc dismisses · Alt+\\ asks for a suggestion"))
        self._provider_rows(form, "completion")
        delay = QSpinBox()
        delay.setRange(100, 3000)
        delay.setSingleStep(100)
        delay.setSuffix(" ms")
        delay.setValue(int(self.settings.get("ai.completion_delay_ms", 400) or 400))
        delay.valueChanged.connect(lambda v: self.settings.set("ai.completion_delay_ms", v))
        form.addRow("Wait after typing:", delay)

        layout = QVBoxLayout(page)
        layout.addWidget(auto)
        layout.addWidget(info)
        layout.addSpacing(12)
        layout.addWidget(ai)
        layout.addWidget(_phase_note("Small, fast models work best for line completion (for example "
                                     "qwen2.5-coder:1.5b with Ollama, or Claude Haiku)."))
        layout.addStretch()
        return page

    def _editor(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        size = QSpinBox()
        size.setRange(8, 40)
        size.setValue(self.settings.get("editor.font_size"))
        size.valueChanged.connect(lambda v: self.settings.set("editor.font_size", v))
        tab = QSpinBox()
        tab.setRange(1, 8)
        tab.setValue(self.settings.get("editor.tab_size"))
        tab.valueChanged.connect(lambda v: self.settings.set("editor.tab_size", v))
        wrap = QCheckBox("Word wrap")
        wrap.setChecked(self.settings.get("editor.word_wrap"))
        wrap.toggled.connect(lambda on: self.settings.set("editor.word_wrap", on))
        minimap = QCheckBox("Show minimap")
        minimap.setChecked(self.settings.get("editor.minimap"))
        minimap.toggled.connect(lambda on: self.settings.set("editor.minimap", on))
        form.addRow("Font size:", size)
        form.addRow("Tab size:", tab)
        form.addRow(wrap)
        form.addRow(minimap)
        forms_box = QComboBox()
        forms_box.addItems(["in Py Design Studio's designer", "in an external designer (Qt Designer, Scene Builder)",
                            "as text in the editor"])
        modes = ["builtin", "designer", "editor"]
        current = self.settings.get("designer.open_forms_with", "builtin")
        forms_box.setCurrentIndex(modes.index(current) if current in modes else 0)
        forms_box.currentIndexChanged.connect(lambda i: self.settings.set("designer.open_forms_with", modes[i]))
        form.addRow("Open form files (.ui, .fxml, .axaml):", forms_box)
        return page

    def _extensions(self) -> QWidget:
        page = QWidget()
        box = QGroupBox("When a project needs extensions you don't have")
        group = QButtonGroup(page)
        vbox = QVBoxLayout(box)
        mode = self.settings.get("extensions.install_mode")
        for value, text in (("auto", "Install them automatically"), ("ask", "Ask me first"), ("never", "Never — I'll install them myself")):
            radio = QRadioButton(text)
            radio.setChecked(mode == value)
            radio.toggled.connect(lambda on, v=value: on and self.settings.set("extensions.install_mode", v))
            group.addButton(radio)
            vbox.addWidget(radio)
        update = QCheckBox("Auto-update installed extensions")
        update.setChecked(self.settings.get("extensions.auto_update"))
        update.toggled.connect(lambda on: self.settings.set("extensions.auto_update", on))

        source = QGroupBox("Extension source")
        fs = QFormLayout(source)
        url = QLabel(self.settings.get("extensions.registry_url"))
        url.setWordWrap(True)
        fs.addRow("Registry:", url)
        others = QCheckBox("Allow other extension sources (unverified)")
        others.setChecked(self.settings.get("extensions.allow_other_sources"))
        others.setEnabled(False)
        fs.addRow(others)
        fs.addRow(_phase_note("Only your own registry is used for now. Other sources can be switched on in a later version."))

        setup = QPushButton("Run Setup Again…")
        setup.clicked.connect(self.setup_requested)

        layout = QVBoxLayout(page)
        layout.addWidget(box)
        layout.addWidget(update)
        layout.addWidget(source)
        layout.addWidget(setup)
        pycode_updates = QGroupBox("Py Design Studio updates")
        ul = QHBoxLayout(pycode_updates)
        auto = QCheckBox("Check for new versions of Py Design Studio once a day")
        auto.setChecked(bool(self.settings.get("updates.check_automatically", True)))
        auto.toggled.connect(lambda v: self.settings.set("updates.check_automatically", v))
        check_now = QPushButton("Check Now")
        check_now.clicked.connect(self.check_updates_requested.emit)
        ul.addWidget(auto, 1)
        ul.addWidget(check_now)
        layout.addWidget(pycode_updates)
        layout.addStretch()
        return page

    # ---- AI models & providers (Phase 10) -------------------------------------------------------
    def _provider_rows(self, form: QFormLayout, purpose: str):
        """Provider + model rows for "chat" or "completion"."""
        from pycode.ai import providers as pr
        st = self.settings
        provider = QComboBox()
        kinds = list(pr.KINDS)
        provider.addItems([pr.KINDS[k] for k in kinds])
        current = st.get(f"ai.{purpose}_provider", "ollama")
        provider.setCurrentIndex(kinds.index(current) if current in kinds else 0)
        model = QComboBox()
        model.setEditable(True)
        model.setMinimumWidth(240)
        refresh = QPushButton("Refresh List")
        status = QLabel()
        status.setWordWrap(True)
        status.setObjectName("PhaseNote")

        def kind():
            return kinds[provider.currentIndex()]

        def load(names=None):
            k = kind()
            saved = st.get(f"ai.{k}.{purpose}_model", "") or ""
            model.blockSignals(True)
            model.clear()
            items = list(dict.fromkeys([saved] + (names or []) + pr.SUGGESTED[k][purpose]))
            model.addItems([i for i in items if i])
            model.setEditText(saved)
            model.blockSignals(False)

        def provider_changed(_i):
            st.set(f"ai.{purpose}_provider", kind())
            status.setText("")
            load()

        def model_changed(text):
            st.set(f"ai.{kind()}.{purpose}_model", text.strip())

        def fetch():
            status.setText("Asking for the list of models…")
            cfg = pr.ProviderConfig(st, kind(), purpose)

            def got(names, error):
                if error:
                    status.setText(error)
                else:
                    status.setText(f"{len(names)} models available." if names else
                                   "No models found." + (" Download one with: ollama pull qwen2.5-coder:7b"
                                                         if kind() == "ollama" else ""))
                    load(names)
            pr.list_models(cfg, got)

        provider.currentIndexChanged.connect(provider_changed)
        model.currentTextChanged.connect(model_changed)
        refresh.clicked.connect(fetch)
        load()
        row = QHBoxLayout()
        row.addWidget(model, 1)
        row.addWidget(refresh)
        form.addRow("Provider:", provider)
        form.addRow("Model:", row)
        form.addRow(status)

    def _ai_models(self) -> QWidget:
        from pycode.ai import providers as pr
        from pycode.git import credentials
        st = self.settings
        page = QWidget()
        chat = QGroupBox("AI chat (the AI CHAT panel)")
        cform = QFormLayout(chat)
        self._provider_rows(cform, "chat")

        conn = QGroupBox("Connections")
        form = QFormLayout(conn)
        from PySide6.QtWidgets import QInputDialog, QLineEdit
        for kind, label in (("ollama", "Ollama address:"), ("openai", "OpenAI-compatible address:")):
            edit = QLineEdit(st.get(f"ai.{kind}.url") or pr.DEFAULT_URLS[kind])
            edit.editingFinished.connect(lambda e=edit, k=kind: st.set(f"ai.{k}.url", e.text().strip()
                                                                       or pr.DEFAULT_URLS[k]))
            form.addRow(label, edit)
        for kind, name in (("anthropic", "Anthropic API key:"), ("openai", "OpenAI-compatible API key:")):
            row = QHBoxLayout()
            state = QLabel()
            set_btn = QPushButton("Set Key…")
            remove = QPushButton("Remove")

            def refresh(state=state, remove=remove, kind=kind):
                has = bool(pr.api_key(kind))
                state.setText("Saved ✓" if has else "Not set")
                remove.setEnabled(has)

            def set_key(kind=kind, refresh=refresh):
                key, ok = QInputDialog.getText(self, "API key", f"Paste your {pr.KINDS[kind]} API key:",
                                               QLineEdit.Password)
                if ok and key.strip():
                    where = credentials.save_secret(f"ai-{kind}-key", key.strip())
                    refresh()
                    st.set(f"ai.{kind}.key_saved", where)        # only a marker; the key isn't stored here

            def remove_key(kind=kind, refresh=refresh):
                credentials.delete_secret(f"ai-{kind}-key")
                st.set(f"ai.{kind}.key_saved", "")
                refresh()
            set_btn.clicked.connect(set_key)
            remove.clicked.connect(remove_key)
            row.addWidget(state, 1)
            row.addWidget(set_btn)
            row.addWidget(remove)
            refresh()
            form.addRow(name, row)
        layout = QVBoxLayout(page)
        layout.addWidget(chat)
        layout.addWidget(conn)
        layout.addWidget(_phase_note(
            "Ollama runs models on your computer: install it from ollama.com, then e.g. "
            "\"ollama pull qwen2.5-coder:7b\". With a cloud provider, the current file, the selection and "
            "anything the AI reads with tools are sent to that company. API keys are kept in the system keychain."))
        layout.addStretch()
        return page

    def _ai(self) -> QWidget:
        st = self.settings
        page = QWidget()
        box = QGroupBox("MCP server (lets Claude and local AI tools work in Py Design Studio)")
        form = QVBoxLayout(box)
        enabled = QCheckBox("Turn on Py Design Studio's MCP server")
        enabled.setChecked(bool(st.get("mcp.enabled")))
        enabled.toggled.connect(lambda v: st.set("mcp.enabled", v))
        form.addWidget(enabled)

        form.addWidget(QLabel("What AI tools may do:"))
        group = QButtonGroup(page)
        current = {"read_write": "ask", "full": "trusted"}.get(st.get("mcp.access", "ask"), st.get("mcp.access", "ask"))
        for value, text in (("read", "Read only: look at files, problems and Git status, nothing else"),
                            ("ask", "Ask me before changes, builds and runs (recommended)"),
                            ("trusted", "Trusted: change files, build and run without asking\n"
                                        "(shell commands, pushing to GitHub and other folders still ask)")):
            rb = QRadioButton(text)
            rb.setChecked(current == value)
            rb.toggled.connect(lambda on, v=value: on and st.set("mcp.access", v))
            group.addButton(rb)
            form.addWidget(rb)

        show = QCheckBox("Open files the AI changes in the editor, so I can see them")
        show.setChecked(bool(st.get("mcp.show_changes", True)))
        show.toggled.connect(lambda v: st.set("mcp.show_changes", v))
        form.addWidget(show)

        form.addWidget(QLabel("Folders AI tools may use besides the open project:"))
        folders = QListWidget()
        folders.setMaximumHeight(70)
        folders.addItems(st.get("mcp.extra_folders", []) or [])
        row = QHBoxLayout()
        add = QPushButton("Add Folder…")
        remove = QPushButton("Remove")

        def add_folder():
            from PySide6.QtWidgets import QFileDialog
            path = QFileDialog.getExistingDirectory(self, "Allow AI tools to use this folder")
            if path and path not in (st.get("mcp.extra_folders", []) or []):
                st.set("mcp.extra_folders", (st.get("mcp.extra_folders", []) or []) + [path])
                folders.addItem(path)

        def remove_folder():
            item = folders.currentItem()
            if item:
                st.set("mcp.extra_folders", [f for f in st.get("mcp.extra_folders", []) if f != item.text()])
                folders.takeItem(folders.row(item))
        add.clicked.connect(add_folder)
        remove.clicked.connect(remove_folder)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch()
        form.addWidget(folders)
        form.addLayout(row)

        row2 = QHBoxLayout()
        forget = QPushButton("Forget All \u201cAlways Allow\u201d Choices")
        forget.clicked.connect(lambda: (st.set("mcp.always_allowed", {}), forget.setText("Forgotten ✓")))
        connect = QPushButton("Connect AI Tools…")
        connect.clicked.connect(lambda: (self.accept(), self.connect_requested.emit()))
        row2.addWidget(forget)
        row2.addStretch()
        row2.addWidget(connect)
        form.addLayout(row2)

        port_row = QHBoxLayout()
        port = QSpinBox()
        port.setRange(0, 65535)
        port.setSpecialValueText("Automatic")
        port.setValue(int(st.get("mcp.port", 0) or 0))
        port.valueChanged.connect(lambda v: st.set("mcp.port", v))
        port_row.addWidget(QLabel("Port (localhost only):"))
        port_row.addWidget(port)
        port_row.addStretch()
        form.addLayout(port_row)

        layout = QVBoxLayout(page)
        layout.addWidget(box)
        layout.addWidget(_phase_note("Every request from AI tools and Py Design Studio's own AI chat is listed in the "
                                     "AI ACTIVITY tab."))
        layout.addStretch()
        return page
