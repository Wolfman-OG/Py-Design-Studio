"""Py Design Studio main window: activity bar, Explorer, editor tabs, bottom panel, menus, status bar."""
import os

from PySide6.QtCore import QByteArray, Qt, QTimer
from PySide6.QtCore import QUrl
from PySide6.QtGui import QIcon, QAction, QActionGroup, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QFileDialog, QLabel, QMainWindow, QMenu,
                               QHBoxLayout, QMessageBox, QProgressBar, QSplitter, QStackedWidget, QStyle,
                               QTabWidget, QToolBar, QToolButton, QVBoxLayout, QWidget)

from pycode import __app_name__, __version__, languages, themes
from pycode.build.controller import BuildController
from pycode.cloud.controller import CloudBuild
from pycode.dialogs.clone_dialog import CloneDialog
from pycode.dialogs.diff_view import DiffDialog
from pycode.dialogs.extension_creator import ExtensionCreator
from pycode.dialogs.github_signin import SignInDialog
from pycode.dialogs.publish_repo import PublishDialog
from pycode.dialogs.run_config import RunConfigDialog
from pycode.debug.session import DebugSession
from pycode.lsp.manager import LspManager
from pycode import app_icon
from pycode.ai.completion import AiCompleter
from pycode.mcp.server import McpServer
from pycode.panels.ai_chat import AiChatPanel
from pycode.panels.ai_activity import AiActivityPanel
from pycode.panels.debug_panel import DebugConsole, DebugPanel
from pycode.dialogs.new_project import NewProjectDialog
from pycode.dialogs.package_dialog import PackageDialog
from pycode.dialogs.preferences import PreferencesDialog
from pycode.dialogs.setup_wizard import SetupWizard
from pycode.editor.editor_area import EditorArea
from pycode.extensions import detect
from pycode.extensions.manager import ExtensionManager
from pycode.git.account import GitHubAccount
from pycode.git.gitcli import web_url
from pycode.git.scm import SourceControl
from pycode.packager.controller import PackageController
from pycode.panels.banner import Banner
from pycode.panels.cloud_panel import CloudPanel
from pycode.panels.extensions_panel import ExtensionsPanel
from pycode.panels.file_tree import FileTree
from pycode.panels.output_panel import OutputPanel
from pycode.panels.problems_panel import ProblemsPanel
from pycode.panels.source_control import SourceControlPanel
from pycode.panels.xterm_terminal import create_terminal
from pycode.panels.welcome import WelcomePage

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))



class MainWindow(QMainWindow):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.folder = ""
        self.resolved_theme = "dark"
        self._force_close = False
        self._prefs_dialog = None
        self._asked_this_session: set[str] = set()   # extension ids already offered this session
        self.manager = ExtensionManager(settings, parent=self)
        self.account = GitHubAccount(settings, self)

        self.setWindowTitle(__app_name__)
        # first size: 1280×800, or 90% of a smaller screen (centred)
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            w, h = min(1280, int(avail.width() * 0.9)), min(800, int(avail.height() * 0.9))
            self.setGeometry(avail.x() + (avail.width() - w) // 2, avail.y() + (avail.height() - h) // 2, w, h)
        else:
            self.resize(1280, 800)

        # ---- widgets ----
        self.welcome = WelcomePage()
        self.editor = EditorArea(self.welcome)
        self.file_tree = FileTree()
        self.ext_panel = ExtensionsPanel(self.manager)
        self.sidebar = QStackedWidget()
        self.sidebar.addWidget(self.file_tree)
        self.sidebar.addWidget(self.ext_panel)
        self.banner = Banner()
        editor_box = QWidget()
        eb = QVBoxLayout(editor_box)
        eb.setContentsMargins(0, 0, 0, 0)
        eb.setSpacing(0)
        eb.addWidget(self.banner)
        eb.addWidget(self.editor)
        self.terminal = create_terminal(self.manager.extra_paths)
        self.output = OutputPanel()
        self.problems = ProblemsPanel()
        self.scm = SourceControl(self, self.account)
        self.scm_panel = SourceControlPanel(self.scm, self.account)
        self.sidebar.addWidget(self.scm_panel)
        self.breakpoints: dict[str, list[int]] = {}           # file path -> breakpoint lines
        self.debug = DebugSession(self)
        self.debug_panel = DebugPanel(self.debug, self)
        self.sidebar.addWidget(self.debug_panel)
        self.debug_console = DebugConsole(self.debug)

        self.panel = QTabWidget()
        self.panel.setObjectName("BottomPanel")
        self.panel.setDocumentMode(True)
        self.panel.addTab(self.terminal, "TERMINAL")
        self.panel.addTab(self.output, "OUTPUT")
        self.panel.addTab(self.problems, "PROBLEMS")
        self.builder = BuildController(self)
        self.packager = PackageController(self)
        self.cloud = CloudBuild(self)
        self.cloud_panel = CloudPanel(self.cloud)
        self.panel.addTab(self.cloud_panel, "CLOUD BUILD")
        self.panel.addTab(self.debug_console, "DEBUG CONSOLE")
        self.lsp = LspManager(self)
        self.mcp = McpServer(self, os.path.dirname(self.settings.path))
        self.ai_activity = AiActivityPanel(self)
        self.panel.addTab(self.ai_activity, "AI ACTIVITY")
        self.ai_chat = AiChatPanel(self)
        self.sidebar.addWidget(self.ai_chat)                 # sidebar page 4
        self.completer = AiCompleter(self)
        from pycode.updater import Updater
        self.updater = Updater(self)
        from pycode.designer.controller import DesignerController
        self.designer = DesignerController(self)
        self._help_window = None

        self.right = QSplitter(Qt.Vertical)
        self.right.addWidget(editor_box)
        self.right.addWidget(self.panel)
        self.right.setStretchFactor(0, 3)
        self.right.setStretchFactor(1, 1)
        self.right.setSizes([560, 220])

        # Small fixed minimums, so the window fits (and can be maximized on) screens as narrow as 1024 px.
        # Without them the widest label or panel decides the minimum, and Linux window managers hide the
        # maximize button when that minimum is wider than the screen.
        self.sidebar.setMinimumWidth(170)
        editor_box.setMinimumSize(360, 160)
        self.panel.setMinimumSize(360, 80)

        self.main = QSplitter(Qt.Horizontal)
        self.main.addWidget(self.sidebar)
        self.main.addWidget(self.right)
        self.main.setStretchFactor(1, 1)
        self.main.setSizes([260, 1020])
        self.setCentralWidget(self.main)

        self._build_activity_bar()
        self._build_menus()
        self._build_status_bar()
        self._connect()

        self.apply_theme()
        self.apply_editor_options()
        self._restore_session()
        self.output.log(f"{__app_name__} {__version__} started — editor: {self.editor.engine.engine_name}")
        self.output.log(f"Extensions: {len(self.manager.installed_ids())} installed, "
                        f"{len(self.manager.registry.all())} available ({self.manager.registry.source} list)")
        QTimer.singleShot(1500, self.manager.registry.refresh)
        if not settings.get("extensions.setup_completed"):
            QTimer.singleShot(600, lambda: self.run_setup(first_launch=True))
        elif self.manager.interrupted_at_start:
            QTimer.singleShot(800, self._check_interrupted_installs)

    def _check_interrupted_installs(self):
        """An install was cut off when the app last closed: work out what it changed, then show it."""
        records = list(self.manager.interrupted_at_start)
        self.manager.interrupted_at_start = []
        for rec in records:
            self.output.log(f"⚠ The installation of {rec['name']} was interrupted when {__app_name__} closed "
                            "(see Extensions → History…).")
        pending = {"n": len(records)}

        def done():
            pending["n"] -= 1
            if pending["n"] == 0:
                attention = [r for r in records if r in self.manager.journal.needs_attention()]
                if attention:
                    self.open_install_history(attention[-1]["id"])

        for rec in records:
            self.manager.analyze_interrupted(rec, done)

    def open_install_history(self, select: str = ""):
        from pycode.dialogs.install_history import InstallHistoryDialog
        old = getattr(self, "_history_dialog", None)
        if old is not None:
            old.close()
        self._history_dialog = InstallHistoryDialog(self.manager, select, self)
        self._history_dialog.show()
        self._history_dialog.raise_()

    # ======================================================================
    # Layout pieces
    # ======================================================================
    def _build_activity_bar(self):
        bar = QToolBar("Activity Bar")
        bar.setObjectName("ActivityBar")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setOrientation(Qt.Vertical)
        bar.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.addToolBar(Qt.LeftToolBarArea, bar)
        style = self.style()

        self.act_explorer = QAction(style.standardIcon(QStyle.SP_DirIcon), "Explorer (Ctrl+Shift+E)", self)
        self.act_extensions = QAction(style.standardIcon(QStyle.SP_FileDialogContentsView),
                                      "Extensions (Ctrl+Shift+X)", self)
        self.act_scm = QAction(style.standardIcon(QStyle.SP_BrowserReload), "Source Control (Ctrl+Shift+G)", self)
        self.act_debug = QAction(style.standardIcon(QStyle.SP_MediaPlay), "Run and Debug (Ctrl+Shift+D)", self)
        self.act_chat = QAction(QIcon(os.path.join(app_icon.RESOURCES, "chat.svg")), "AI Chat (Ctrl+Alt+I)", self)
        self._activity_acts = (self.act_explorer, self.act_extensions, self.act_scm, self.act_debug, self.act_chat)
        for index, act in enumerate(self._activity_acts):
            act.setCheckable(True)
            act.triggered.connect(lambda checked, i=index: self._activity_clicked(i, checked))
            bar.addAction(act)
        self.act_explorer.setChecked(True)


    def _build_menus(self):
        mb = self.menuBar()

        # ---- File ----
        m = mb.addMenu("&File")
        new_file_menu = m.addMenu("New &File")
        new_file_menu.addAction("Plain Text", lambda: self.editor.new_document("plaintext"),
                                QKeySequence.New)
        new_file_menu.addSeparator()
        for lang in languages.LANGUAGES:
            new_file_menu.addAction(lang.name, lambda _=False, l=lang: self.editor.new_document(l.monaco))
        m.addAction("New &Project…", self.new_project, QKeySequence("Ctrl+Shift+N"))
        m.addSeparator()
        m.addAction("&Open File…", self.open_file_dialog, QKeySequence.Open)
        m.addAction("Open F&older…", self.open_folder_dialog, QKeySequence("Ctrl+K, Ctrl+O"))
        self.recent_menu = m.addMenu("Open &Recent")
        self.recent_menu.aboutToShow.connect(self._fill_recent_menu)
        m.addSeparator()
        m.addAction("&Save", lambda: self.editor.save(), QKeySequence.Save)
        m.addAction("Save &As…", lambda: self.editor.save(save_as=True), QKeySequence("Ctrl+Shift+S"))
        m.addAction("Save A&ll", lambda: self.editor.save_all(), QKeySequence("Ctrl+Alt+S"))
        m.addSeparator()
        act = m.addAction("&Close Editor", self.editor.close_current, QKeySequence("Ctrl+W"))
        act.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.editor.addAction(act)
        self.sidebar.addAction(act)
        m.addAction("Close Fol&der", self.close_folder)
        m.addSeparator()
        m.addAction("E&xit", self.close, QKeySequence("Ctrl+Q"))

        # ---- Edit ----
        m = mb.addMenu("&Edit")
        for entry in (("&Undo", "undo", QKeySequence.Undo), ("&Redo", "redo", QKeySequence("Ctrl+Y")),
                                None,
                                ("Cu&t", "cut", QKeySequence.Cut), ("&Copy", "copy", QKeySequence.Copy),
                                ("&Paste", "paste", QKeySequence.Paste),
                                ("Select &All", "selectAll", QKeySequence.SelectAll), None,
                                ("&Find", "find", QKeySequence.Find), ("&Replace", "replace", QKeySequence("Ctrl+H")),
                                ("&Go to Line…", "gotoLine", QKeySequence("Ctrl+G")), None,
                                ("Toggle Line &Comment", "comment", QKeySequence("Ctrl+/")),
                                ("Format &Document", "format", QKeySequence("Shift+Alt+F")),
                                ("Trigger &Suggestions", "suggest", QKeySequence("Ctrl+Space")),
                                ("Command &Palette…", "commandPalette", QKeySequence("Ctrl+Shift+P"))):
            if entry is None:
                m.addSeparator()
                continue
            text, name, key = entry
            act = m.addAction(text, lambda _=False, n=name: self._editor_action(n), key)
            # Only active while the editor has focus, so Ctrl+C etc. still reach the terminal.
            act.setShortcutContext(Qt.WidgetWithChildrenShortcut)
            self.editor.addAction(act)
        m.addSeparator()
        m.addAction("Open Form in &Designer", lambda: self.form_action("builtin"))
        m.addAction("Open Form in E&xternal Designer", lambda: self.form_action("designer"))
        m.addAction("Connect Form &Widgets to Code…", lambda: self.form_action("connect"))

        # ---- View ----
        m = mb.addMenu("&View")
        self.act_sidebar = QAction("&Sidebar", self, checkable=True, checked=True)
        self.act_sidebar.setShortcut(QKeySequence("Ctrl+B"))
        self.act_sidebar.toggled.connect(self.sidebar.setVisible)
        m.addAction(self.act_sidebar)
        m.addAction("E&xplorer", lambda: self.show_sidebar(0), QKeySequence("Ctrl+Shift+E"))
        m.addAction("E&xtensions", lambda: self.show_sidebar(1), QKeySequence("Ctrl+Shift+X"))
        m.addAction("&Source Control", lambda: self.show_sidebar(2), QKeySequence("Ctrl+Shift+G"))
        m.addAction("&Run and Debug", lambda: self.show_sidebar(3), QKeySequence("Ctrl+Shift+D"))
        m.addAction("Debug &Console", lambda: self.show_panel_tab("debug"))
        self.act_panel = QAction("&Panel (Terminal / Output)", self, checkable=True, checked=True)
        self.act_panel.setShortcut(QKeySequence("Ctrl+J"))
        self.act_panel.toggled.connect(self.panel.setVisible)
        m.addAction(self.act_panel)
        m.addAction("&Terminal", lambda: self._show_panel(self.terminal), QKeySequence("Ctrl+`"))
        m.addAction("&Output", lambda: self._show_panel(self.output), QKeySequence("Ctrl+Shift+U"))
        m.addSeparator()
        m.addAction("Zoom &In", lambda: self._zoom(1), QKeySequence.ZoomIn)
        m.addAction("Zoom O&ut", lambda: self._zoom(-1), QKeySequence.ZoomOut)
        m.addAction("&Reset Zoom", lambda: self.settings.set("editor.font_size", 14), QKeySequence("Ctrl+0"))
        m.addSeparator()
        self.act_wrap = m.addAction("&Word Wrap", lambda on: self.settings.set("editor.word_wrap", on),
                                    QKeySequence("Alt+Z"))
        self.act_wrap.setCheckable(True)
        self.act_minimap = m.addAction("&Minimap", lambda on: self.settings.set("editor.minimap", on))
        self.act_minimap.setCheckable(True)

        # ---- Build ----
        m = mb.addMenu("&Build")
        m.addAction("&Build", lambda: self.builder.build(), QKeySequence("Ctrl+Shift+B"))
        m.addAction("&Run", self.builder.run, QKeySequence("Ctrl+F5"))
        m.addAction("Start &Debugging / Continue", self.start_or_continue, QKeySequence("F5"))
        m.addAction("&Stop", self.stop_any, QKeySequence("Shift+F5"))
        m.addSeparator()
        act = m.addAction("Toggle &Breakpoint", lambda: self.editor.engine.toggle_breakpoint(), QKeySequence("F9"))
        act.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.editor.addAction(act)
        m.addAction("Step &Over", self.debug.step_over, QKeySequence("F10"))
        m.addAction("Step &Into", self.debug.step_into, QKeySequence("F11"))
        m.addAction("Step O&ut", self.debug.step_out, QKeySequence("Shift+F11"))
        m.addAction("Run Con&figuration…", self.open_run_config)
        m.addSeparator()
        m.addAction("&Clean Build Folder", self.builder.clean)
        m.addAction("Set Up &Python Environment (.venv)", self.builder.setup_python_env)
        m.addAction("Install &npm Dependencies", self.builder.npm_install)
        m.addSeparator()
        m.addAction("&Package…", self.open_package_dialog, QKeySequence("Ctrl+Alt+P"))
        m.addSeparator()
        m.addAction("☁ C&loud Build…", self.cloud.open_dialog, QKeySequence("Ctrl+Alt+C"))
        m.addAction("Cloud Build S&tatus", lambda: (self.show_panel_tab("cloud"), self.cloud.refresh()))

        # ---- Git ----
        m = mb.addMenu("&Git")
        self.act_sign_in = m.addAction("Sign in to GitHub…", self.sign_in)
        self.act_sign_out = m.addAction("Sign Out", self.sign_out)
        m.addSeparator()
        m.addAction("&Clone Repository…", self.clone_repo)
        m.addAction("&Initialize Repository", lambda: self.scm.init())
        m.addAction("&Publish to GitHub…", self.publish_to_github)
        m.addSeparator()
        m.addAction("Co&mmit…", lambda: (self.show_sidebar(2), self.scm_panel.message.setFocus()))
        m.addAction("P&ush", self.scm.push)
        m.addAction("Pu&ll", self.scm.pull)
        m.addAction("&Sync (Pull, then Push)", self.scm.sync)
        m.addSeparator()
        m.addAction("Switch &Branch…", self._show_branch_menu)
        m.addAction("Create B&ranch…", lambda: self.scm.create_branch())
        m.addSeparator()
        m.addAction("Open on &GitHub", self.open_on_github)
        m.addAction("&Refresh", self.scm.refresh)

        # ---- Extensions ----
        m = mb.addMenu("E&xtensions")
        m.addAction("&Browse Extensions", lambda: self.show_extensions("All"))
        m.addAction("&Installed Extensions", lambda: self.show_extensions("Installed"))
        m.addAction("Check for &Updates", self.check_updates)
        m.addSeparator()
        m.addAction("Detect Extensions for This &Project", lambda: self.detect_project(force=True))
        m.addAction("Save Project &Recommendations", self.save_recommendations)
        m.addSeparator()
        m.addAction("&Create Extension…", self.open_extension_creator)
        m.addAction("Run &Setup Again…", self.run_setup)

        # ---- Preferences ----
        m = mb.addMenu("&Preferences")
        self.theme_menu = m.addMenu("&Theme")
        self.theme_group = QActionGroup(self)
        self.theme_actions = {}
        self._fill_theme_menu()
        self.act_completion = QAction("&Auto Code Completion", self, checkable=True)
        self.act_completion.triggered.connect(lambda on: self.settings.set("editor.auto_completion", on))
        m.addAction(self.act_completion)
        m.addSeparator()
        m.addAction("All &Preferences…", self.open_preferences, QKeySequence("Ctrl+,"))

        # ---- AI ----
        m = mb.addMenu("&AI")
        m.addAction("AI &Chat", self.open_ai_chat, QKeySequence("Ctrl+Alt+I"))
        m.addAction("&Explain This File", lambda: self.ai_chat.ask("Explain the current file: what it does and how."))
        m.addAction("Explain &Selection", lambda: self.ai_chat.ask("Explain the selected code."))
        m.addAction("&Fix Problems in This File", self._ai_fix_problems)
        self.act_ai_lines = QAction("AI &Line Completion", self, checkable=True)
        self.act_ai_lines.setChecked(bool(self.settings.get("ai.line_completion")))
        self.act_ai_lines.triggered.connect(lambda on: self.settings.set("ai.line_completion", on))
        m.addAction(self.act_ai_lines)
        m.addAction("AI &Models…", lambda: self.open_preferences("AI Models"))
        m.addSeparator()
        m.addAction("&Connect AI Tools…", self.open_connect_dialog)
        self.act_mcp = QAction("&MCP Server On", self, checkable=True)
        self.act_mcp.setChecked(bool(self.settings.get("mcp.enabled")))
        self.act_mcp.triggered.connect(lambda on: self.settings.set("mcp.enabled", on))
        m.addAction(self.act_mcp)
        m.addAction("AI &Activity", lambda: self.show_panel_tab("ai"))
        m.addAction("AI Tool &Permissions…", lambda: self.open_preferences("AI & MCP"))

        # ---- Help ----
        m = mb.addMenu("&Help")
        act = m.addAction("&User Guide", lambda: self.open_help(), QKeySequence("F1"))
        act.setShortcutContext(Qt.ApplicationShortcut)
        m.addAction("&Keyboard Shortcuts", lambda: self.open_help("shortcuts"))
        m.addAction("&Welcome", self._show_welcome)
        m.addSeparator()
        m.addAction("Check for &Updates…", lambda: self.updater.check(manual=True))
        m.addAction("&Connect AI Tools…", self.open_connect_dialog)
        m.addAction("Py Design Studio &Build Guide (for developers)", self._open_build_guide)
        m.addSeparator()
        m.addAction("&About Py Design Studio", self._about)

    def _fill_theme_menu(self):
        for act in list(self.theme_actions.values()):
            self.theme_group.removeAction(act)
        self.theme_menu.clear()
        self.theme_actions = {}
        options = [("light", "&Light"), ("dark", "&Dark"), ("system", "&Follow System")]
        themes = self.manager.themes()
        for entry in options + [None] + [(f"ext:{t['id']}", t["name"]) for t in themes]:
            if entry is None:
                if themes:
                    self.theme_menu.addSeparator()
                continue
            value, text = entry
            act = QAction(text, self, checkable=True)
            act.triggered.connect(lambda _=False, v=value: self.settings.set("appearance.theme", v))
            self.theme_group.addAction(act)
            self.theme_menu.addAction(act)
            self.theme_actions[value] = act
        self.theme_menu.addSeparator()
        self.theme_menu.addAction("Get More Themes…", lambda: self.show_extensions("Themes"))
        current = self.settings.get("appearance.theme")
        if current in self.theme_actions:
            self.theme_actions[current].setChecked(True)

    def _build_status_bar(self):
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        self.lbl_cursor = QLabel("")
        self.lbl_encoding = QLabel("UTF-8")
        self.btn_language = QToolButton()
        self.btn_language.setPopupMode(QToolButton.InstantPopup)
        self.btn_language.setToolTip("Select language mode")
        lang_menu = QMenu(self.btn_language)
        for mid, name in languages.all_modes():
            lang_menu.addAction(name, lambda _=False, m=mid: self.editor.set_current_language(m))
        self.btn_language.setMenu(lang_menu)
        self.lbl_phase = QLabel(f"v{__version__}")
        self.btn_branch = QToolButton()
        self.btn_branch.setToolTip("Current branch: click to switch or create one")
        self.btn_branch.setPopupMode(QToolButton.InstantPopup)
        self.branch_menu = QMenu(self.btn_branch)
        self.branch_menu.aboutToShow.connect(self._fill_branch_menu)
        self.btn_branch.setMenu(self.branch_menu)
        self.btn_branch.hide()
        self.statusBar().insertPermanentWidget(0, self.btn_branch)
        self.btn_cloud = QToolButton()
        self.btn_cloud.setToolTip("Cloud Build in progress: click to see it")
        self.btn_cloud.clicked.connect(lambda: self.show_panel_tab("cloud"))
        self.btn_cloud.hide()
        self.statusBar().insertPermanentWidget(1, self.btn_cloud)
        self.btn_mcp = QToolButton()
        self.btn_mcp.setToolTip("Py Design Studio's MCP server is on: click to connect AI tools")
        self.btn_mcp.clicked.connect(self.open_connect_dialog)
        self.btn_mcp.hide()
        self.statusBar().insertPermanentWidget(2, self.btn_mcp)
        self.lbl_ai = QLabel("✨ AI…")
        self.lbl_ai.setToolTip("Asking the AI for a suggestion")
        self.lbl_ai.hide()
        self.statusBar().insertPermanentWidget(3, self.lbl_ai)
        self.busy_label = QLabel()
        self.busy_bar = QProgressBar()
        self.busy_bar.setRange(0, 0)
        self.busy_bar.setFixedWidth(90)
        self.busy_bar.setMaximumHeight(12)
        self.busy_bar.setTextVisible(False)
        # Install progress sits in the middle of the status bar, on top of it (not in its left-to-right layout),
        # so it stays centred whatever else the status bar shows.
        self.busy_box = QWidget(sb)
        self.busy_box.setObjectName("BusyBox")
        bl = QHBoxLayout(self.busy_box)
        bl.setContentsMargins(10, 0, 10, 0)
        bl.setSpacing(8)
        bl.addWidget(self.busy_label)
        bl.addWidget(self.busy_bar)
        self.busy_box.setAttribute(Qt.WA_StyledBackground, True)   # painted in the status bar's colour (theme)
        self.busy_box.hide()
        sb.installEventFilter(self)
        for w in (self.lbl_cursor, self.lbl_encoding, self.btn_language, self.lbl_phase):
            sb.addPermanentWidget(w)
        self._update_status(None)

    def _connect(self):
        self.settings.changed.connect(self._on_setting_changed)
        self.mcp.activity.connect(self.ai_activity.add)
        self.completer.busy_changed.connect(self.lbl_ai.setVisible)
        self.completer.error.connect(lambda msg: self.statusBar().showMessage(f"AI completion: {msg}", 8000))
        app_icon.apply(QApplication.instance(), self, self.settings, os.path.dirname(self.settings.path))
        self.updater.update_found.connect(self._update_available)
        self.updater.check_on_startup()
        QTimer.singleShot(3000, self._offer_appimage_launcher)
        self.mcp.state_changed.connect(self._update_mcp_status)
        self.mcp.clients_changed.connect(self._update_mcp_status)
        if self.settings.get("mcp.enabled"):
            QTimer.singleShot(0, self.mcp.start)
        hints = QApplication.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(lambda *_: self.settings.get("appearance.theme") == "system"
                                             and self.apply_theme())

        self.editor.current_changed.connect(self._update_status)
        self.editor.cursor_changed.connect(lambda l, c: self.lbl_cursor.setText(f"Ln {l}, Col {c}"))
        self.editor.message.connect(lambda t: self.statusBar().showMessage(t, 4000))
        self.editor.message.connect(self.output.log)
        self.editor.file_saved.connect(lambda p: self.settings.add_recent("session.recent_files", p))
        self.editor.engine.ready.connect(lambda: self.output.log("Editor ready"))

        self.manager.log.connect(self.output.log)
        self.output.location_clicked.connect(self.editor.goto)
        self.problems.location_clicked.connect(self.editor.goto)
        self.problems.count_changed.connect(self._on_problem_count)
        self.editor.run_clicked.connect(self.start_or_continue)
        self.editor.document_opened.connect(self._markers_for_doc)
        self.builder.state_changed.connect(self._on_busy)
        self.scm.busy_changed.connect(self._on_busy)
        self.packager.state_changed.connect(self._on_busy)
        self.cloud.active_changed.connect(lambda active, text: (self.btn_cloud.setText(text), self.btn_cloud.setVisible(active)))
        self.panel.currentChanged.connect(lambda i: self.panel.widget(i) is self.cloud_panel and not self.cloud._mode
                                          and self.cloud.refresh())
        self.scm.status_changed.connect(self._on_scm_status)
        self.scm.files_changed_on_disk.connect(self._reload_changed_files)
        self.scm.git_missing.connect(self._offer_git)
        self.account.changed.connect(self._on_account_changed)
        self.editor.file_saved.connect(lambda *_: self.scm.refresh_soon())
        self.scm_panel.open_diff.connect(self.show_diff)
        if hasattr(self.editor.engine, "breakpoints_changed"):
            self.editor.engine.breakpoints_changed.connect(self._on_breakpoints)
        self.editor.document_opened.connect(self._restore_breakpoints)
        self.editor.document_closed.connect(self.lsp.detach)
        self.debug.state_changed.connect(lambda st: self._on_busy(st != "idle", {"starting": "🐞 Starting debugger…",
                                         "running": "🐞 Debugging (running)", "stopped": "🐞 Paused"}.get(st, "")))
        self.scm_panel.open_file.connect(self.open_path)
        self.scm_panel.clone_requested.connect(self.clone_repo)
        self.scm_panel.publish_requested.connect(self.publish_to_github)
        self.scm_panel.sign_in_requested.connect(self.sign_in)
        self._on_account_changed()
        self.manager.busy_changed.connect(self._on_busy)
        self.manager.queue_finished.connect(self._on_queue_finished)
        self.manager.changed.connect(self._on_extensions_changed)
        self.manager.registry.loaded.connect(self._registry_reported)
        self.manager.registry.failed.connect(lambda e: self._registry_reported(e, failed=True))
        self.ext_panel.create_requested.connect(self.open_extension_creator)
        self.ext_panel.setup_requested.connect(self.run_setup)
        self.ext_panel.history_requested.connect(lambda: self.open_install_history())
        self.manager.attention_needed.connect(self.open_install_history)

        self.file_tree.file_activated.connect(self.activate_file)
        self.file_tree.form_action.connect(self.form_action)
        self.editor.designer_created.connect(self._wire_designer)
        self.file_tree.open_folder_requested.connect(self.open_folder_dialog)

        self.welcome.new_project.connect(self.new_project)
        self.welcome.new_file.connect(lambda: self.editor.new_document("plaintext"))
        self.welcome.open_file.connect(self.open_file_dialog)
        self.welcome.open_folder.connect(self.open_folder_dialog)
        self.welcome.open_recent.connect(self.open_folder)

    # ======================================================================
    # Settings → UI
    # ======================================================================
    def _on_setting_changed(self, key: str):
        if key == "appearance.app_icon":
            app_icon.apply(QApplication.instance(), self, self.settings, os.path.dirname(self.settings.path))
        elif key == "ai.line_completion":
            self.act_ai_lines.setChecked(bool(self.settings.get("ai.line_completion")))
        elif key == "mcp.enabled":
            on = bool(self.settings.get("mcp.enabled"))
            self.act_mcp.setChecked(on)
            self.mcp.start() if on else self.mcp.stop()
        elif key == "mcp.port" and self.mcp.running:
            self.mcp.stop()
            self.mcp.start()
        elif key == "appearance.theme":
            self.apply_theme()
        elif key.startswith("editor."):
            self.apply_editor_options()

    def apply_theme(self):
        mode = self.settings.get("appearance.theme")
        custom = None
        if mode.startswith("ext:"):
            custom = next((t for t in self.manager.themes() if f"ext:{t['id']}" == mode), None)
            if custom is None:          # theme extension was removed or disabled
                mode = "dark"
        self.resolved_theme = themes.apply(QApplication.instance(), mode, custom["theme"] if custom else None)
        if custom:
            self.editor.engine.set_theme(self.resolved_theme, "pycode-" + custom["id"],
                                         custom["theme"].get("monaco"))
        else:
            self.editor.engine.set_theme(self.resolved_theme)
        c = themes.CURRENT
        self.terminal.set_theme(c["base"], c["text"], c["text"], c["highlight"])
        if mode in self.theme_actions:
            self.theme_actions[mode].setChecked(True)

    def apply_editor_options(self):
        s = self.settings
        auto = bool(s.get("editor.auto_completion"))
        self.act_completion.setChecked(auto)
        self.act_wrap.setChecked(bool(s.get("editor.word_wrap")))
        self.act_minimap.setChecked(bool(s.get("editor.minimap")))
        options = {
            "fontSize": int(s.get("editor.font_size")),
            "tabSize": int(s.get("editor.tab_size")),
            "wordWrap": "on" if s.get("editor.word_wrap") else "off",
            "minimap": {"enabled": bool(s.get("editor.minimap"))},
            # Auto Code Completion ON/OFF
            "quickSuggestions": {"other": True, "comments": False, "strings": False} if auto else False,
            "suggestOnTriggerCharacters": auto,
            "wordBasedSuggestions": "currentDocument" if auto else "off",
            "parameterHints": {"enabled": auto},
        }
        self.editor.engine.set_options(options)

    # ======================================================================
    # Files and folders
    # ======================================================================
    def _start_dir(self) -> str:
        return self.folder or os.path.expanduser("~")

    def open_file_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Open File", self._start_dir())
        for path in paths:
            self.open_path(path)

    def open_folder_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, "Open Folder", self._start_dir())
        if folder:
            self.open_folder(folder)

    def open_path(self, path: str, as_text: bool = False):
        if os.path.isdir(path):
            self.open_folder(path)
        elif os.path.isfile(path):
            if self.editor.open_file(path):
                self.settings.add_recent("session.recent_files", os.path.abspath(path))
                ext_id = detect.for_file(path, self.manager.available())
                if ext_id:
                    self.offer_extensions([ext_id], f"{os.path.basename(path)} is a")
        else:
            QMessageBox.warning(self, "Not found", f"{path} no longer exists.")

    def open_folder(self, folder: str):
        if not os.path.isdir(folder):
            QMessageBox.warning(self, "Folder not found", f"{folder} no longer exists.")
            return
        self.folder = os.path.abspath(folder)
        self.file_tree.set_root(self.folder)
        self.terminal.set_cwd(self.folder)
        self.scm.set_folder(self.folder)
        self.settings.set("session.last_folder", self.folder)
        self.settings.add_recent("session.recent_folders", self.folder)
        self.welcome.set_recent(self.settings.get("session.recent_folders"))
        self.output.log(f"Opened folder {self.folder}")
        self._update_title()
        self.detect_project()

    def close_folder(self):
        self.folder = ""
        self.scm.set_folder("")
        self.file_tree.set_root("")
        self.settings.set("session.last_folder", "")
        self._update_title()

    def _fill_recent_menu(self):
        self.recent_menu.clear()
        folders = [f for f in self.settings.get("session.recent_folders", []) if os.path.isdir(f)]
        files = [f for f in self.settings.get("session.recent_files", []) if os.path.isfile(f)]
        for f in folders:
            self.recent_menu.addAction(f, lambda _=False, p=f: self.open_folder(p))
        if folders and files:
            self.recent_menu.addSeparator()
        for f in files:
            self.recent_menu.addAction(f, lambda _=False, p=f: self.open_path(p))
        if not folders and not files:
            self.recent_menu.addAction("(empty)").setEnabled(False)
        else:
            self.recent_menu.addSeparator()
            self.recent_menu.addAction("Clear Recent", self._clear_recent)

    def _clear_recent(self):
        self.settings.set("session.recent_folders", [])
        self.settings.set("session.recent_files", [])
        self.welcome.set_recent([])

    def new_project(self, preselect: str | None = None):
        location = os.path.dirname(self.folder) if self.folder else os.path.expanduser("~")
        dlg = NewProjectDialog(location, preselect if isinstance(preselect, str) else None, self.manager, self)
        if dlg.exec() != NewProjectDialog.Accepted:
            return
        lang, name, where, template = dlg.values()
        try:
            folder, main_file = languages.create_project(lang, name, where, template)
        except OSError as exc:
            QMessageBox.critical(self, "New Project", str(exc))
            return
        self.open_folder(folder)
        if main_file:
            self.open_path(main_file)
        self.output.log(f"Created {lang.name} project '{name}' in {folder}")

    # ======================================================================
    # Misc actions
    # ======================================================================
    def _editor_action(self, name: str):
        if self.editor.current_doc() is None:
            return
        self.editor.engine.run_action(name)

    def _show_panel(self, widget):
        self.act_panel.setChecked(True)
        self.panel.setCurrentWidget(widget)
        if widget is self.terminal:
            self.terminal.focus_terminal()

    def _zoom(self, step: int):
        size = max(8, min(40, int(self.settings.get("editor.font_size")) + step))
        self.settings.set("editor.font_size", size)

    def open_preferences(self, page: str = ""):
        if self._prefs_dialog is None:
            self._prefs_dialog = PreferencesDialog(self.settings, self.manager, self)
            self._prefs_dialog.setup_requested.connect(self.run_setup)
            self._prefs_dialog.connect_requested.connect(self.open_connect_dialog)
            self._prefs_dialog.check_updates_requested.connect(lambda: self.updater.check(manual=True))
            self._prefs_dialog.help_requested.connect(lambda page: self.open_help({
                "Appearance": "12-preferences.md", "Code Completion": "10-ai-chat-and-completion.md",
                "Editor": "02-editor.md", "Extensions": "03-extensions.md", "AI Models": "10-ai-chat-and-completion.md",
                "AI & MCP": "11-ai-tools-and-permissions.md"}.get(page, "12-preferences.md")))
            self._prefs_dialog.finished.connect(lambda *_: setattr(self, "_prefs_dialog", None))
        if page:
            self._prefs_dialog.show_page(page)
        self._prefs_dialog.show()
        self._prefs_dialog.raise_()

    def _show_welcome(self):
        self.welcome.set_recent(self.settings.get("session.recent_folders"))
        if self.editor.docs:
            QMessageBox.information(self, "Welcome", "Close all editor tabs to see the Welcome page, "
                                    "or use File → New Project / Open Folder.")

    def _open_build_guide(self):
        guide = os.path.join(PROJECT_ROOT, "Py Design Studio build guide.md")
        if os.path.isfile(guide):
            self.open_path(guide)
        else:
            QMessageBox.information(self, "Build Guide", "Py Design Studio build guide.md was not found next to run.py.")

    def _about(self):
        QMessageBox.about(self, "About Py Design Studio",
                          f"<h3>Py Design Studio {__version__}</h3>"
                          f"<p>An open-source, multi-language IDE built with Python and PySide6.</p>"
                          f"<p>Editor: {self.editor.engine.engine_name}</p>"
                          f"<p>Released under the MIT License.<br>Editor component: Monaco (MIT).</p>")

    # ======================================================================
    # Extensions
    # ======================================================================
    def _activity_clicked(self, index: int, checked: bool):
        acts = self._activity_acts
        if not checked:                      # clicking the active icon hides the sidebar (like VS Code)
            self.act_sidebar.setChecked(False)
            return
        if index == 2:
            self.scm.refresh()
        for i, act in enumerate(acts):
            act.setChecked(i == index)
        self.sidebar.setCurrentIndex(index)
        self.act_sidebar.setChecked(True)

    def show_sidebar(self, index: int):
        if index == 2:
            self.scm.refresh()
        for i, act in enumerate(self._activity_acts):
            act.setChecked(i == index)
        self.sidebar.setCurrentIndex(index)
        self.act_sidebar.setChecked(True)

    def show_extensions(self, flt: str = "All"):
        self.show_sidebar(1)
        self.ext_panel.show_filter(flt)
        self.ext_panel.search.setFocus()

    def run_setup(self, first_launch: bool = False):
        dlg = SetupWizard(self.manager, self)
        accepted = dlg.exec() == SetupWizard.Accepted
        self.settings.set("extensions.setup_completed", True)
        if accepted and dlg.selected():
            queued = self.manager.install(dlg.selected())
            if queued:
                self._show_panel(self.output)
                self.statusBar().showMessage(f"Installing {len(queued)} extensions in the background…", 6000)

    def detect_project(self, force: bool = False):
        if not self.folder:
            if force:
                QMessageBox.information(self, "Detect Extensions", "Open a project folder first.")
            return
        needed = detect.detect_needed(self.folder, self.manager.available())
        missing = [i for i in needed if not self.manager.is_installed(i)]
        if force and not missing:
            QMessageBox.information(self, "Detect Extensions",
                                    "This project's extensions are all installed." if needed else
                                    "No extensions were detected for this project.")
            return
        if missing:
            ignored = self.settings.get("extensions.ignored_folders", []) or []
            if self.folder in ignored and not force:
                return
            self.offer_extensions(missing, "This project uses", folder_level=True, force=force)

    def offer_extensions(self, ids: list[str], lead: str, folder_level: bool = False, force: bool = False):
        missing = [i for i in ids if not self.manager.is_installed(i)]
        if not force:
            missing = [i for i in missing if i not in self._asked_this_session]
        if not missing:
            return
        mode = self.settings.get("extensions.install_mode")
        if mode == "never" and not force:
            return
        names = self.manager.names(missing)
        if mode == "auto" and not force:
            queued = self.manager.install(missing)
            if queued:
                self.output.log(f"Auto-installing extensions: {self.manager.names(queued)}")
                self.statusBar().showMessage(f"Installing {self.manager.names(queued)}…", 6000)
            return
        self._asked_this_session.update(missing)
        if lead.endswith(" a"):
            text = f"🧩  {lead} {names} file. Install the {names} extension?"
        else:
            text = f"🧩  {lead} {names}. Install the {'extension' if len(missing) == 1 else 'extensions'}?"
        actions = [("Install" if len(missing) == 1 else "Install all", lambda: self.manager.install(missing)),
                   ("Not now", lambda: None)]
        if folder_level:
            actions.append(("Don't ask for this folder", self._ignore_folder))
        self.banner.show_message(text, actions)

    def _ignore_folder(self):
        ignored = list(self.settings.get("extensions.ignored_folders", []) or [])
        if self.folder and self.folder not in ignored:
            ignored.append(self.folder)
            self.settings.set("extensions.ignored_folders", ignored)

    def save_recommendations(self):
        if not self.folder:
            QMessageBox.information(self, "Project Recommendations", "Open a project folder first.")
            return
        needed = detect.detect_needed(self.folder, self.manager.available())
        if not needed:
            QMessageBox.information(self, "Project Recommendations", "No extensions were detected for this project.")
            return
        path = detect.write_recommendations(self.folder, needed)
        QMessageBox.information(self, "Project Recommendations",
                                f"Saved {self.manager.names(needed)} to\n{path}\n\n"
                                "Commit this file so anyone who opens the project is offered the same extensions.")

    def check_updates(self):
        self._update_check_pending = True
        self.statusBar().showMessage("Checking for extension updates…", 4000)
        self.manager.registry.refresh()

    def _registry_reported(self, source_or_error: str, failed: bool = False):
        if not getattr(self, "_update_check_pending", False):
            return
        self._update_check_pending = False
        if failed:
            QMessageBox.information(self, "Check for Updates",
                                    f"Couldn't reach the online registry: {source_or_error}")
            return
        pending = self.manager.updates()
        if pending:
            self.show_extensions("Updates")
            self.statusBar().showMessage(f"Updates available: {self.manager.names(pending)}", 8000)
        else:
            self.statusBar().showMessage("All extensions are up to date.", 5000)

    # ---- forms and designers (Phase 12) -----------------------------------------------------
    def activate_file(self, path: str):
        """Explorer double-click: forms open in their designer (Preferences → Editor), everything else as text."""
        from pycode.designer import forms
        mode = self.settings.get("designer.open_forms_with", "builtin")
        if forms.is_form(path) and mode == "builtin":
            self.editor.open_design(path)
        elif forms.is_form(path) and mode == "designer":
            self.designer.open_form(path)
        else:
            self.open_path(path)

    def _wire_designer(self, doc, view):
        view.handler_requested.connect(lambda name, d=doc: self._designer_handler(d, name))
        view.external_requested.connect(lambda d=doc: self.form_action("designer", d.path))

    def _designer_handler(self, doc, widget: str):
        """Double-click in the designer: open the widget's event handler, adding it first if needed."""
        from pycode.designer import forms

        def saved(ok):
            if not ok:
                return
            try:
                binding = forms.find_binding(doc.path, self.folder or "")
                wdg = next((x for x in forms.widgets(doc.path) if x.name == widget), None)
                if wdg is None or not wdg.events:
                    self.statusBar().showMessage(f"{widget} has no events Py Design Studio can connect.", 6000)
                    return
                event = wdg.events[0][0]
                name = forms.handler_name(binding, widget, event)
                if not forms.is_connected(binding, widget, event):
                    for path, text in forms.connect(binding, [(widget, wdg.cls, event)]).items():
                        with open(path, "w", encoding="utf-8", newline="") as fh:
                            fh.write(text)
                    self.editor.reload_from_disk()
                    self.statusBar().showMessage(f"Added {name} to {os.path.basename(binding.code)}.", 6000)
            except forms.FormError as exc:
                QMessageBox.warning(self, "Event Handler", str(exc))
                return
            self.open_path(binding.code)
            for n, line in enumerate(open(binding.code, encoding="utf-8"), 1):
                if f"{name}(" in line and ("def " in line or "void " in line):
                    self.editor.goto(binding.code, n)
                    break
        self.editor.save(doc, saved)

    def form_action(self, action: str, path: str = ""):
        from pycode.designer import forms
        if not path:
            doc = self.editor.current_doc()
            path = doc.path if doc and doc.path and forms.is_form(doc.path) else ""
        if not path:
            QMessageBox.information(self, "Forms", "Open a form file (.ui, .fxml or .axaml) first, or right-click "
                                    "one in the Explorer.")
            return
        if action == "builtin":
            self.editor.open_design(path)
        elif action == "designer":
            doc = self.editor.find_by_path(path)
            if doc is not None and doc.dirty:
                self.editor.save(doc, lambda ok: ok and self.designer.open_form(path))
            else:
                self.designer.open_form(path)
        elif action == "text":
            self.open_path(path)
        elif action == "connect":
            from pycode.designer.connect_dialog import ConnectDialog
            try:
                dlg = ConnectDialog(self, path)
            except forms.FormError as exc:
                QMessageBox.warning(self, "Connect Widgets to Code", str(exc))
                return
            dlg.exec()

    # ---- Help & updates (Phase 11) -----------------------------------------------------------
    def open_help(self, page: str = "", anchor: str = ""):
        from pycode.help.viewer import HelpWindow
        if self._help_window is None:
            self._help_window = HelpWindow(self)
        self._help_window.show_page(page or self._help_window.current or "01-getting-started.md", anchor)
        self._help_window.show()
        self._help_window.raise_()
        self._help_window.activateWindow()

    def _update_available(self, release: dict):
        version = release.get("tag_name", "").lstrip("v")
        self.banner.show_message(f"⬆  Py Design Studio {version} is available (you have {__version__}).",
                                 [("What's New", lambda: self.updater.show_dialog(release)), ("Later", lambda: None)])

    def _offer_appimage_launcher(self):
        appimage = os.environ.get("APPIMAGE")
        if not appimage or self.settings.get("updates.appimage_menu_asked"):
            return
        if os.path.isfile(os.path.join(app_icon._user_apps(), "pycode.desktop")):
            return

        def add():
            app_icon.add_appimage_launcher(appimage, app_icon.current_png(self.settings,
                                                                         os.path.dirname(self.settings.path)))
            self.statusBar().showMessage("Py Design Studio was added to your app menu.", 5000)
        self.settings.set("updates.appimage_menu_asked", True)
        self.banner.show_message("Add Py Design Studio to your app menu?", [("Add", add), ("No Thanks", lambda: None)])

    # ---- AI (Phase 10) -------------------------------------------------------------------
    def open_ai_chat(self):
        self.show_sidebar(4)
        self.ai_chat.input.setFocus()

    def _ai_fix_problems(self):
        doc = self.editor.current_doc()
        if not doc or not doc.path:
            self.ai_chat.ask("Look for problems in the current file and fix them.")
            return
        listed = [f"line {p.line}: {p.severity}: {p.message}" for p in self.problems.for_file(doc.path)]
        listed += [f"line {d.get('range', {}).get('start', {}).get('line', 0) + 1}: {d.get('message', '')}"
                   for d in getattr(self.lsp, "diag", {}).get(doc.path, [])]
        prompt = "Fix the problems in the current file." + ("\nReported problems:\n" + "\n".join(listed[:40])
                                                             if listed else " (No problems are reported; check it.)")
        self.ai_chat.ask(prompt)

    # ---- AI tools (MCP) -------------------------------------------------------------------
    def open_connect_dialog(self):
        from pycode.mcp.connect import ConnectDialog
        ConnectDialog(self).exec()

    def _update_mcp_status(self, *_):
        if not self.mcp.running:
            self.btn_mcp.hide()
        else:
            names = sorted({c["client"] for c in self.mcp.connected_clients()})
            self.btn_mcp.setText("🤖 MCP" + (f" · {', '.join(names)}" if names else ""))
            self.btn_mcp.show()
        self.ai_activity.update_summary()

    # ---- debugging ---------------------------------------------------------------------
    def _project_breakpoints(self) -> bool:
        doc = self.editor.current_doc()
        roots = [p for p in (self.folder, os.path.dirname(doc.path) if doc and doc.path else "") if p]
        return any(lines and any(path.startswith(r + os.sep) for r in roots) for path, lines in self.breakpoints.items())

    def start_or_continue(self):
        """F5: continue when paused; debug when breakpoints are set; otherwise just run."""
        if self.debug.active:
            self.debug.cont()
        elif self._project_breakpoints():
            self.debug.start()
        else:
            self.builder.run()

    def stop_any(self):
        if self.debug.active:
            self.debug.stop()
        else:
            self.builder.stop()

    def save_all_then(self, callback):
        docs = [d for d in self.editor.dirty_docs() if d.path]

        def step(ok=True):
            if ok and docs:
                self.editor.save(docs.pop(0), step)
            elif ok:
                callback()
        step()

    def _on_breakpoints(self, doc_id: str, lines: list):
        doc = self.editor.docs.get(doc_id)
        if not doc or not doc.path:
            return
        if lines:
            self.breakpoints[doc.path] = lines
        else:
            self.breakpoints.pop(doc.path, None)
        self.debug_panel.refresh_breakpoints(self.breakpoints)
        if self.debug.active:
            self.debug.send_breakpoints(doc.path, lines)

    def _restore_breakpoints(self, doc):
        if doc.path in self.breakpoints:
            self.editor.engine.set_breakpoints(doc.id, self.breakpoints[doc.path])

    def clear_breakpoints(self):
        for path in list(self.breakpoints):
            if self.debug.active:
                self.debug.send_breakpoints(path, [])
        self.breakpoints.clear()
        for doc in self.editor.docs.values():
            self.editor.engine.set_breakpoints(doc.id, [])
        self.debug_panel.refresh_breakpoints(self.breakpoints)

    def open_run_config(self):
        folder = self.folder or (os.path.dirname(self.editor.current_doc().path)
                                 if self.editor.current_doc() and self.editor.current_doc().path else "")
        if not folder:
            QMessageBox.information(self, "Run Configuration", "Open a project folder first.")
            return
        RunConfigDialog(folder, self).exec()

    def open_package_dialog(self):
        if not self.folder:
            QMessageBox.information(self, "Package", "Open the project folder you want to package first.")
            return
        if self.packager.busy:
            QMessageBox.information(self, "Package", "Packaging is already running. See the Output panel.")
            return
        dlg = PackageDialog(self, self.folder)
        if dlg.exec():
            self._save_then_package(dlg.spec)

    def _save_then_package(self, spec):
        docs = [d for d in self.editor.dirty_docs() if d.path]

        def step(ok=True):
            if not ok:
                return
            if docs:
                self.editor.save(docs.pop(0), step)
            else:
                self.packager.package(self.folder, spec, spec["targets"])
        step()

    def open_extension_creator(self):
        ExtensionCreator(self.manager, account=self.account, parent=self).exec()

    # ---- Git / GitHub ------------------------------------------------------------
    def sign_in(self):
        if SignInDialog(self.account, self).exec():
            self.output.log(f"Signed in to GitHub as {self.account.username}")

    def sign_out(self):
        if QMessageBox.question(self, "Sign out", f"Sign out of GitHub ({self.account.username})?\n\n"
                                "Py Design Studio forgets its token. Your repositories are not affected.") == QMessageBox.Yes:
            self.account.sign_out()
            self.output.log("Signed out of GitHub")

    def _on_account_changed(self):
        signed = self.account.signed_in
        self.act_sign_in.setVisible(not signed)
        self.act_sign_out.setVisible(signed)
        self.act_sign_out.setText(f"Sign Out ({self.account.username})" if signed else "Sign Out")

    def _offer_git(self):
        self.banner.show_message("🧩  Git isn't installed. Source Control and GitHub need it. Install Git?",
                                 [("Install Git", self._install_git), ("Not now", lambda: None)])

    def _install_git(self):
        self.manager.install(["git"])

        def recheck(*_):
            self.scm.git.run(["--version"], os.path.expanduser("~"),
                             lambda code, *_: (setattr(self.scm, "available", code == 0), self.scm.refresh()))
        self.manager.queue_finished.connect(recheck)

    def clone_repo(self):
        default = self.settings.get("github.default_clone_folder") or os.path.expanduser("~")
        dlg = CloneDialog(self.account, default, self)
        if not dlg.exec():
            return
        url, parent_dir = dlg.values()
        self.settings.set("github.default_clone_folder", parent_dir)
        self.scm.clone(url, parent_dir, lambda path: path and self.open_folder(path))

    def publish_to_github(self):
        if not self.folder:
            QMessageBox.information(self, "Publish to GitHub", "Open the folder you want to publish first.")
            return
        if not self.account.signed_in:
            if QMessageBox.question(self, "Publish to GitHub", "Sign in to GitHub first?") != QMessageBox.Yes:
                return
            self.sign_in()
            if not self.account.signed_in:
                return
        if self.scm.status.remote_url:
            QMessageBox.information(self, "Publish to GitHub",
                                    f"This folder is already connected to {self.scm.status.remote_url}.\nUse Push or Sync.")
            return
        dlg = PublishDialog(self.folder, self.account.username, self)
        if not dlg.exec():
            return
        name, description, private = dlg.values()
        self.statusBar().showMessage("Creating the GitHub repository…")

        def created(repo, error):
            if not repo:
                QMessageBox.warning(self, "Publish to GitHub", f"GitHub couldn't create the repository:\n{error}")
                return
            self.output.log(f"Created {repo.get('html_url')}")
            self.scm.publish(repo, then=lambda: self.statusBar().showMessage(f"Published to {repo.get('html_url')}", 8000))

        self.account.api.create_repo(name, description, private, created)

    def open_on_github(self):
        url = self.scm.status.remote_url
        if not url:
            QMessageBox.information(self, "Open on GitHub", "This folder isn't connected to a GitHub repository.")
            return
        QDesktopServices.openUrl(QUrl(web_url(url)))

    def show_diff(self, change, staged: bool):
        root = self.scm.root
        path = os.path.join(root, change.path)
        dark = self.resolved_theme == "dark"

        def show(original: str, modified: str, left: str, right: str):
            dlg = DiffDialog(f"{change.path} — changes", original, modified, path, dark, self.open_path, self)
            dlg.set_legend(left, right)
            dlg.show()

        def working_copy() -> str:
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    return fh.read()
            except OSError:
                return ""

        if staged:          # HEAD → staged
            self.scm.git.show_file(root, f"HEAD:{change.orig_path or change.path}", lambda head: self.scm.git.show_file(
                root, f":{change.path}", lambda idx: show(head, idx, "last commit", "staged")))
        elif change.work == "?":
            show("", working_copy(), "(new file)", "your version")
        else:               # staged/index → working folder
            self.scm.git.show_file(root, f":{change.path}", lambda idx: show(
                idx, "" if change.work == "D" else working_copy(), "last commit / staged", "your version"))

    def _on_scm_status(self, st):
        if st.is_repo:
            arrows = ""
            if st.ahead or st.behind:
                arrows = f"  ↑{st.ahead} ↓{st.behind}"
            elif st.upstream:
                arrows = "  ✓"
            self.btn_branch.setText(f"⎇ {st.branch or 'detached'}{arrows}")
            self.btn_branch.show()
            count = len(st.changes)
            self.act_scm.setText(f"Source Control — {count} change{'s' if count != 1 else ''} (Ctrl+Shift+G)"
                                 if count else "Source Control (Ctrl+Shift+G)")
        else:
            self.btn_branch.hide()
            self.act_scm.setText("Source Control (Ctrl+Shift+G)")

    def _fill_branch_menu(self):
        menu = self.branch_menu
        menu.clear()
        current = self.scm.status.branch
        for name in self.scm.local_branches:
            act = menu.addAction(("✓ " if name == current else "    ") + name,
                                 lambda _=False, n=name: n != current and self.scm.switch_branch(n))
            act.setEnabled(name != current)
        remote_only = [r for r in self.scm.remote_branches
                       if r.split("/", 1)[-1] not in self.scm.local_branches]
        if remote_only:
            menu.addSeparator()
            for name in remote_only:
                menu.addAction(f"    {name}  (remote)", lambda _=False, n=name: self.scm.switch_branch(n.split("/", 1)[-1]))
        menu.addSeparator()
        menu.addAction("Create New Branch…", lambda: self.scm.create_branch())
        menu.addAction("Sync (Pull, then Push)", self.scm.sync)

    def _show_branch_menu(self):
        if not self.scm.status.is_repo:
            QMessageBox.information(self, "Branches", "This folder isn't a Git repository.")
            return
        self._fill_branch_menu()
        self.branch_menu.exec(self.btn_branch.mapToGlobal(self.btn_branch.rect().topLeft()))

    def _reload_changed_files(self):
        skipped = self.editor.reload_from_disk()
        if skipped:
            QMessageBox.information(self, "Files changed on disk",
                                    "Git changed these files, but they have unsaved edits so Py Design Studio left them as they are:\n\n"
                                    + "\n".join(skipped))

    def changeEvent(self, event):
        if event.type() == event.Type.ActivationChange and self.isActiveWindow():
            self.scm.refresh_soon(200)     # pick up changes made outside Py Design Studio
        super().changeEvent(event)

    def _on_busy(self, busy: bool, text: str):
        self._busy_text = text
        self.busy_box.setVisible(busy)
        if busy:
            self._place_busy_box()

    def _place_busy_box(self):
        """Centre the install progress in the status bar (and keep it on top)."""
        sb = self.statusBar()
        box = self.busy_box
        text = getattr(self, "_busy_text", "")
        max_label = max(120, int(sb.width() * 0.45) - self.busy_bar.width() - 28)
        self.busy_label.setText(self.busy_label.fontMetrics().elidedText(text, Qt.ElideRight, max_label))
        self.busy_label.setToolTip(text)
        box.adjustSize()
        box.move(max(0, (sb.width() - box.width()) // 2), max(0, (sb.height() - box.height()) // 2))
        box.raise_()

    def eventFilter(self, obj, event):
        if obj is self.statusBar() and event.type() in (event.Type.Resize, event.Type.LayoutRequest) \
                and self.busy_box.isVisible():
            self._place_busy_box()
        return super().eventFilter(obj, event)

    def _on_queue_finished(self, ok: list, failed: list):
        if ok:
            self.statusBar().showMessage(f"Installed: {self.manager.names(ok)}", 8000)
        if failed:
            QMessageBox.warning(self, "Extensions",
                                f"These extensions could not be installed: {self.manager.names(failed)}\n\n"
                                "See the Output panel for details. You can try again from the Extensions panel.")
        setup = [i for i in ok if self.manager.status(i) == "needs_setup"]
        if setup:
            self.banner.show_message(f"{self.manager.names(setup)} need a manual step. See the Extensions panel.",
                                     [("Show", lambda: self.show_extensions("Installed"))])

    # ---- build helpers --------------------------------------------------------
    def show_panel_tab(self, name: str):
        widget = {"terminal": self.terminal, "output": self.output, "problems": self.problems,
                  "cloud": self.cloud_panel, "debug": self.debug_console, "ai": self.ai_activity}[name]
        self.act_panel.setChecked(True)
        self.panel.setCurrentWidget(widget)

    def _on_problem_count(self, errors: int, warnings: int):
        total = errors + warnings
        self.panel.setTabText(self.panel.indexOf(self.problems), f"PROBLEMS ({total})" if total else "PROBLEMS")

    def apply_problem_markers(self):
        for doc in self.editor.docs.values():
            if doc.path:
                self.editor.set_markers(doc, self.problems.for_file(doc.path))

    def _markers_for_doc(self, doc):
        if doc.path and self.problems.problems:
            self.editor.set_markers(doc, self.problems.for_file(doc.path))

    def _on_extensions_changed(self):
        self._fill_theme_menu()
        if self.settings.get("appearance.theme", "").startswith("ext:"):
            self.apply_theme()

    # ======================================================================
    # Status bar and title
    # ======================================================================
    def _update_status(self, doc):
        if doc is None:
            self.lbl_cursor.setText("")
            self.btn_language.setVisible(False)
            self.lbl_encoding.setVisible(False)
        else:
            self.btn_language.setText(languages.display_name(doc.language))
            self.btn_language.setVisible(True)
            self.lbl_encoding.setVisible(True)
        self._update_title(doc)

    def _update_title(self, doc=None):
        doc = doc if doc is not None else self.editor.current_doc()
        parts = []
        if doc:
            parts.append(("● " if doc.dirty else "") + doc.title)
        if self.folder:
            parts.append(os.path.basename(self.folder))
        parts.append(__app_name__)
        self.setWindowTitle(" — ".join(parts))

    # ======================================================================
    # Session
    # ======================================================================
    def _restore_session(self):
        s = self.settings
        geo = s.get("session.window_geometry")
        if geo:
            self.restoreGeometry(QByteArray.fromBase64(geo.encode()))
        self.act_sidebar.setChecked(bool(s.get("session.sidebar_visible", True)))
        self.act_panel.setChecked(bool(s.get("session.panel_visible", True)))
        self.welcome.set_recent(s.get("session.recent_folders", []))
        last = s.get("session.last_folder")
        if last and os.path.isdir(last):
            QTimer.singleShot(0, lambda: self.open_folder(last))

    def _save_session(self):
        s = self.settings
        s.set("session.window_geometry", bytes(self.saveGeometry().toBase64()).decode(), emit=False)
        s.set("session.sidebar_visible", self.act_sidebar.isChecked(), emit=False)
        s.set("session.panel_visible", self.act_panel.isChecked(), emit=False)

    def closeEvent(self, event):
        if not self._force_close and self.editor.dirty_docs():
            names = ", ".join(d.title for d in self.editor.dirty_docs())
            answer = QMessageBox.question(
                self, "Unsaved changes", f"Save changes before closing?\n\n{names}",
                QMessageBox.SaveAll | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.SaveAll)
            if answer == QMessageBox.Cancel:
                event.ignore()
                return
            if answer == QMessageBox.SaveAll:
                event.ignore()

                def after(ok):
                    if ok:
                        self._force_close = True
                        self.close()

                self.editor.save_all(after)
                return
        self._save_session()
        self.terminal.shutdown()
        self.lsp.shutdown()
        self.mcp.stop()
        if self.debug.active:
            self.debug.stop()
        self.manager.cancel_queue()
        if self.builder.proc:
            self.builder.proc.kill()
        event.accept()
