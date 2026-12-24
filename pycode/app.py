"""Py Design Studio entry point."""
import os
import sys

from PySide6.QtCore import QCoreApplication, Qt

# Qt WebEngine (used by the Monaco editor) must be imported before the
# QApplication is created. If it isn't installed, Py Design Studio uses its basic editor.
try:
    import PySide6.QtWebEngineWidgets  # noqa: F401
except ImportError:
    pass

from PySide6.QtWidgets import QApplication

from pycode import __app_id__, __app_name__, __version__  # noqa: E402


def main():
    # Helper modes that don't open a window (no Qt needed):
    if "--version" in sys.argv:
        print(f"{__app_name__} {__version__}")
        sys.exit(0)
    if "--mcp-bridge" in sys.argv:              # stdio bridge for AI tools (Phase 9)
        from pycode.mcp.bridge import main as bridge_main
        sys.exit(bridge_main(sys.argv[1:]))
    if "--package-cli" in sys.argv:             # command-line packager (Phase 9: used by the package tool)
        from pycode.packager.cli import main as cli_main
        args = [a for a in sys.argv[1:] if a != "--package-cli"]
        sys.exit(cli_main(args))

    # Allow the Monaco editor page (a local file) to start its worker scripts.
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if "--allow-file-access-from-files" not in flags:
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (flags + " --allow-file-access-from-files").strip()
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    QApplication.setApplicationName(__app_id__)          # settings/data folders: py-design-studio
    QApplication.setApplicationDisplayName(__app_name__)
    QApplication.setApplicationVersion(__version__)
    app = QApplication(sys.argv)
    app.setDesktopFileName(__app_id__)          # Linux: taskbars match windows to py-design-studio.desktop (and its icon)

    from pycode import migrate
    moved = migrate.from_pycode()               # first start after the rename: bring PyCode 1.0.0's settings over

    from pycode.main_window import MainWindow
    from pycode.settings import Settings

    window = MainWindow(Settings())
    window.show()
    for line in moved:
        window.output.log(f"Moved settings from PyCode (the app's earlier name): {line}")

    # Optional: pycode <folder-or-file>
    for arg in sys.argv[1:]:
        if not arg.startswith("-") and os.path.exists(arg):
            path = os.path.abspath(arg)
            window.open_folder(path) if os.path.isdir(path) else window.open_path(path)

    if "--smoke-test" in sys.argv:              # used to check an installed build: start, wait for the editor, quit
        _smoke_test(app, window)

    sys.exit(app.exec())


def _smoke_test(app, window):
    import json
    import time
    from PySide6.QtCore import QTimer
    start = time.time()

    def check():
        engine = window.editor.engine
        ready = bool(getattr(engine, "_ready", True))
        if ready or time.time() - start > 90:
            info = {"version": __version__, "frozen": bool(getattr(sys, "frozen", False)),
                    "editor": type(engine).__name__, "editor_ready": ready,
                    "extensions_known": len(window.manager.available()),
                    "user_guide_pages": len(__import__("pycode.help.guide", fromlist=["pages"]).pages()),
                    "seconds": round(time.time() - start, 1)}
            print("PYCODE-SMOKE " + json.dumps(info), flush=True)
            app.exit(0 if ready else 1)
        else:
            QTimer.singleShot(200, check)
    QTimer.singleShot(200, check)


if __name__ == "__main__":
    main()
