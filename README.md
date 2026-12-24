# Py Design Studio

An open-source, VS Code-style IDE built with Python and PySide6, for writing, building and packaging code in many languages.

> **Version 1.0.1.** Formerly called **PyCode**: updating from PyCode 1.0.0 keeps your settings, extensions and sign-ins (see *Coming from PyCode* in the User Guide). See `Py Design Studio build guide.md` for how it was built, and **Help → User Guide (F1)** inside Py Design Studio for how to use it.

![Py Design Studio](docs/screenshots/02_editor_dark.png)

## Features
- Monaco editor (the editor inside VS Code) with tabs, syntax colouring, minimap, find/replace and multi-cursor
- Syntax colouring for Python, C, C++, C#, Java, JavaScript, PHP, Assembly (NASM) and COBOL, plus JSON, HTML, CSS, Markdown, YAML, SQL and more
- Explorer sidebar with New File, New Folder, Rename, Move to Trash
- Full built-in terminal (xterm.js + real PTY), Output panel and Problems tab
- **Build & Run** (Ctrl+Shift+B / Ctrl+F5) for Python, C, C++ (gcc/g++ or CMake), C# (.NET), Java (javac/Maven/Gradle), JavaScript/TypeScript (Node.js, npm, Bun, Deno), PHP (CLI or web server), Assembly (NASM) and COBOL, with clickable errors and red squiggles
- **Smart editing** through language servers: completion as you type, live error underlines, hover docs, go to definition (F12), find references (Shift+F12), rename across files (F2), format (Shift+Alt+F)
- **Debugging**: click the margin for breakpoints, F5 to debug, F10/F11/Shift+F11 to step, with Variables, Watch, Call Stack and a Debug Console (Python, C, C++, C#, COBOL, Assembly)
- **MCP server for AI tools**: Claude Desktop, Claude Code and local AI tools can read, edit, build, run, debug, commit and package inside Py Design Studio, with approval prompts (showing diffs), access levels and an AI Activity log. AI → Connect AI Tools… sets them up
- **AI line completion** (grey ghost text, Tab to accept) and an **AI CHAT** panel that can read, edit, build and run with your approval, using Ollama (local), Anthropic (Claude) or any OpenAI-compatible service
- **Py Design Studio's own window designer**: drag and drop Qt (`.ui`), JavaFX (`.fxml`) and Avalonia (`.axaml`) forms inside Py Design Studio, with layouts, alignment guides, undo/redo, preview, and double-click a widget for its event handler. Qt Designer and Scene Builder also work

  ![Py Design Studio's designer](docs/screenshots/12_designer_qt.png)

- **Custom app icon**: use your own image for Py Design Studio's icon (Preferences → Appearance)
- **Run configurations**: program arguments, working folder and environment per project
- **Extensions**: 46 one-click languages, runtimes, frameworks, tools and themes, with a first-launch setup screen and auto-detect
- **Git & GitHub**: Source Control panel (stage, commit, push, pull, sync), diff view, branches, GitHub sign-in, clone your repos, publish a folder as a new repo
- **Packaging**: Build → Package… makes Linux .deb and AppImage packages and Windows .exe installers (NSIS), including Windows builds from Linux for C/C++, C# and JavaScript
- **Cloud Build**: GitHub Actions builds Windows .exe, macOS .dmg and Linux .deb/AppImage installers, with live progress, automatic download and GitHub Releases on version tags
- GUI templates: PySide6 (Python), Qt 6 (C++), Avalonia (C#), Swing (Java), Electron (JavaScript); PHP Web App template
- **Preferences** menu: Light / Dark / Follow System theme, Auto Code Completion ON/OFF, font size, word wrap, minimap
- File → New Project: starter projects for all nine languages
- Remembers recent folders, window size and the last opened folder

## Install

Download the installer for your system from the **Releases** page of this repository:

| System | File | Install |
|---|---|---|
| Linux Mint / Ubuntu | `py-design-studio_<version>_amd64.deb` | Double-click, or `sudo apt install ./py-design-studio_*.deb` |
| Any Linux | `Py_Design_Studio-<version>-x86_64.AppImage` | `chmod +x` it, then double-click |
| Windows 10/11 | `Py_Design_Studio-<version>-setup.exe` | Run it (installs for your user, no admin needed) |
| macOS 11+ | `Py_Design_Studio-<version>-macos.dmg` | Drag Py Design Studio to Applications; first time: right-click → Open |

Everything Py Design Studio needs is included. It updates itself (Help → Check for Updates…), and **Help → User Guide (F1)** explains every feature.

## Release a new version (for maintainers)

1. Set the version in `pycode/__init__.py`, commit and push.
2. Tag it, for example `git tag v1.0.1 && git push origin v1.0.1`.
3. GitHub Actions (`.github/workflows/release.yml`) builds the .deb, AppImage, Windows installer and .dmg, and publishes them as a GitHub Release with `SHA256SUMS.txt`. Installed copies of Py Design Studio offer the update within a day.

To build an installer on your own computer: `pip install pyinstaller`, then `python packaging/build.py` (output in `dist/`).

## Run from source

### Linux Mint / Ubuntu
```bash
sudo apt install python3-venv libxcb-cursor0
cd Py Design Studio
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

### Windows 10/11
```bat
cd Py Design Studio
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

You can also open a folder or file directly: `python run.py path/to/folder`

## Troubleshooting
- **Blank editor area:** your PySide6 install may lack Qt WebEngine. Run `pip install --force-reinstall PySide6`. Py Design Studio falls back to a basic editor until then.
- **"Could not load the Qt platform plugin xcb" on Linux:** install `libxcb-cursor0` (see above).
- **Debug output from the editor:** start with `PYCODE_DEBUG=1 python run.py`.

## License
MIT. See `LICENSE`. The bundled Monaco editor is also MIT-licensed (`pycode/editor/web/vs/MONACO_LICENSE.txt`).
