# Py Design Studio Build Guide

*Py Design Studio was called **PyCode** up to version 1.0.0. Phase sections describe files and paths as they were then (for example `pycode.spec`, `/opt/pycode`, `.pycode/`); section 20 lists what the rename changed.*

This guide records everything about building Py Design Studio: the plan, the decisions, what each phase delivers, how to run and test it, and every change along the way. It's updated at the end of each phase.

**Current status:** ✅ **All 13 phases complete** · version **1.0.1** · last updated 2026-12-24

---

## 1. What Py Design Studio is

Py Design Studio is an open-source, VS Code-style desktop IDE built with **Python + PySide6**. It writes, builds, runs and packages code in many languages. Languages and tools install as **one-click Extensions**. It integrates with **GitHub**, creates **installers for Windows, Linux and macOS** (macOS through GitHub Actions), and has its own **MCP server** so Claude and local AI tools can build software inside it.

---

## 2. Decisions

| Area | Decision |
|---|---|
| Name | Py Design Studio |
| License | MIT (can be revisited later) |
| Language / GUI toolkit | Python 3 + PySide6 (Qt 6) |
| Editor component | Monaco (the VS Code editor, MIT) inside Qt WebEngine, with a basic fallback editor |
| Development / testing OS | Linux Mint and Windows. No Mac needed |
| macOS builds | GitHub Actions on GitHub's Mac machines |
| Code signing | Unsigned for now. Users click "Run anyway" (Windows) or "Open Anyway" (macOS) |
| Core install | Editor, Preferences, terminal, Git/GitHub, Extensions Manager only |
| Languages and tools | One-click Extensions in 5 categories: Languages, Runtimes, Frameworks, Tools, Themes |
| Extension installs | Up front (Setup screen), manually (Extensions panel), or when needed (auto-detect) |
| Extension sources | Your own registry only. A setting can allow other sources later |
| GitHub account | Wolfman-OG |
| Extension registry repo | https://github.com/Wolfman-OG/pycode-extensions (public, MIT) |
| Registry list address | https://raw.githubusercontent.com/Wolfman-OG/pycode-extensions/main/index.json |
| GitHub sign-in | Device flow with your own OAuth App (Client ID in Preferences/settings), or a personal access token. Token kept in the system keychain (`keyring`), with a private file as fallback |
| Toolchains | Portable installs into Py Design Studio's folder first, system package manager as fallback |
| Smart features | Language servers (LSP) for completion, Debug Adapter Protocol (DAP) for debugging |
| GUI apps | Code-only templates **and** visual designers. C# GUI uses Avalonia (cross-OS). Java GUI uses Swing (built into the JDK) |
| AI line completion | Both local (Ollama) and cloud, user's choice |
| AI integration | Built-in MCP server with approval prompts and an activity log |
| Terminal | xterm.js (VS Code's terminal) + a real pseudo-terminal: Python `pty` on Linux/macOS, ConPTY via pywinpty on Windows |
| C++ GUI toolkit | Qt 6 with CMake (same toolkit as Py Design Studio; works with Qt Designer in Phase 12) |

---

## 3. Target languages

| Language | Compiler / runtime | Language server | Debugger | Extension phase |
|---|---|---|---|---|
| Python | CPython | pyright | debugpy | 3 |
| C / C++ | GCC/Clang, MinGW-w64 on Windows | clangd | gdb / lldb | 3 |
| JavaScript | Node.js (Bun for executables) | typescript-language-server | Node inspector | 3 |
| C# | .NET SDK | csharp-ls | netcoredbg | 4 |
| Java | OpenJDK | Eclipse JDT LS | java-debug | 4 |
| PHP | PHP CLI | Phpactor | Xdebug | 4 |
| Assembly | NASM + linker | asm-lsp | gdb | 4 |
| COBOL | GnuCOBOL | Che4z COBOL LSP | gdb (limited) | 4 |

Notes:
- **Assembly is not portable.** Each OS and CPU (x86-64 vs ARM) needs its own source. Py Design Studio provides a template for each target.
- **PHP is not compiled.** Packaging bundles the PHP runtime (or uses static-php-cli/phpmicro).

---

## 4. Phase plan

| Phase | Name | Status |
|---|---|---|
| 1 | Core editor + Preferences + themes | ✅ Complete |
| 2 | Extensions system (registry, panel, Setup screen, Quick picks, auto-detect, Extension Creator) | ✅ Complete |
| 3 | Python, C/C++, JavaScript extensions + Build & Run + code-only GUI templates | ✅ Complete |
| 4 | C#, Java, PHP, Assembly, COBOL extensions + their GUI templates | ✅ Complete |
| 5 | GitHub integration | ✅ Complete |
| 6 | Packager (local: Linux + Windows) | ✅ Complete |
| 7 | Cloud Build via GitHub Actions (adds macOS) | ✅ Complete |
| 8 | Smart completion (LSP) + debugging (DAP) | ✅ Complete |
| 9 | MCP server + AI & MCP preferences + "Connect AI tools" screen | ✅ Complete |
| 10 | AI line completion + built-in AI chat panel + custom app icon | ✅ Complete |
| 11 | Py Design Studio's own installers (Windows/Linux/macOS) + auto-update + User Guide | ✅ Complete |
| 12 | Visual designer templates + external designers (Qt Designer, Scene Builder, Avalonia) | ✅ Complete |
| 13 | Built-in drag-and-drop designer | ✅ Done |

### Phase summaries

**Phase 2: Extensions system.** Extension manifest format and a GitHub-hosted registry (`index.json`). Extensions panel with search, Install/Uninstall/Disable/Update/Repair, categories and automatic dependencies. First-launch **Choose Your Extensions** screen with Quick picks (Web Developer, Desktop/Systems, Full Stack, Everything) and download/disk totals. Auto-detect from project files (Automatic / Ask me first / Never). A project recommendations file for cloned repos. **Extension Creator** form that publishes to the registry.

**Phase 3: First language extensions.** Python, C/C++, JavaScript + Node.js: toolchain detection and install, Build and Run buttons, clickable error output, console and code-only GUI templates.

**Phase 4: Remaining language extensions.** C# (.NET, Avalonia GUI), Java (JDK, JavaFX), PHP, Assembly (per-OS templates), COBOL (GnuCOBOL). Runtime and framework extensions (Bun, Deno, React, Django, Laravel, etc.).

**Phase 5: GitHub.** Device-code sign-in with the token kept in the OS keychain. Clone, init, commit, push/pull, branches, diff view, create repo.

**Phase 6: Packager (local).** Build → Package… → choose targets. Linux `.deb` + AppImage, Windows `.exe` (NSIS/Inno Setup) or `.msi`. Cross-builds where the language allows (C/C++, C#, JavaScript).

**Phase 7: Cloud Build.** Py Design Studio generates a GitHub Actions workflow, pushes, starts the run, shows progress and downloads the installers. Adds macOS `.app`/`.dmg`.

**Phase 8: Smart completion + debugging.** Language servers for each extension, error underlines, go-to-definition. Breakpoints, stepping and variable inspection.

**Phase 9: MCP server.** Tools: create_project, list/read/write files, open_in_editor, install_extension, build, run, get_errors, run_terminal_command, package, git_commit/push, github_create_repo, get_preferences. stdio and localhost HTTP connections with an access key. Approval prompts, access levels, project-folder limit, activity log. **Connect AI tools** screen with copyable configs.

**Phase 10: AI features.** Ghost-text line completion (Tab to accept) with local and cloud models. AI chat panel powered by the same MCP tools.

**Phase 11: Py Design Studio installers.** Windows `.exe`, Linux `.deb` + AppImage, macOS `.dmg` built by GitHub Actions on each release tag. Auto-update. App-menu launchers and shortcuts follow the custom app icon (added in Phase 10).

**Phase 12: Visual designer integration.** "Visual designer" project option with form files (`.ui`, `.axaml`, `.fxml`) plus code files. External designers installed as Tool extensions.

**Phase 13: Built-in designer.** Drag-and-drop designer docked inside Py Design Studio, starting with PySide6/Qt, then Avalonia and JavaFX.

---

## 5. Menu structure (final design)

```
File        New File ▸ · New Project… · Open File… · Open Folder… · Open Recent ▸ · Save · Save As… · Save All · Close Editor · Close Folder · Exit
Edit        Undo · Redo · Cut · Copy · Paste · Select All · Find · Replace · Go to Line… · Toggle Line Comment · Format Document · Trigger Suggestions · Command Palette…
View        Sidebar · Explorer · Extensions · Source Control · Panel · Terminal · Output · Zoom In/Out/Reset · Word Wrap · Minimap
Build       Build · Run · Stop · Clean Build Folder · Set Up Python Environment · Install npm Dependencies · Package… · Cloud Build… · Cloud Build Status · Debug (8)
Git         Sign in to GitHub… / Sign Out · Clone Repository… · Initialize Repository · Publish to GitHub… · Commit… · Push · Pull · Sync · Switch Branch… · Create Branch… · Open on GitHub · Refresh
Extensions  Browse · Installed · Check for Updates · Detect Extensions for This Project · Save Project Recommendations · Create Extension… · Run Setup Again…
Preferences Theme ▸ (Light / Dark / Follow System / installed theme extensions / Get More Themes…) · Auto Code Completion · All Preferences…
Help        Welcome · Py Design Studio Build Guide · Connect AI Tools… · About Py Design Studio
```

Items for later phases are already in the menus, shown disabled with their phase number.

Edit-menu shortcuts (Ctrl+C, Ctrl+V, Ctrl+Z, Ctrl+F…) and Ctrl+W only act while the editor has focus, so in the terminal Ctrl+C still stops a program. In the terminal, copy is Ctrl+Shift+C and paste is Ctrl+Shift+V.

---

## 6. Project folder layout

```
Py Design Studio/
├── run.py                      Start Py Design Studio:  python run.py [folder-or-file]
├── requirements.txt            PySide6, keyring (+ pywinpty on Windows)
├── README.md
├── LICENSE                     MIT
├── Py Design Studio build guide.md       This file
├── docs/screenshots/           The final screenshots of Py Design Studio 1.0 (used by the User Guide)
├── docs/screenshots/history/   Every phase's screenshots, kept as the project's history
├── docs/user-guide/            Phase 11: the User Guide pages (Markdown, shown by Help → User Guide)
├── packaging/                  Phase 11: building Py Design Studio's own installers
│   ├── pycode.spec             PyInstaller: bundles Python, PySide6/Qt WebEngine and Py Design Studio
│   └── build.py                python packaging/build.py → dist/ (.deb, AppImage, setup.exe or .dmg + SHA256SUMS.txt)
├── .github/workflows/release.yml   Phase 11: builds all installers on each v* tag and publishes a GitHub Release
└── pycode/
    ├── __init__.py             Name, version, current phase
    ├── __main__.py             Allows:  python -m pycode
    ├── app.py                  Entry point (QApplication setup)
    ├── main_window.py          Window layout, menus, status bar, session
    ├── settings.py             JSON settings (includes keys for later phases)
    ├── themes.py               Light / Dark / Follow system
    ├── languages.py            Languages, file-type detection, project templates
    ├── editor/
    │   ├── editor_area.py      Tabs, open/save/close, unsaved-changes prompts
    │   ├── monaco_view.py      Monaco inside Qt WebEngine + Python↔JS bridge
    │   ├── plain_editor.py     Fallback editor when Qt WebEngine is missing
    │   └── web/
    │       ├── editor.html
    │       ├── pycode-editor.js  JS side of the bridge, COBOL + Assembly colouring
    │       └── vs/             Monaco editor 0.52.2 (bundled, works offline)
    ├── panels/
    │   ├── file_tree.py        Explorer
    │   ├── terminal.py         Built-in terminal
    │   ├── output_panel.py     Output log
    │   ├── welcome.py          Welcome page
    │   ├── extensions_panel.py Extensions sidebar
    │   ├── banner.py           Notice bar above the editor ("This project uses… Install?")
    │   ├── problems_panel.py   Problems tab
    │   ├── cloud_panel.py      CLOUD BUILD tab (live progress)
    │   ├── debug_panel.py      RUN AND DEBUG sidebar + DEBUG CONSOLE tab
    │   ├── ai_activity.py      AI ACTIVITY tab (every MCP request)
    │   ├── ai_chat.py          AI CHAT sidebar (Ctrl+Alt+I)
    │   ├── source_control.py   Source Control sidebar
    │   ├── xterm_terminal.py   Full terminal (xterm.js + PTY), falls back to terminal.py
    │   └── terminal_web/       xterm.js 5.5 + fit add-on (bundled, MIT) and terminal.html
    ├── dialogs/
    │   ├── preferences.py      All Preferences dialog
    │   ├── new_project.py      New Project dialog
    │   ├── setup_wizard.py     Choose Your Extensions (first launch / Run Setup Again)
    │   ├── github_signin.py    Sign in to GitHub (browser code or token)
    │   ├── clone_dialog.py     Clone Repository
    │   ├── publish_repo.py     Publish to GitHub (create repo)
    │   ├── diff_view.py        Side-by-side diff (Monaco diff editor; editor/web/diff.html)
    │   ├── package_dialog.py   Build → Package…
    │   ├── cloud_dialog.py     Build → Cloud Build…
    │   ├── run_config.py       Build → Run Configuration… (.pycode/launch.json)
    │   └── extension_creator.py Create Extension form
    ├── resources/
    │   ├── check.svg           Checkbox tick used by the themes
    │   └── app_icon.png/.ico   Default icon for packaged apps
    ├── extensions/             Phase 2: Extensions system
    │   ├── manifest.py         Manifest format, validation, install planning (no Qt — shared with the registry repo)
    │   ├── registry.py         Loads index.json: online → saved copy → built-in copy
    │   ├── registry_tools.py   Builds index.json from manifests (also the registry's tools/build_index.py)
    │   ├── manager.py          Installed state, install queue + dependencies, uninstall, enable/disable, updates, checks
    │   ├── installer.py        Runs apt/dnf/winget/brew/script steps; downloads portable toolchains (SHA-256 checked)
    │   ├── detect.py           Auto-detect from project files + .pycode/extensions.json recommendations
    │   └── builtin_index.json  Copy of the registry bundled with Py Design Studio (works offline / before upload)
    ├── build/                  Phase 3: Build & Run
    │   ├── providers.py        How to build/run every language: Python, C, C++ (gcc/g++ or CMake), JavaScript/TypeScript
    │   │                       (Node/npm, Bun, Deno), C# (.NET), Java (javac/Maven/Gradle), PHP, Assembly (NASM), COBOL
    │   ├── controller.py       Build in the Output panel, run in the terminal, Stop, Clean, setup prompts
    │   └── problems.py         Reads compiler/interpreter output: clickable locations + Problems
    ├── git/                    Phase 5: Git + GitHub
    │   ├── gitcli.py           Runs git in the background; parses `git status --porcelain=v2`
    │   ├── scm.py              Stage, commit, push, pull, sync, branches, clone, init, publish
    │   ├── account.py          The signed-in GitHub account
    │   ├── credentials.py      Token in the system keychain; GIT_ASKPASS helper so git uses it
    │   └── github_api.py       GitHub API: device-flow sign-in, repos, create repo, publish extensions
    ├── packager/               Phase 6: installers
    │   ├── payload.py          Builds the app folder per language and OS (PyInstaller, MinGW, dotnet publish,
    │   │                       jpackage, Bun, electron-builder…) and finds .deb library dependencies
    │   ├── installers.py       .deb (dpkg-deb), AppImage (appimagetool), Windows .exe (NSIS)
    │   ├── controller.py       Build → Package…: what's possible here, runs everything, saves .pycode/package.json
    │   ├── runner.py           Runs packaging steps one after another, output in the Output panel
    │   ├── tasks.py            Packaging task definitions (no Qt), shared with Cloud Build
    │   └── cli.py              Command-line packager, copied into projects as .pycode/ci/package.py
    ├── cloud/                  Phase 7: Cloud Build
    │   ├── workflow.py         Writes .github/workflows/release.yml and copies the packager into .pycode/ci
    │   └── controller.py       Push, start, follow the run, cancel, download installers, show failure logs
    ├── lsp/                    Phase 8: language servers
    │   ├── framing.py          Talks to a server/adapter process over stdin/stdout (Content-Length messages)
    │   ├── client.py           One language server: start-up, open/change/save documents, requests, diagnostics
    │   └── manager.py          Starts the right server per file and project, connects it to the editor,
    │                           applies renames across files, lists references
    ├── debug/                  Phase 8: debugger
    │   └── session.py          Debug Adapter Protocol client: debugpy, gdb (-i dap), netcoredbg; launch.json
    ├── mcp/                    Phase 9: MCP server for AI tools
    │   ├── server.py           Streamable HTTP endpoint on 127.0.0.1 (token), MCP protocol, sessions, mcp.json
    │   ├── tools.py            The 31 tools (read, edit, build/run, debug, Git, package, Cloud Build…)
    │   ├── approvals.py        Access levels, "Always Allow" per project, the approval prompt
    │   ├── bridge.py           stdio ⇄ HTTP bridge (run.py --mcp-bridge) for Claude Desktop / Claude Code
    │   └── connect.py          AI → Connect AI Tools… dialog
    ├── ai/                     Phase 10: AI
    │   ├── providers.py        Ollama, Anthropic (Claude) and OpenAI-compatible: streaming chat, tool calls,
    │   │                       model lists, short completions
    │   └── completion.py       AI line completion (ghost text) + cleaning up model answers
    ├── app_icon.py             Phase 10: Py Design Studio's icon / your own image (crop, sizes, .ico, launchers)
    ├── updater.py              Phase 11: checks GitHub Releases, downloads + verifies, installs updates
    ├── designer/               Phase 12: visual designers
    │   ├── forms.py            Reads .ui / .fxml / .axaml, finds their code, writes event handlers
    │   ├── templates.py        "Desktop GUI App — visual designer" projects (Python/C++ Qt, JavaFX, Avalonia)
    │   ├── controller.py       Opens forms in Qt Designer / Scene Builder, notices saves
    │   └── connect_dialog.py   Connect Widgets to Code…
    │   └── builtin/            Phase 13: Py Design Studio's own designer
    │       ├── model.py        One form model for all three toolkits; reads/writes .ui, .fxml, .axaml
    │       │                   (anything it doesn't edit is kept as it was)
    │       ├── canvas.py       The form canvas: real widgets, selection, drag/drop, layouts, alignment guides
    │       └── view.py         The Design view: palette, object tree, properties, toolbar, undo/redo, preview
    └── help/                   Phase 11: User Guide
        ├── guide.py            Pages, titles and search (docs/user-guide/*.md)
        └── viewer.py           Help → User Guide window (F1), Keyboard Shortcuts, "?" buttons
```

---

## 7. Phase 1: Core editor ✅

### What was built
- **Main window** in the VS Code layout: activity bar (left), Explorer sidebar, editor tabs, bottom panel (Terminal + Output), blue status bar.
- **Monaco editor** (VS Code's editor) bundled locally, so it works offline. One editor instance with a separate document per tab, keeping memory use low.
  - Syntax colouring for all 9 target languages. COBOL and Assembly (NASM) colouring were written for Py Design Studio, since Monaco doesn't include them.
  - Also JSON, HTML, CSS, Markdown, YAML, SQL, Shell, PowerShell, TypeScript, Go, Rust, Ruby, Kotlin and more.
  - Find/Replace, Go to Line, comment toggle, format, Command Palette (F1), multi-cursor, bracket colouring, minimap.
- **Tabs:** open, switch, reorder, close. A `●` marks unsaved changes and disappears again if you undo back to the saved text. Prompts to save on closing a tab or the app.
- **Saving:** Save, Save As, Save All. Line endings and UTF-8 are preserved, binary files are refused, and you're warned before opening files over 20 MB. As a safety guard, Py Design Studio never writes a file if it can't read the editor's contents.
- **Explorer:** folder tree with New File, New Folder, Rename (F2), Move to Trash and Copy Path.
- **Terminal:** a persistent shell (bash on Linux/macOS, cmd on Windows), so `cd` and variables carry over. Prompt shows the current folder, ↑/↓ recalls history, and Stop restarts the shell. It follows the opened folder.
- **Output panel:** timestamped log of Py Design Studio activity (build output goes here in Phase 3).
- **Preferences menu:**
  - Theme ▸ Light / Dark / Follow System (follows the OS live when it changes)
  - Auto Code Completion ON/OFF
  - All Preferences… (Ctrl+,): Appearance, Code Completion, Editor (font size, tab size, word wrap, minimap). The Extensions and AI & MCP pages are present but disabled until their phases.
  - Changes apply immediately and are saved automatically.
- **Language menu:** File → New File ▸ (pick a language) and File → **New Project…** with starter projects for Python, C, C++, C# (with `.csproj`), Java, JavaScript (with `package.json`), PHP, Assembly and COBOL. GUI templates are listed but disabled until Phases 3–4 and 12.
- **Status bar:** cursor position, encoding, language mode (click to change), phase number.
- **Session memory:** window size, sidebar/panel visibility, last folder, recent folders and files.

### How Auto Code Completion works in Phase 1
- **ON:** suggestions pop up as you type, from keywords and words in the current file. JavaScript/TypeScript get full smart suggestions and error checking from Monaco's built-in language service.
- **OFF:** no automatic popups. Ctrl+Space still shows suggestions on request.
- Phase 8 adds language servers for every language. Phase 10 adds AI whole-line completion.

### Where settings are saved
| OS | Path |
|---|---|
| Linux | `~/.config/Py Design Studio/settings.json` |
| Windows | `%LOCALAPPDATA%\Py Design Studio\settings.json` |
| macOS | `~/Library/Preferences/Py Design Studio/settings.json` |

### How to run
Linux Mint:
```bash
sudo apt install python3-venv libxcb-cursor0
cd Py Design Studio
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python run.py
```
Windows:
```bat
cd Py Design Studio
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

### Test checklist
- [ ] Welcome page shows on start. New Project creates a project for each language and opens it
- [ ] Open Folder shows the tree, and double-clicking a file opens it in a tab
- [ ] Editing shows `●`, saving removes it, and the file on disk is updated
- [ ] Undo back to the saved text removes `●`
- [ ] Closing a modified tab asks to save, and closing the app with changes asks Save All / Discard / Cancel
- [ ] Preferences → Theme switches Light/Dark instantly, including the editor
- [ ] Preferences → Auto Code Completion OFF stops popups, and Ctrl+Space still works
- [ ] COBOL (`.cob`) and Assembly (`.asm`) files are coloured
- [ ] Terminal runs commands, `cd` updates the prompt, and Stop restarts it
- [ ] Status bar language button changes the colouring mode
- [ ] Restarting Py Design Studio reopens the last folder and remembers the theme

### Tested in the build environment
Ran headlessly on Linux with PySide6 + Monaco: project creation for all 9 languages, open/edit/save, dirty markers, multiple tabs, COBOL and NASM tokenising, JavaScript error markers (worker running), terminal `cd`, theme switching, the completion toggle, saved settings, and the fallback editor.

### Screenshots
| Screen | File |
|---|---|
| Welcome page | ![Welcome](docs/screenshots/history/01_welcome.png) |
| Dark theme with tabs and terminal | ![Dark](docs/screenshots/history/02_dark.png) |
| Light theme | ![Light](docs/screenshots/history/03_light.png) |
| Preferences dialog | ![Preferences](docs/screenshots/history/04_prefs.png) |

### Known limitations (planned fixes)
| Limitation | Planned fix |
|---|---|
| Terminal is line-based, so full-screen programs (vim, nano, top) don't display properly | A full terminal emulator in a later phase (with Build & Run work in Phase 3) |
| No Build or Run yet | Phase 3 |
| Completion is keyword/word-based except for JavaScript | Phase 8 (language servers) |
| Fallback editor has no syntax colouring | Only used if Qt WebEngine is missing. Reinstall PySide6 |

---

## 8. Phase 2: Extensions system ✅

### What was built
- **Extension manifest format (schema 1).** One JSON file per extension describes its name, category, dependencies, language and file types, auto-detect rules, how to check whether its tools are installed, and how to install them on each OS. The full format is documented at the top of `pycode/extensions/manifest.py`.
- **Your registry** (`Wolfman-OG/pycode-extensions`), with **28 extensions** in 5 categories:

| Category | Extensions |
|---|---|
| Languages | Python, C / C++, C#, Java, JavaScript, TypeScript, PHP, Assembly (NASM), COBOL, Go, Rust |
| Runtimes | Node.js, Bun, Deno, .NET SDK, Java JDK 21 |
| Frameworks | React, Vue, Django, Flask, Laravel, Spring Boot |
| Tools | CMake, Composer, Docker |
| Themes | Monokai, Solarized Light, High Contrast Dark |

- **Where Py Design Studio gets the list:** online registry → last downloaded copy → copy built into Py Design Studio. It loads instantly from the local copy, then refreshes online in the background. Until `index.json` is uploaded, the built-in copy is used and the Extensions panel says so.
- **Extensions Manager:**
  - **Install** queues extensions and their **dependencies first** (e.g. Laravel → PHP → Composer → Laravel).
  - **Checks first, downloads second.** Each extension runs its check command (e.g. `g++ --version`), and if the tool is already on the computer it's reused and nothing is downloaded.
  - **Install methods:** apt / dnf on Linux (one graphical password prompt through `pkexec`; refreshes package lists and retries if they're out of date), winget on Windows, Homebrew on macOS, install scripts, and **portable downloads** into Py Design Studio's own folder with SHA-256 verification (the code is ready, and registry entries can start using it in Phase 3).
  - If an OS has no automatic installer (e.g. COBOL on Windows), the extension is marked **Needs setup** with a link to the manual download, and **Repair** re-checks afterwards.
  - **Uninstall** warns if other extensions depend on it. System-wide programs are left in place (other apps may use them). Portable toolchains are deleted.
  - **Enable / Disable**, **Update** (version compare with the registry), **auto-update** setting, and **Repair**.
- **Extensions panel** (activity bar icon or Ctrl+Shift+X): search, filter (All / Installed / Updates / Not installed / each category), status badges (✓ installed, ⚠ needs setup, ⏸ disabled, ⬆ update, ⏳ installing). The details pane shows what it will install on *this* computer, dependencies, size and file types. Clicking the active activity-bar icon hides the sidebar, as in VS Code.
- **Choose Your Extensions** screen on first launch (and Extensions → Run Setup Again…): every category with checkboxes, **Quick picks** (Web Developer, Desktop / Systems, Full Stack, Low-level & Legacy, Everything), Select All / Clear, live **download and disk totals**, dependencies ticked automatically, installed ones shown as "(installed)". Installs run in the background, so you can keep using the editor.
- **Auto-detect.** On opening a folder, Py Design Studio scans the project files (`package.json` contents, `manage.py`, `.csproj`, `Cargo.toml`, etc.). On opening a file, it checks the file type. Missing extensions are handled by **Preferences → Extensions**:
  - **Install them automatically:** installs in the background with a status message
  - **Ask me first** (default): a bar above the editor, e.g. *"This project uses JavaScript, Node.js, React. Install the extensions?"* with **Install all / Not now / Don't ask for this folder**
  - **Never:** nothing happens
- **Project recommendations:** Extensions → Save Project Recommendations writes `.pycode/extensions.json`. Commit it, and anyone who opens the project is offered the same extensions. (Project templates no longer ignore `.pycode/`.)
- **Extension Creator** (Extensions → Create Extension…): a form with a live `manifest.json` preview and validation.
  - **Install Locally** to test it straight away
  - **Save Manifest…**
  - **Add to Registry Folder…**, which writes `extensions/<id>/manifest.json` into your local registry copy and rebuilds `index.json`, ready to upload. One-click publishing comes with GitHub sign-in in Phase 5.
  - **Load Manifest…** to edit an existing one
- **Theme extensions** work fully: installed themes appear in Preferences → Theme and the Appearance page, and colour both the window and the editor.
- **New Project** shows whether the language's extension is installed, with an **Install Extension** button.
- **Preferences → Extensions** page is live: install mode, auto-update, registry address, "Allow other extension sources" (shown but locked, per your decision), Run Setup Again.
- **Status bar** shows a progress indicator while extensions install. Details stream to the Output panel.
- Version is now **0.2.0**.

### Screenshots
| Screen | File |
|---|---|
| Choose Your Extensions (first launch) | ![Setup](docs/screenshots/history/05_phase2_setup.png) |
| Quick pick "Low-level & Legacy" + Monokai ticked | ![Quick pick](docs/screenshots/history/06_phase2_setup_quick_pick.png) |
| Extensions panel with install log | ![Panel](docs/screenshots/history/07_phase2_extensions_panel.png) |
| Auto-detect bar + Monokai theme | ![Auto-detect](docs/screenshots/history/08_phase2_autodetect_monokai.png) |
| Preferences → Extensions | ![Prefs](docs/screenshots/history/09_phase2_prefs_extensions.png) |
| Extension Creator | ![Creator](docs/screenshots/history/10_phase2_extension_creator.png) |
| New Project with extension status | ![New project](docs/screenshots/history/11_phase2_new_project.png) |

### Where extension data is saved
| OS | Folder |
|---|---|
| Linux | `~/.local/share/Py Design Studio/` (`extensions/`, `toolchains/`) |
| Windows | `%LOCALAPPDATA%\Py Design Studio\` |
| macOS | `~/Library/Application Support/Py Design Studio/` |

### Publish the registry (one-time, on the GitHub website)
1. Unzip **pycode-extensions-registry.zip**.
2. Open https://github.com/Wolfman-OG/pycode-extensions, then **Add file → Upload files**.
3. Drag in everything from the unzipped folder: `index.json`, `quick_picks.json`, `README.md`, and the `extensions` and `tools` folders. Dragging folders keeps their structure.
4. Commit message, e.g. "Add Py Design Studio extension registry", then **Commit changes**.
5. In Py Design Studio, click ⟳ in the Extensions panel. The note at the bottom should change to "…from the online registry".

### Test checklist
- [ ] First launch shows Choose Your Extensions. Quick picks tick the right items, and the totals update
- [ ] Ticking Laravel also ticks PHP and Composer
- [ ] Tools already installed are reported as "Found on this computer — using it" in the Output panel
- [ ] Installing something new on Linux asks for your password once, then shows ✓
- [ ] The Extensions panel search and filters work. Uninstall warns about dependents
- [ ] Monokai / Solarized Light / High Contrast appear under Preferences → Theme once installed
- [ ] Opening a folder with `package.json` shows the install bar (Ask me first). Automatically installs without asking. Never shows nothing
- [ ] Opening a `.go` file offers the Go extension
- [ ] Create Extension: fill in Kotlin, Add to Registry Folder writes the files and rebuilds `index.json`
- [ ] After uploading the registry, ⟳ shows "online registry"

### Tested in the build environment
Headless on Ubuntu 24.04 (the base of Linux Mint 22): Setup screen with Quick picks and auto-ticked dependencies; a real apt install of COBOL (with the package-list refresh and retry); reuse of tools already installed (g++, NASM, Python); a theme extension applied to the window and editor; dependency ordering; uninstall; auto-detect banners for a React project and a Go file; Extension Creator building a Kotlin manifest and adding it to a registry folder; the New Project install button; the online registry correctly reporting HTTP 404 until `index.json` is uploaded; and the Phase 1 tests rerun.

### Not yet tested on real machines
- **Windows installs through winget.** The package IDs (`Python.Python.3.12`, `BrechtSanders.WinLibs.POSIX.UCRT`, `PHP.PHP.8.3`, `NASM.NASM`, `OpenJS.NodeJS.LTS`, `Microsoft.DotNet.SDK.8`, `EclipseAdoptium.Temurin.21.JDK`, etc.) need checking on a Windows PC. If one is wrong, fix it in the registry. Py Design Studio itself doesn't need an update.
- **The pkexec password prompt on Linux Mint's desktop.** The build environment runs as root, so it never needed one.

### Known limitations
| Limitation | Planned fix |
|---|---|
| Language extensions set up toolchains, but there's no Build/Run button yet | Phase 3 |
| Publishing an extension means uploading files on GitHub by hand | One-click publish with GitHub sign-in (Phase 5) |
| Other extension sources are locked | Unlock when you decide to open Py Design Studio to other publishers |
| No portable (no-admin) toolchains in the registry yet | Phase 3 adds portable entries where useful |

---

## 9. Phase 3: First languages + Build & Run ✅

### What was built
- **Build & Run engine** (Build menu, and the green **▶ Run** button at the right end of the tab bar):

| Action | Shortcut | What happens |
|---|---|---|
| Build | Ctrl+Shift+B | Saves your files, then builds. Output appears in the **Output** tab, with errors coloured and clickable |
| Run | F5 | Compiled languages build first. The program then runs in the **Terminal**, so it can read keyboard input |
| Stop | Shift+F5 | Stops a running build, or sends Ctrl+C to the running program |
| Clean Build Folder | | Deletes the `build` folder (C / C++) |
| Set Up Python Environment | | Creates `.venv` and installs `requirements.txt` |
| Install npm Dependencies | | Runs `npm install` |

- **What gets built and run.** The active file's language wins. Otherwise Py Design Studio looks at the project: `CMakeLists.txt` means C++, `package.json` means JavaScript, `main.py` / `requirements.txt` means Python, and so on.

| Language | Build | Run |
|---|---|---|
| Python | Checks every file for syntax errors (`compileall`), skipping `.venv` | The open `.py` file, otherwise `main.py` / `app.py`. Uses the project's `.venv` automatically |
| C | `gcc -std=c11 -Wall -Wextra -g` on the sources in the project root and `src/` → `build/<name>` | `./build/<name>` |
| C++ | `g++ -std=c++17 …` the same way. `include/` is added automatically | `./build/<name>` |
| C++ with CMake | `cmake -S . -B build` (Ninja if installed) then `cmake --build build` | The executable named in `add_executable` |
| JavaScript | `npm run build` if the project has one, otherwise `node --check` on each file | `npm start` if defined, otherwise `node <file>` |

- **Setup prompts before running.** A Python project with `requirements.txt` but no `.venv` gets offered "create one and install the requirements". A JavaScript project with packages but no `node_modules` gets offered `npm install`.
- **Missing tools.** If the compiler isn't installed, Py Design Studio shows the bar offering to install the right extension, instead of a confusing error.
- **Clickable errors.** Output lines that point at a file are underlined. Click one to open the file at that line. This understands GCC/G++ and MinGW, Python tracebacks and syntax errors, Node.js errors and stack traces, and CMake errors.
- **Problems tab.** Lists the errors and warnings from the last build. The tab title shows the count, e.g. "PROBLEMS (1)", and clicking an entry jumps to it. It opens on its own when a build fails.
- **Red squiggles in the editor** under build errors, with the message on hover.
- **Full terminal.** xterm.js (the terminal inside VS Code) connected to a real pseudo-terminal. Colours, `nano`, `vim`, `top`, Tab completion, history and Ctrl+C all work, and it resizes with the panel. If that can't start, Py Design Studio falls back to the simple terminal.
- **GUI templates.** New Project → Template → **Desktop GUI App — code only**:

| Language | Template | First Run |
|---|---|---|
| Python | PySide6 window with a label and a button | Offers to create `.venv` and install PySide6 |
| C++ | Qt 6 window + `CMakeLists.txt` | Py Design Studio offers the C / C++, CMake and **Qt 6 (C++)** extensions |
| JavaScript | Electron window (`main.js` + `index.html`) | Offers `npm install`, which downloads Electron (~100 MB) |

- **New registry extension: Qt 6 (C++)**, giving 29 extensions in total. It's also added to the "Desktop / Systems" Quick pick.
- **The built-in list now combines with the online registry.** Extensions that ship with a newer Py Design Studio stay available even before you upload the new registry files, and the newer version of an extension wins.
- **Portable installs per CPU.** A manifest can give separate x64 / arm64 downloads. No registry entries use this yet (see below).
- **Banner fixes:** it now names everything the project needs in one message (e.g. "This project uses JavaScript, Node.js"), starts with a 🧩, and shows up the moment the project opens.
- Version is now **0.3.0**.

### Where to look (with screenshots)
- **Install bar (auto-detect):** across the top of the editor area, above the file tabs. It only appears when the project needs an extension that isn't installed yet. See `14_phase3_cpp_error_problems.png`.
- **▶ Run button:** the right end of the tab bar.
- **Terminal / Output / Problems:** the tabs of the bottom panel.

| Screen | File |
|---|---|
| Run: program asks for input in the terminal | ![Run](docs/screenshots/history/12_phase3_run_in_terminal.png) |
| Python syntax error in Problems | ![Python error](docs/screenshots/history/13_phase3_python_error_problems.png) |
| C++ error in Problems + install bar + Run button | ![C++ error](docs/screenshots/history/14_phase3_cpp_error_problems.png) |
| Qt 6 GUI template built with CMake + Ninja | ![Qt build](docs/screenshots/history/15_phase3_qt_gui_cmake_build.png) |
| New Project with the GUI template | ![GUI template](docs/screenshots/history/16_phase3_new_gui_project.png) |
| Red squiggle under a build error | ![Squiggle](docs/screenshots/history/17_phase3_error_underline.png) |

### Upload the registry update
Upload these to `Wolfman-OG/pycode-extensions` (Add file → Upload files) from **pycode-extensions-registry.zip**:
- `extensions/qt/manifest.json` (new)
- `index.json` and `quick_picks.json` (updated)
- `tools/manifest.py` (updated)

Py Design Studio 0.3.0 already includes Qt 6 from its built-in list, so this is for consistency and for anyone on an older version.

### Test checklist
- [ ] New Project → Python → Console → Run (F5): "Hello from …" appears in the Terminal
- [ ] Add a syntax error, then Build: the Problems tab opens, and clicking the error jumps to the line with a red squiggle
- [ ] New Project → C++ → Console → Run: compiles to `build/` and runs
- [ ] New Project → C → Run
- [ ] New Project → JavaScript → Run (needs the JavaScript + Node.js extensions)
- [ ] New Project → Python → Desktop GUI App → Run: accept the venv prompt, PySide6 installs, a window opens
- [ ] New Project → C++ → Desktop GUI App: accept the C / C++, CMake, Qt 6 install bar → Run opens a Qt window
- [ ] New Project → JavaScript → Desktop GUI App → Run: accept npm install → an Electron window opens
- [ ] Terminal: `nano test.txt` works, Ctrl+C stops `sleep 30`, Ctrl+Shift+C / Ctrl+Shift+V copy and paste
- [ ] Ctrl+C in the editor still copies

### Tested in the build environment
Headless on Ubuntu 24.04:
- Python, C, C++ and JavaScript projects built and run, with their output confirmed in the terminal
- Interactive input to a running program
- Errors parsed into Problems, with click-to-jump and squiggles, for Python, C++ and JavaScript
- The C++ Qt GUI template: Py Design Studio offered the right extensions, installed Qt 6 through apt, and built with CMake + Ninja in 1.8 s
- The Python (PySide6) and C++ (Qt) GUI apps launched
- The Electron template's files validated
- The terminal's TTY, resizing and Ctrl+C
- Phase 1 and 2 tests rerun

### Not yet tested
- **Windows:** the ConPTY terminal (pywinpty), cmd quoting for Run, MinGW builds, and CMake's generator choice.
- **Electron end to end:** downloading Electron is blocked in the build environment.
- **Portable Node.js downloads:** nodejs.org is blocked from the build environment, so the checksums couldn't be verified. Portable entries are deferred until they can be.

### Known limitations
| Limitation | Planned fix |
|---|---|
| Errors from a program while it **runs** (in the terminal) aren't clickable. Only build errors are | Debugging in Phase 8 |
| Build/Run uses one target per project (no "run configurations" yet) | Run configurations with debugging in Phase 8 |
| C#, Java, PHP, Assembly, COBOL show "arrives in Phase 4" | Phase 4 |
| No portable (no-admin) toolchains in the registry yet | Once checksums can be verified |

---

## 10. Phase 4: Remaining languages ✅

### What was built
Build & Run now works for **every language Py Design Studio targets**. As before, Build (Ctrl+Shift+B) shows output and clickable errors in the Output panel, and Run (F5) runs the program in the Terminal.

| Language | Build | Run |
|---|---|---|
| **C#** | `dotnet build <project>.csproj` | `dotnet run --project … --no-build` |
| **Java** (plain) | `javac -d build/classes` on every `.java` file in the project | `java -cp build/classes <MainClass>`. The main class is found automatically, including its package |
| **Java** (Maven) | `mvn compile` (uses `./mvnw` if the project has it) | `mvn exec:java -Dexec.mainClass=…` |
| **Java** (Gradle) | `gradle classes` (uses `./gradlew` if present) | `gradle run` |
| **PHP** (script) | `php -l` on each file (syntax check) | `php <file>` |
| **PHP** (web page) | same | Starts `php -S 127.0.0.1:8000` and opens your browser. Laravel projects use `php artisan serve` |
| **Assembly** | NASM for your OS: `elf64` on Linux, `win64` on Windows, `macho64` on macOS, then linked (`ld`, or `gcc` when the program uses `main`) | `./build/<name>` |
| **COBOL** | `cobc -x` (other `.cob` files in the project are compiled in too) | `./build/<name>` |
| **TypeScript / JS with Bun** | — | `bun run <file>` or `bun run start` (projects with `bun.lock`, or any `.ts` file when Bun is installed) |
| **Deno** | `deno check` | `deno run --allow-all <file>` (projects with `deno.json`) |

- **Clickable errors and Problems for each new compiler:** .NET/MSBuild (`Program.cs(9,21): error CS1525`), javac, Maven (`[ERROR] …:[3,25]`), PHP (`Parse error … on line 2`), NASM and GnuCOBOL. .NET prints every error twice, so Py Design Studio removes the duplicates.
- **Clean Build Folder** now handles languages with more than one build folder (C# `bin` + `obj`; Java `build` or `target`).
- **New templates** (File → New Project → Template):

| Language | Template | Notes |
|---|---|---|
| C# | Desktop GUI App — Avalonia window, all in code (`Program.cs` + `.csproj`) | Runs on Windows, Linux and macOS. The first build downloads Avalonia from NuGet |
| Java | Desktop GUI App — Swing window | Swing is built into the JDK, so nothing extra is downloaded |
| PHP | **Web App** (new template type) — a page with a form | Run starts the web server and opens your browser |
| Assembly | Console App, written for your OS | Linux (syscalls), Windows (`printf` + MinGW linker), macOS (syscalls) |

- **New Project** shows which templates each language has. "(not available)" means that template doesn't apply to that language. "Build & Run: ready (F5)" now shows for every language.
- Version is now **0.4.0**.

### Screenshots
| Screen | File |
|---|---|
| C# error in Problems (line 9, column 21) | ![C#](docs/screenshots/history/18_phase4_csharp_error.png) |
| PHP Web App running on the built-in server | ![PHP web](docs/screenshots/history/19_phase4_php_web_server.png) |
| New Project → PHP → Web App | ![Web template](docs/screenshots/history/20_phase4_new_web_project.png) |

### Test checklist
- [ ] New Project → C# → Console → Run: "Hello from …" in the Terminal (the first build restores from NuGet)
- [ ] New Project → C# → Desktop GUI App → Run: an Avalonia window opens
- [ ] New Project → Java → Console → Run, and → Desktop GUI App → Run (a Swing window)
- [ ] New Project → PHP → Web App → Run: your browser opens the page and the form says hello. Shift+F5 stops the server
- [ ] New Project → Assembly → Run: prints the hello message
- [ ] New Project → COBOL → Run: prints the hello message
- [ ] Put a mistake in each and press Ctrl+Shift+B: the Problems tab shows it, and clicking jumps to the line

### Tested in the build environment
Headless on Ubuntu 24.04, with real compilers:
- **C#** (.NET 8 SDK): console build, run and error reporting, with one Problem for the duplicated error (tested with NuGet switched off, because nuget.org is blocked here)
- **Java**: console build and run, Swing GUI build, javac error reporting
- **PHP**: script run, lint errors, and the Web App served by `php -S` (checked with a real HTTP request: "Hello, Wolfman!")
- **Assembly**: NASM elf64 assemble, link and run, plus an assembler error
- **COBOL**: GnuCOBOL build and run, plus compiler errors
- **Plans:** TypeScript through Bun (ran), Deno, Maven and Gradle
- **Regressions:** Phase 3 tests rerun (Python, C, C++, JavaScript, Qt CMake build)

### Not yet tested
- **Avalonia (C# GUI):** NuGet is blocked from the build environment, so the template couldn't be restored.
- **Maven and Gradle builds:** Maven Central is blocked here. The plans are checked, but not an actual download and build.
- **Windows and macOS assembly:** written to each system's conventions, but not run.
- **Deno run:** Deno isn't installed in the build environment.

### Known limitations
| Limitation | Planned fix |
|---|---|
| Maven run needs the `exec` plugin (downloaded automatically the first time) | — |
| Java runtime errors (stack traces in the terminal) aren't clickable | Debugging in Phase 8 |
| Framework project templates (React, Vue, Django, Flask, Laravel, Spring Boot) not added yet. Those frameworks have their own project generators | Later, as template packs delivered through Extensions |

---

## 11. Phase 5: GitHub integration ✅

### What was built
- **Source Control panel.** Click the third icon in the activity bar, or press Ctrl+Shift+G.
  - The current branch, with ↑ commits to push / ↓ commits to pull
  - A commit message box (Ctrl+Enter commits), and a **✓ Commit** button whose menu also has **Commit & Push** and **Commit All**
  - **⇅ Sync**: pulls from GitHub, then pushes your commits
  - Lists of **Staged Changes**, **Changes** and **Merge Conflicts**, with a coloured letter for each file (M modified, U untracked/new, D deleted, A added, R renamed, ! conflict)
  - **Stage / Unstage / Discard** buttons and a right-click menu. **Double-click a file to see its changes.**
  - In a folder that isn't a repository yet: **Initialize Repository**, **Publish to GitHub…** and **Clone Repository…**
  - It refreshes when you save a file, switch back to Py Design Studio, or git changes something
- **Diff view.** A side-by-side comparison of your changes, using VS Code's diff editor, with a "Side by side" switch and an **Open File** button.
- **Branches.** The status bar shows **⎇ branch ↑n ↓m**. Click it to switch branches (including branches that only exist on GitHub) or create one.
- **Sign in to GitHub** (Git menu, or the button at the bottom of the panel):
  - **With your browser (recommended):** Py Design Studio shows a code like `WOLF-1234`, copies it, and opens GitHub. You enter it there and click Authorize. No password goes through Py Design Studio.
  - **With a token:** paste a personal access token (a link creates one with the right scopes).
  - The token is stored in the **system keychain** (GNOME Keyring on Mint, Credential Manager on Windows, Keychain on macOS). If there isn't one, Py Design Studio asks before storing it in a private file.
  - Git uses the token automatically for push and pull through a small helper (`GIT_ASKPASS`), so it never appears in a command line.
  - Your git name and email are set from your GitHub profile the first time you commit, if they aren't set already.
- **Clone Repository…**: paste a URL, or pick from **your GitHub repositories** (🔒 marks private ones), choose a folder, and Py Design Studio clones it and opens it.
- **Publish to GitHub…**: creates a new repository (**private** by default) for the open folder, makes the first commit if needed, connects it and pushes.
- **Open on GitHub** opens the repository's page in your browser.
- **Pull, Discard and Switch Branch reload open files** that git changed. Files with unsaved edits are left alone, and Py Design Studio tells you which ones.
- **Git is checked at start-up.** If it's missing, the bar offers **Install Git** (new **Git** extension in Tools, 30 extensions in total).
- **Extension Creator → Publish to GitHub:** one click uploads the extension's manifest and an updated `index.json` to `Wolfman-OG/pycode-extensions`. Publishing again with a higher version updates it.
- The GitHub addresses are settings (`github.api_url`, `github.web_url`), ready for GitHub Enterprise.
- Version is now **0.5.0**.

### One-time setup: GitHub OAuth App (for "Sign in with browser")
Browser sign-in needs an OAuth App that belongs to you (this is how VS Code and the GitHub CLI work too). It takes about 2 minutes:
1. Go to **https://github.com/settings/applications/new**
2. **Application name:** `Py Design Studio` · **Homepage URL:** `https://github.com/Wolfman-OG` · **Authorization callback URL:** `http://127.0.0.1`
3. Tick **Enable Device Flow**, then click **Register application**
4. Copy the **Client ID**. It isn't a secret, and you don't need a client secret.
5. In Py Design Studio: **Git → Sign in to GitHub…** → paste the Client ID → **Sign in with GitHub**

To skip this, use the **Use a token** tab instead.

### Screenshots
| Screen | File |
|---|---|
| Source Control panel with a change, branch in the status bar | ![SCM](docs/screenshots/history/21_phase5_source_control.png) |
| Diff view | ![Diff](docs/screenshots/history/22_phase5_diff_view.png) |
| Sign in with a code | ![Sign in](docs/screenshots/history/23_phase5_github_sign_in.png) |
| Clone with your repositories listed | ![Clone](docs/screenshots/history/24_phase5_clone.png) |

### Upload the registry update
From **pycode-extensions-registry.zip**: `extensions/git/manifest.json` (new) and `index.json` (updated). After you sign in, future extensions can be published from the Extension Creator in one click.

### Test checklist
- [ ] Create the OAuth App (above), then Git → Sign in to GitHub → the code appears, GitHub opens, and after Authorize Py Design Studio says "Signed in as Wolfman-OG"
- [ ] New Project → Source Control → Initialize Repository → files appear under Changes
- [ ] Type a message → Commit All → the panel is clean and the status bar shows ⎇ main
- [ ] Publish to GitHub… → a new private repo appears on github.com with your files
- [ ] Edit a file → double-click it in Source Control → the diff opens
- [ ] Commit & Push → the commit shows on GitHub
- [ ] Edit a file on github.com → Sync in Py Design Studio → the open file updates
- [ ] Status bar ⎇ → Create New Branch → switch back to main
- [ ] Git → Clone Repository → your repos are listed → clone one → it opens
- [ ] Extension Creator → fill in a test extension → Publish to GitHub → it appears in `pycode-extensions` (delete it there afterwards)

### Tested in the build environment
- **Real git** (2.43): init, stage, unstage, commit (Commit All), status with ahead/behind, diff view (Monaco shows the change), discard (the open file reloads), create and switch branch, push with upstream set automatically, clone, pull (the open editor updates with the pulled text), and the password helper giving git the token.
- **GitHub features** against a local server that answers like GitHub's API (GitHub isn't reachable from the build environment): device-code sign-in with the "pending" step, token storage (file fallback, since the build environment has no keychain), listing your repos in Clone, Publish to GitHub (repo created, first commit, push), extension publishing plus a version update, and sign-out.
- Phase 2 and 4 tests rerun.

### Not yet tested
- **Real github.com** sign-in, repo creation and publishing. This needs your OAuth App, so it's first in the checklist above.
- **The keychain on Linux Mint** (GNOME Keyring) and Windows Credential Manager.
- **The Windows password-helper script** (`pycode-askpass.cmd`).

### Known limitations
| Limitation | Planned fix |
|---|---|
| No merge-conflict editor. Conflicts are listed, then fixed in the editor or terminal | Later |
| No commit history / blame view | Later |
| Pull uses your git settings. If both sides have new commits, Py Design Studio explains the `git pull --rebase` / `--no-rebase` choice | — |
| SSH remotes use your own SSH keys (Py Design Studio's token is only used for HTTPS) | — |

---

## 12. Phase 6: Packager (local) ✅

### What was built
**Build → Package…** (Ctrl+Alt+P) turns the open project into installers in the project's `dist/` folder.

The dialog has two parts:
- **App details:** name, version, publisher, email, description, type (Desktop app or Console app, detected automatically) and icon. Py Design Studio's default icon is used if you don't pick one. These are saved in `.pycode/package.json`, so they're remembered and can be committed.
- **Installers to create**, each showing whether it can be made on this computer:
  - ✓ **Ready**
  - ⬇ **Needs a tool**, with an **Install** button that installs it as an extension
  - ☁ **Use Cloud Build (Phase 7)**
  - ✗ **Not available** for this language

| Installer | What users get |
|---|---|
| **Linux .deb** | Installs to `/opt/<name>`, a command `/usr/bin/<name>`, a menu entry with icon. Uninstall from the Software Manager or `sudo apt remove <name>`. Library dependencies are detected automatically (`ldd` + `dpkg -S`) |
| **Linux AppImage** | One file that runs on most Linux systems (make executable, double-click) |
| **Windows .exe** | A standard installer (NSIS): choose folder, Start-menu and desktop shortcuts, "Run now" at the end, and an uninstaller listed in Windows "Apps & features". **Built on Linux too** |

**What can be packaged where (building on Linux Mint):**

| Language | Linux .deb | AppImage | Windows .exe | How |
|---|---|---|---|---|
| Python | ✓ | ✓ | ☁ | PyInstaller in the project's `.venv` (created if needed). Users don't need Python |
| C / C++ | ✓ | ✓ | ✓ | Release build; Windows via the MinGW-w64 cross-compiler (static, no DLLs needed) |
| C++ with Qt | ✓ | ✓* | ☁ | CMake Release build. *The AppImage needs Qt on the target system |
| C# | ✓ | ✓ | ✓ | `dotnet publish` self-contained single file for linux-x64 and win-x64. Users don't need .NET |
| Java | ✓ | ✓ | ☁ | `jpackage` with a bundled Java runtime. Users don't need Java |
| JavaScript / TypeScript | ✓ | ✓ | ✓ | Bun compiles to one program for Linux and Windows (needs the Bun extension) |
| Electron apps | ✓ | ✓ | ☁ | electron-builder makes the .deb and AppImage |
| PHP | ✓ | ✗ | ✗ | Project files + launcher. The .deb depends on `php-cli`. Web apps start PHP's server and open the browser |
| Assembly | ✓ | ✓ | ✗ | The source is OS-specific; create the project on Windows for a Windows build |
| COBOL | ✓ | ✓ | ☁ | `cobc -O2`. GnuCOBOL's libraries are added as .deb dependencies |

On Windows, the Windows column works for every language (PyInstaller, jpackage and MinGW run natively), and the Linux columns become ☁.

- **New extensions (Tools):** NSIS (Windows installers), MinGW-w64 (Windows cross-compiler), appimagetool (AppImage builder, downloaded from the official AppImage project on GitHub into `~/.local/bin`). 33 extensions in total.
- After packaging, a summary lists the files and sizes, with an **Open Folder** button.
- Version is now **0.6.0**.

### Screenshot
![Package dialog](docs/screenshots/history/25_phase6_package_dialog.png)

### Upload the registry update
From **pycode-extensions-registry.zip**: `extensions/nsis`, `extensions/mingw-w64`, `extensions/appimagetool` (new) and `index.json` (updated).

### Test checklist
- [ ] New Project → C → Build → Package… → tick Linux .deb and Windows .exe → Create Packages
- [ ] Double-click the `.deb` in `dist/` → install → find the app in the Mint menu → it runs. Uninstall it from the Software Manager
- [ ] Copy the `-setup.exe` to a Windows PC → install → Start menu and desktop shortcuts work → uninstall from Apps & features
- [ ] New Project → Python → Desktop GUI App → Package → .deb → the installed app opens its window from the menu
- [ ] Package dialog → AppImage → Install (appimagetool) → Create → `chmod +x` the AppImage and run it
- [ ] Install the Bun extension → JavaScript project → Package for Linux and Windows

### Tested in the build environment
Ubuntu 24.04, real tools:
- **C:** `.deb` built, installed with `dpkg -i`, the command ran ("Hello from Hello C!"), menu entry and icon installed, removed cleanly. The Windows `.exe` installer was built with NSIS around a MinGW-built program (confirmed as Windows x64 executables).
- **Python:** PyInstaller `.deb` installed and ran.
- **Java:** jpackage `.deb` (bundled runtime) installed and ran.
- **JavaScript:** Bun `.deb` installed and ran. The Windows program and installer were built from Linux.
- **PHP web:** `.deb` with the `php-cli` dependency and a web-server launcher.
- **COBOL:** `.deb` with GnuCOBOL's libraries detected automatically, installed and ran.
- **AppImage:** folder (AppDir) built, and its launcher runs the app.
- **Regressions:** Phase 5 tests rerun.

### Not yet tested
- **The final AppImage step** (running `appimagetool`). My workspace's safety rules block running a program downloaded from the internet, so it wasn't run here. Everything before that step was tested.
- **The Windows installers on Windows:** install, shortcuts and uninstall (they were built on Linux but not run there).
- **C# packaging:** NuGet (needed for the runtime packs) is blocked from the build environment.
- **Electron packaging:** downloading Electron is blocked here.

### Known limitations
| Limitation | Planned fix |
|---|---|
| Windows packages for Python, Java, COBOL and Electron need Windows | Cloud Build on GitHub's Windows machines (Phase 7) |
| macOS packages | Cloud Build (Phase 7) |
| Installers aren't code-signed (Windows SmartScreen shows "More info → Run anyway") | Your decision for later (unsigned for now) |
| The icon isn't embedded inside the Windows .exe program itself (the installer, shortcuts and Apps list use it) | Later |
| Maven/Gradle packaging uses the project's plain .jar (dependencies must be shaded into it) | Later |

---

## 13. Phase 7: Cloud Build (GitHub Actions) ✅

### What was built
**Build → Cloud Build…** (Ctrl+Alt+C) has GitHub's machines build installers for the systems you can't build on yourself, **including macOS**.

1. **Choose the systems** (Windows, macOS, Linux) and check the app name, version and type. Each system shows whether this project can be built for it, and why not when it can't.
2. **Py Design Studio writes two things into your project:**
   - `.github/workflows/pycode-build.yml`, the GitHub Actions workflow (renamed `release.yml` in 1.0.0; see section 19)
   - `.pycode/ci/`, a copy of Py Design Studio's packager. GitHub's machines run the **same packaging code Py Design Studio uses on your computer**, so local and cloud builds behave the same.
3. Py Design Studio **commits and pushes** them, then **starts the build** on GitHub.
4. The **CLOUD BUILD** tab (bottom panel) shows **live progress**: each system's status (waiting, building, done, failed), the step it's on, and the time taken. The status bar shows ☁ Cloud Build: 1/2 done while it runs.
5. When it finishes, Py Design Studio **downloads the installers into `dist/cloud/<system>/`** and offers **Open Folder**.
6. If a system fails, the panel names it, and **the end of its log appears in the Output tab**, so you can see why without leaving Py Design Studio.

| System | GitHub machine | Installers |
|---|---|---|
| Windows | Windows Server (latest) | `.exe` installer (NSIS) |
| macOS | macOS on Apple Silicon | `.app` inside a `.dmg` (drag to Applications) |
| Linux | **Ubuntu 22.04**, so the `.deb` also installs on Linux Mint 21 and 22 | `.deb` + AppImage |

**What each language gets set up with on GitHub:** Python (always, it runs the packager), .NET 8 for C#, Temurin JDK 21 for Java, Bun or Node.js for JavaScript, Qt 6 (`install-qt-action` + MSVC on Windows) for C++ Qt apps, GnuCOBOL/NASM/php-cli on Linux.

**This fills the gaps from Phase 6:** Python, Java, C++ Qt and Electron for Windows, and **everything for macOS**. PHP and COBOL stay Linux-only, and assembly is built for the system its source was written for.

**Version tags make releases:** pushing a tag such as `v1.2.0` (for example from the terminal: `git tag v1.2.0 && git push --tags`) builds every system and attaches the installers to a **GitHub Release**. The version number comes from the tag.

**Other Cloud Build tab buttons:** Open on GitHub, Cancel Run, Download Installers (again), Refresh (shows the latest Cloud Build, also after restarting Py Design Studio).

**Packager additions (used locally too):**
- **macOS:** PyInstaller `.app`, clang, `dotnet publish -r osx-arm64`, jpackage `.app`, Bun `darwin-arm64`, Electron `--mac dmg`, and a `.app` + `.dmg` builder (`hdiutil`) with the icon converted to `.icns`
- **Qt apps:** `windeployqt` (Windows) and `macdeployqt` (macOS) bundle the Qt libraries
- **Electron:** Windows (`--win nsis`) and macOS (`--mac dmg`) on their own machines

Version is now **0.7.0**.

### Requirements
- The project is on GitHub (Git → Publish to GitHub…) and you're signed in (Phase 5). Your sign-in includes the **workflow** permission that pushing workflow files needs.
- Cloud Build starts from the repository's **default branch** (usually `main`).
- GitHub Actions is **free for public repositories**. Private repositories get a monthly allowance of free minutes, and macOS minutes use it up faster.

### macOS apps are unsigned (your earlier decision)
The first time someone opens your app on a Mac: **right-click the app → Open → Open**, or **System Settings → Privacy & Security → Open Anyway**. After that it opens normally.

### Screenshots
| Screen | File |
|---|---|
| Cloud Build dialog | ![Dialog](docs/screenshots/history/26_phase7_cloud_build_dialog.png) |
| Live progress in the CLOUD BUILD tab | ![Running](docs/screenshots/history/27_phase7_cloud_build_running.png) |
| Finished and downloaded | ![Done](docs/screenshots/history/28_phase7_cloud_build_done.png) |

### Test checklist
- [ ] Publish a test project to GitHub (Git → Publish to GitHub…)
- [ ] Build → Cloud Build… → tick Windows and macOS → Start Cloud Build
- [ ] The CLOUD BUILD tab shows both systems building (also visible on github.com → your repo → Actions)
- [ ] After about 5–10 minutes, `dist/cloud/windows/…-setup.exe` and `dist/cloud/macos/….dmg` are downloaded
- [ ] Try the `.exe` on a Windows PC and the `.dmg` on a Mac (right-click → Open the first time)
- [ ] Push a tag (`git tag v1.0.1 && git push --tags`) → a GitHub Release appears with the installers attached

### Tested in the build environment
- **Workflows** generated for 12 language/template combinations and checked as valid GitHub Actions YAML: the right jobs, setup steps, formats and release job; PHP, COBOL and assembly correctly limited.
- **The copied packager run on its own**, the way GitHub's machines run it: it built a `.deb` and a Windows installer, took the version from a `v2.3.4` tag, and grouped its output for GitHub's log viewer.
- **macOS `.app` layout:** Info.plist, launcher for desktop and console apps, and the `.dmg` steps.
- **The full Cloud Build flow in Py Design Studio** against a local stand-in for GitHub's Actions API (GitHub isn't reachable from the build environment): commit and push of the workflow (checked on the remote), start on `main`, live progress, downloading both installers through GitHub's redirect without sending your token to the storage server, and a failing run showing its log in Output.
- **Regressions:** Phase 5 and 6 tests rerun.

### Not yet tested
- **A real run on GitHub's machines.** This is first in the checklist above. The first real run is the true test of the Windows/macOS toolchain steps (Qt on Windows with MSVC is the most complex).
- **Opening the `.dmg` on a Mac.**

### Fixed during this phase
- **Remote address with rewrite rules:** Py Design Studio now reads the remote address exactly as configured. Before, a git `insteadOf` rewrite rule could make a GitHub project look like it wasn't on GitHub.
- **Status bar overlap:** temporary status messages were drawn on top of the branch, progress and Cloud Build indicators. Those indicators now sit in the permanent part of the status bar.

### Known limitations
| Limitation | Planned fix |
|---|---|
| Unsigned installers (SmartScreen / Gatekeeper warnings) | Signing can be added later if you decide to |
| macOS builds are Apple Silicon only (Intel Macs run them through Rosetta 2) | Universal/Intel builds if needed |
| Cloud Build only starts from the default branch (GitHub's rule for manually started workflows) | — |

---

## 14. Phase 8: Smart completion + debugging ✅

### What was built
**1. Language servers (LSP), the "smart" part of the editor.** When you open a file, Py Design Studio starts the matching language server in the background and connects it to the editor. You get:

| Feature | How to use it |
|---|---|
| Completion as you type (real names from your code and libraries) | Just type; **Ctrl+Space** to ask. Follows **Preferences → Auto Code Completion** |
| Error underlines **while you type** (no need to build first) | Hover the squiggle to read it |
| Hover documentation | Rest the mouse on a name |
| Signature help (parameter hints) | Type `(` after a function name |
| Go to Definition | **F12** or Ctrl+click. Opens the other file if the definition is elsewhere |
| Find All References | **Shift+F12**. The full list (all files, clickable) also goes to the Output tab |
| Rename Symbol | **F2**. Renames in every file, including files that aren't open |
| Format Document | **Shift+Alt+F** |

**2. Debugging (DAP).**
- **Breakpoints:** click in the margin left of a line number (a red dot appears), or press **F9** on a line. Breakpoints stay put when you edit lines above them and are remembered while Py Design Studio is open.
- **F5 is smart:** with no breakpoints in the project it **runs** the program (as before); with breakpoints it **starts debugging**; while paused it **continues**. **Ctrl+F5** always just runs.
- **Stepping:** **F10** step over, **F11** step into, **Shift+F11** step out, **Shift+F5** stop. Compiled languages are built first, with debug information.
- **RUN AND DEBUG** sidebar (new ▶ icon on the left, or **Ctrl+Shift+D**): toolbar (continue, pause, step over/into/out, restart, stop), **Variables** (expand lists, objects and structs), **Watch** (type an expression, Enter; double-click to remove), **Call Stack** (click a frame to jump there and see its variables), **Breakpoints** (double-click to jump; Remove All).
- The paused line is highlighted with a yellow arrow.
- **DEBUG CONSOLE** tab: the program's output while debugging, and an input line to evaluate any expression while paused.

**3. Run configuration:** **Build → Run Configuration…** sets program **arguments**, the **working folder** and **environment variables**. Used by both Run and Debug, saved in the project as `.pycode/launch.json` (shareable through Git).

**4. New Tools extensions (registry now has 43).** Installing a language now **also installs its language server and debugger** automatically (a new `recommends` list in the language's manifest; can be turned off with the `extensions.install_recommended` setting).

| Extension | For | What it installs |
|---|---|---|
| Python Language Server & Debugger | Python | python-lsp-server, pyflakes, autopep8 and debugpy, in Py Design Studio's own tools folder (your projects stay untouched) |
| C / C++ Language Server (clangd) | C, C++ | clangd (apt / winget LLVM / Xcode tools) |
| GDB Debugger | C, C++, COBOL, Assembly | gdb 14+ with its built-in debug adapter (Mint 22 has gdb 15) |
| C# Language Server | C# | csharp-ls (.NET global tool) |
| C# Debugger (netcoredbg) | C# | netcoredbg, unpacked into the tools folder |
| Java Language Server (Eclipse JDT LS) | Java | jdtls (needs JDK 21+ to run) |
| PHP Language Server (Phpactor) | PHP | phpactor.phar |
| Go Language Server (gopls) | Go | gopls |
| JavaScript / TypeScript Language Server | JS, TS | typescript-language-server |
| Rust Language Server (rust-analyzer) | Rust | rust-analyzer via rustup |

Language extensions moved to version **1.1.0** (they list their recommended tools). Extensions that already installed show the update.

**Other changes:** CMake builds export `compile_commands.json` (clangd understands CMake projects); COBOL is compiled with `-g` so it can be debugged; manifests can use `{tools}` for Py Design Studio's tools folder and gain a `provides` section (`lsp` / `debug`). Version is now **0.8.0**.

### Upload the registry update
Upload the contents of `pycode-extensions-registry.zip` to your `Wolfman-OG/pycode-extensions` repo (10 new folders under `extensions/`, updated language manifests, `index.json`, `tools/manifest.py`), same as before.

### Screenshots
| Screen | File |
|---|---|
| Python completion from the language server | ![Completion](docs/screenshots/history/29_phase8_completion.png) |
| Hover documentation (from another file's docstring) | ![Hover](docs/screenshots/history/30_phase8_hover.png) |
| Python paused at a breakpoint: variables, watch, call stack | ![Python debug](docs/screenshots/history/31_phase8_python_debug.png) |
| C completion from clangd | ![clangd](docs/screenshots/history/32_phase8_clangd.png) |
| C paused in gdb | ![gdb](docs/screenshots/history/33_phase8_gdb_debug.png) |
| Run Configuration | ![Run configuration](docs/screenshots/history/34_phase8_run_config.png) |

### Test checklist
- [ ] Extensions → install (or update) **Python** → "Python Language Server & Debugger" installs with it
- [ ] Open a `.py` file: type a few letters of a function name → suggestions appear; a misspelled name gets a squiggle without building
- [ ] Hover a function → its documentation; F12 → jumps to it; F2 → rename, check other files changed
- [ ] Click the margin on a line → red dot → **F5** → stops there, Variables shows values; F10 steps; F5 continues
- [ ] Same with a C file (install **C / C++**: clangd and GDB come with it)
- [ ] Build → Run Configuration… → add an argument → Ctrl+F5 → the program receives it

### Tested in the build environment
- **Real installs** through the Extensions system: Python + C/C++ brought in the language server and debugger extensions automatically (Python tools installed with pip into the tools folder).
- **Python (pylsp):** error underlines while typing, completion in Monaco's suggestion list, hover with docs from another file, go to definition in the same file and across files, rename across an open and a closed file, find references, formatting.
- **Python debugging (debugpy):** breakpoints, stopping in a function, local variables, watch expression, stepping, continue, evaluating in the Debug Console, removing breakpoints while running, program output and exit code.
- **C (clangd + gdb 15):** error underlines while typing, completion, breakpoint inside a function, arguments and locals, watch, call stack, step out, output.
- **Run configuration** saved and loaded.
- **Regressions:** Phase 2–7 tests rerun and pass.

### Not yet tested
- **csharp-ls, netcoredbg, jdtls, Phpactor, gopls, typescript-language-server, rust-analyzer** (the build environment can't reach NuGet and the other download sites these need). Their setup follows the same path as the tested servers.
- **Windows and macOS** paths for the language servers and debuggers.

### Fixed during this phase
- Language server processes no longer print an error when Py Design Studio closes while a server is shutting down.

### Known limitations
| Limitation | Planned fix |
|---|---|
| Debugging for Java and JavaScript isn't included yet (Run still works) | java-debug and Node's inspector, in a later update |
| Assembly and COBOL have debugging (gdb) but no language server | Add asm-lsp / a COBOL server if a good open-source one is available |
| Breakpoints are kept while Py Design Studio is open, not after restarting | Save them with the session |
| macOS C/C++ debugging uses gdb, which needs extra setup on Macs | lldb-dap support |
| Conditional breakpoints and "break on exceptions" aren't in the UI yet | Later update |

---

## 15. Phase 9: MCP server for AI tools ✅

### What was built
Py Design Studio now has its own **MCP server** (Model Context Protocol), so **Claude Desktop, Claude Code and local AI tools** can work inside Py Design Studio: read your project, make changes, build, run, debug, commit and package, with you approving what matters.

**1. Turning it on: AI → Connect AI Tools…** (also in Help, and the 🤖 MCP button in the status bar)
- **Turn on the MCP server.** It's off until you turn it on. AI tools can only connect while Py Design Studio is open.
- **Claude Desktop:** one click on **Add Py Design Studio to Claude Desktop** writes the entry into Claude Desktop's settings (a backup of the old file is kept as `.bak`, and other servers there are left alone). Restart Claude Desktop.
- **Claude Code:** a ready-made `claude mcp add pycode --scope user -- …` command with **Copy** and **Run in Py Design Studio's Terminal**.
- **Other AI tools** (local-model apps, editors, agents): a copy-ready `mcpServers` JSON block for tools that start a command, plus the **address and token** for tools that connect over HTTP. **New Token** disconnects tools using the old one.

**2. What AI tools can do: 31 tools**

| Group | Tools | Asks you? |
|---|---|---|
| Look | get_project_info, list_files, read_file (includes unsaved editor changes), search_files, get_problems, get_output, get_editor_state, git_status, git_diff, list_extensions, code_navigation (definition, references, hover from the language servers), debug_state, cloud_build_status, open_file | Never |
| Change files | write_file, edit_file (exact text replacement), create_folder, git_commit | Yes¹ |
| Delete | delete_file (to the trash, so it can be restored) | Yes¹ |
| Build & run | build, run_program (captures output; stdin; timeout), debug_start (with breakpoints), debug_control, debug_evaluate, install_extensions, package | Yes¹ |
| Shell | run_command | Yes, even in Trusted mode¹ |
| Publish | git_push, cloud_build | **Every time** |
| Other folders | open_project, create_project | **Every time** |

¹ Unless you chose **Always Allow** for that kind of action in this project, or Trusted mode (below).

**3. Approval prompt.** When an AI tool wants to change something, Py Design Studio comes to the front and shows **who** is asking, **what**, and for file changes **the exact diff**. Buttons: **Allow**, **Always Allow … in This Project**, **Deny**. A denied request tells the AI not to retry and to ask you instead. Unanswered prompts are denied after 5 minutes.

**4. Access levels** (Connect AI Tools…, or Preferences → AI & MCP):
- **Read only:** AI tools can look but not change anything.
- **Ask me** (default): changes, builds and runs need your OK.
- **Trusted:** file changes, builds and runs happen without asking. Shell commands, pushing to GitHub and opening other folders still ask.

**5. Safety built in**
- The server listens on **127.0.0.1 only** (not reachable from other computers), requires a **secret token**, and rejects web-page origins (protection against DNS rebinding).
- AI tools can only use files **inside the open project** (plus folders you add in Preferences). `..`, absolute paths and symbolic links that lead outside are refused. Files inside `.git` can't be changed.
- "Always Allow" choices are stored in **your Py Design Studio settings**, not in the project, so a downloaded project can't approve itself.
- Connection details live in `mcp.json` in Py Design Studio's settings folder, readable only by you.

**6. AI ACTIVITY tab** (bottom panel): every request, with time, which AI tool, the action, details, result (ok / denied / error) and duration. Double-click a row for the full arguments and result.

**7. Preferences → AI & MCP** (replaces the placeholder page): server on/off, access level, "open files the AI changes in the editor" (on by default, so you can watch), extra allowed folders, Forget All "Always Allow" Choices, and the port (automatic by default).

**How it connects:** Py Design Studio runs an MCP **Streamable HTTP** endpoint. Tools that start a command (Claude Desktop, Claude Code) run `run.py --mcp-bridge`, a small bridge that relays to the running Py Design Studio. If Py Design Studio isn't open, the bridge starts it. If Py Design Studio restarts, the bridge reconnects by itself. Supported protocol versions: 2024-11-05 to 2025-11-25. Newer clients that first try the 2026-07-28 revision fall back automatically.

**Other changes:** `run.py --package-cli` runs the command-line packager (used by the package tool). Version is now **0.9.0**.

### Screenshots
| Screen | File |
|---|---|
| Approval prompt with the diff | ![Approval](docs/screenshots/history/35_phase9_approval.png) |
| AI ACTIVITY tab | ![Activity](docs/screenshots/history/36_phase9_ai_activity.png) |
| Connect AI Tools | ![Connect](docs/screenshots/history/37_phase9_connect_ai_tools.png) |
| Preferences → AI & MCP | ![Preferences](docs/screenshots/history/38_phase9_ai_preferences.png) |

### Test checklist
- [ ] AI → Connect AI Tools… → tick **Turn on the MCP server**; the status bar shows 🤖 MCP
- [ ] **Claude Code:** click Copy (or Run in Py Design Studio's Terminal), then in a terminal in a project folder run `claude` and type `/mcp`: pycode is connected. Ask: *"Using Py Design Studio, list the files in my project and explain main.py"*
- [ ] Ask Claude to change something: Py Design Studio shows the approval prompt with the diff → Allow → the file opens with the change
- [ ] Ask it to build and run the project: the output comes back to Claude; the AI ACTIVITY tab lists every step
- [ ] Deny a request: Claude says it was denied and asks you what to do
- [ ] **Claude Desktop** (if installed): Add Py Design Studio to Claude Desktop → restart it → Py Design Studio's tools appear

### Tested in the build environment
- **With the official MCP Python SDK (2.4) as the client**, through the stdio bridge and directly over HTTP: protocol negotiation (fell back from 2026-07-28 to 2025-11-25), the tool list, and real calls covering reading, searching, paths outside the project refused, writing and editing with diffs, `.git` protected, running with input and with a timeout, a denied command, read-only mode, Always Allow, Git status/commit/diff, deleting to the trash, installing the Python extension (which brought the language server along), go to definition across files and hover, debugging (breakpoint, evaluate, step, stop), creating a C project, building it, running it, packaging a `.deb`, and a failing build with its error.
- **Reconnecting:** Py Design Studio changed its token mid-session and the bridge reconnected without the client noticing. Wrong token: refused. Py Design Studio closed: the bridge returns a clear error.
- **Claude Desktop settings:** a new file is created, and an existing one keeps its other servers and settings (with a backup).
- **Claude Code:** `claude mcp add` accepted the command Py Design Studio generates. Its health check was skipped because it needs a trusted folder and a signed-in account.
- **Regressions:** Phase 2–8 tests rerun and pass.

### Not yet tested
- **A conversation with Claude Desktop or Claude Code.** It's in the checklist above; it needs your signed-in Claude account.
- **Windows and macOS** paths (Claude Desktop settings location, the bridge starting Py Design Studio).

### Known limitations
| Limitation | Planned fix |
|---|---|
| Claude Desktop has no official Linux version; on Linux Mint use Claude Code (or a community build of Claude Desktop) | — |
| The bridge runs Py Design Studio from its source folder (`run.py`). Moving the folder means clicking Add/Copy again | Phase 11's installer gives Py Design Studio a fixed location (`pycode --mcp-bridge`) |
| The newest MCP revision (2026-07-28, stateless) isn't spoken natively; clients fall back to 2025-11-25 | Add when clients require it |
| No MCP "resources" or "prompts" yet, only tools | Later, if useful |
| run_program can't drive programs that wait for more input interactively (input is sent once at start) | — |

---

## 16. Phase 10: AI line completion, AI chat and custom app icon ✅

### What was built
**1. AI line completion (grey "ghost text").** As you type, Py Design Studio asks your chosen AI model for the rest of the line, or a few lines, and shows it in grey. **Tab** accepts, **Esc** dismisses, **Alt+\\** asks right away, and you can keep typing to ignore it.
- Turn it on: **Preferences → Code Completion → AI line completion**, or **AI → AI Line Completion**. Off by default.
- Pick a provider and model there, and how long to wait after typing (default 400 ms).
- Suggestions only appear when the cursor is at the end of the code on a line, so they don't get in the way mid-line.
- Brackets typed automatically (e.g. `def add(|)`) are handled, so accepting doesn't leave a stray `)`.
- With Ollama, code models use fill-in-the-middle (they see the code before **and** after the cursor). Models without it fall back to a normal prompt automatically.
- ✨ AI… in the status bar while a suggestion is on its way. Problems (no model chosen, missing key, Ollama not running) show in the status bar.

**2. AI CHAT panel** (new speech-bubble icon on the left, **Ctrl+Alt+I**, or AI → AI Chat)
- Ask about your code. **Current file** (on by default) sends the open file and any selected lines. The file is only sent again when it changes.
- **Py Design Studio tools** (on by default): the AI can read and search files, make changes, build, run, debug and use Git, with **the same tools, approval prompts (with diffs) and access levels as the MCP server** (Phase 9). Each step shows in the chat (✔ ok, ✖ error, 🚫 denied) and in the AI ACTIVITY tab as "AI Chat".
- Answers stream in as they're written. Code blocks get **Insert at cursor** and **Copy** links. **Stop** interrupts, and **New Chat** starts over.
- Starter suggestions on an empty chat, plus **AI menu** shortcuts: Explain This File, Explain Selection, **Fix Problems in This File** (sends the Problems list).

**3. Providers: your choice (local or cloud)**, set separately for chat and for line completion

| Provider | What you need | Notes |
|---|---|---|
| **Ollama** (local) | Install from ollama.com, then e.g. `ollama pull qwen2.5-coder:7b` | Runs on your computer, works offline, nothing leaves your PC |
| **Anthropic (Claude)** | An API key from console.anthropic.com | Suggested: Claude Sonnet 5.5 for chat, Claude Haiku 5.5 for line completion |
| **OpenAI-compatible** | Address + key | OpenAI, OpenRouter, Groq, and local servers like LM Studio (`http://localhost:1234/v1`, no key) |

**Preferences → AI Models** (new page): chat provider and model (with **Refresh List** to fetch the models available), the Ollama and OpenAI-compatible addresses, and **API keys** (Set Key… / Remove). Keys are stored in the **system keychain** (or a private file if there's none), never in settings.json.

**4. Custom app icon** (your request): **Preferences → Appearance → App icon**: **Choose Image…** / **Reset to Default**, with a preview.
- PNG, JPG, SVG, ICO, BMP, WebP or GIF. Non-square images use the centred square; at least 64×64 pixels (256×256 or more looks best).
- Applied straight away to the window, taskbar/dock and About box.
- Saved in Py Design Studio's settings folder (`app_icon/`) in every size the installers need (16–512 px PNGs and a Windows `.ico`), so moving or deleting your original doesn't matter.
- **App-menu launchers and shortcuts** follow your icon once Py Design Studio is installed with its installer (Phase 11). On Linux the hook is already there: an existing `pycode*.desktop` launcher is updated automatically.
- Py Design Studio now also shows its own icon in the window and taskbar by default (it had none before).

Version is now **0.10.0**.

### Screenshots
| Screen | File |
|---|---|
| Ghost text: Tab to accept | ![Ghost text](docs/screenshots/history/39_phase10_ghost_text.png) |
| AI CHAT, empty with starters | ![Chat start](docs/screenshots/history/40_phase10_chat_start.png) |
| AI CHAT using a Py Design Studio tool | ![Chat tools](docs/screenshots/history/41_phase10_chat_tools.png) |
| Preferences → Appearance → App icon | ![App icon](docs/screenshots/history/42_phase10_app_icon.png) |
| Preferences → AI Models | ![AI models](docs/screenshots/history/43_phase10_ai_models.png) |
| Preferences → Code Completion (AI) | ![Completion settings](docs/screenshots/history/44_phase10_ai_completion_prefs.png) |

### Test checklist
- [ ] **Local:** install Ollama, `ollama pull qwen2.5-coder:1.5b` (completion) and `ollama pull qwen2.5-coder:7b` (chat)
- [ ] Preferences → AI Models → Ollama → Refresh List → pick the 7b model for chat
- [ ] Preferences → Code Completion → tick AI line completion → pick the 1.5b model → type `def add(` in a .py file → grey text appears → Tab
- [ ] Ctrl+Alt+I → "Explain the current file" → the answer streams in
- [ ] Ask "add a function that reverses a string to main.py and run it": approve the edit → it runs and reports the output
- [ ] **Cloud** (optional): Set Key… for Anthropic → choose Claude for chat → ask a question
- [ ] Preferences → Appearance → Choose Image… → the window and taskbar icon change; Reset to Default restores it

### Tested in the build environment
- **Against stand-ins for all three APIs** (Ollama, Anthropic Messages, OpenAI Chat Completions) with streaming and tool calls in each API's real format: ghost text appeared from real keystrokes for every provider and Tab inserted it correctly (bracket handling included); the Ollama fill-in-the-middle fallback; chat with the current file sent (and not re-sent when unchanged); a tool round (read_file) in each format; Insert at cursor; an edit through the chat with the approval prompt; a denied edit; AI ACTIVITY rows; missing key, wrong key (401) and Ollama-not-running messages; model lists for each provider; keys kept out of settings.json.
- **App icon:** a non-square PNG (cropped, all sizes and the .ico created, window icon updated, a Linux launcher updated), an SVG, a too-small image and a non-image file refused, and reset.
- **Regressions:** Phase 2–9 tests rerun and pass.

### Not yet tested
- **Real models:** Ollama, the Anthropic API and OpenAI aren't reachable from the build environment. The first real run is the checklist above.
- The custom icon on **Windows and macOS** taskbars (Qt handles both the same way).

### Known limitations
| Limitation | Planned fix |
|---|---|
| Shortcuts/app-menu launchers keep the old icon until Py Design Studio is installed with its installer | Phase 11 |
| On Linux Wayland desktops, the taskbar icon comes from the launcher, so it changes after Phase 11 | Phase 11 |
| Chat history isn't kept after closing Py Design Studio | Save chats per project, if wanted |
| No images in chat (e.g. pasting a screenshot) | Later, if wanted |
| Line completion uses one suggestion at a time (no "next suggestion" cycling) | — |

---

## 17. Phase 11: Py Design Studio installers, auto-update and User Guide ✅

### What was built
**1. Py Design Studio's own installers.** Python, PySide6 (Qt WebEngine included) and the editor are bundled, so nothing else needs installing. Languages still come as extensions on first launch.

| System | Installer | Installs to | Notes |
|---|---|---|---|
| **Linux Mint / Ubuntu** | `pycode_<version>_amd64.deb` (~166 MB) | `/opt/pycode`, command `pycode`, menu entry under Programming | Depends on the usual desktop libraries (resolved by apt); recommends git and python3-venv |
| **Any Linux** | `Py_Design_Studio-<version>-x86_64.AppImage` | Wherever you put it | Offers to add itself to your app menu on first start |
| **Windows** | `Py_Design_Studio-<version>-setup.exe` | `%LOCALAPPDATA%\Programs\Py Design Studio` | **Per-user install: no admin prompt**, Start menu + desktop shortcuts, listed in Apps & features |
| **macOS** | `Py_Design_Studio-<version>.dmg` | Drag to Applications | Unsigned: right-click → Open the first time |

- **How they're built:** `packaging/pycode.spec` (PyInstaller) bundles Py Design Studio, then **Py Design Studio's own packager** (the one from Phases 6–7) makes the .deb, AppImage, NSIS installer and .dmg. `python packaging/build.py` builds for the computer it runs on. Unused parts of Qt (Qt Quick 3D, QML, Qt's translations) are left out, saving about 100 MB.
- **Releases:** `.github/workflows/release.yml` builds all four on GitHub's Linux (Ubuntu 22.04, so the .deb works on Mint 21 and 22), Windows and macOS machines whenever you push a `v*` tag, then publishes a **GitHub Release** with all installers and `SHA256SUMS.txt`.
- **The installed command:** `pycode`, `pycode <folder>`, `pycode <file>`, `pycode --version`. AI tools use `pycode --mcp-bridge` (on Windows `pycode-cli.exe`, a console twin, because Windows only gives console programs reliable input/output).

**2. Auto-update**
- Checks **GitHub Releases** once a day (Preferences → Extensions → **Py Design Studio updates**, on by default) and with **Help → Check for Updates…**.
- When a new version is out, a bar says so. **What's New** shows the release notes with **Download and Install**, **Skip This Version** and **Later**.
- The download is checked against the release's **SHA256SUMS.txt**: a mismatch is refused. Then it installs the way Py Design Studio was installed: .deb through apt (password prompt) then restart · AppImage file replaced then restart · Windows installer started (Py Design Studio closes) · macOS disk image opened.
- Running from source: it opens the release page instead.

**3. Custom app icon everywhere** (finishes the Phase 10 request)
- **Linux:** a per-user copy of Py Design Studio's launcher with your icon (`~/.local/share/applications/pycode.desktop`). Reset removes it, so the system launcher returns. The AppImage's own launcher swaps its icon. `StartupWMClass` + the app's desktop name make taskbars (Wayland too) use it.
- **Windows:** the Start menu and desktop shortcuts get your icon (possible because the install is per-user).
- **macOS:** the app bundle's icon in Finder and the Dock.
- Launchers are only touched when the icon changes.

**4. Built-in User Guide (your request)**
- **Help → User Guide (F1):** 14 task-based pages with screenshots: Getting started, Editing code, Extensions, Building and running, Debugging, Smart editing, Git and GitHub, Packaging, Cloud Build, AI chat and completion, AI tools and permissions, Preferences, Installing and updating, Troubleshooting.
- **Search** across all pages: results show the page and section; clicking one opens it with the word highlighted. Links between pages, and ◀ Back.
- **Help → Keyboard Shortcuts:** built from Py Design Studio's menus (so it's always current), plus the editor's and terminal's own keys.
- **"?" buttons** open the matching page from the Extensions, Source Control, Run and Debug, AI Chat and AI Activity panels, and **Help** buttons in the Package, Cloud Build, Run Configuration, Connect AI Tools and Preferences dialogs.
- The pages live in `docs/user-guide/` as Markdown, so later phases add their own pages.
- The **Command Palette** moved from F1 to **Ctrl+Shift+P** (VS Code's other shortcut for it), so F1 opens the guide as in most apps.

Version is now **0.11.0**.

### Publishing your first release
1. **Put Py Design Studio on GitHub** (once): in Py Design Studio, open the Py Design Studio folder → Source Control → **Publish to GitHub…** → name it **Py Design Studio** (public, so updates can be checked without signing in). Your sign-in already has the permission to push workflow files.
2. In Py Design Studio's terminal: `git tag v0.11.0 && git push origin v0.11.0`
3. Watch it on GitHub → **Actions** (about 15–20 minutes). The release appears under **Releases** with the .deb, AppImage, setup.exe, .dmg and SHA256SUMS.txt.
4. If your repository has a different name, change `updates.repo` in settings.json (default `Wolfman-OG/Py-Design-Studio`).

### Screenshots
| Screen | File |
|---|---|
| User Guide | ![User Guide](docs/screenshots/history/45_phase11_user_guide.png) |
| Searching the guide | ![Search](docs/screenshots/history/46_phase11_user_guide_search.png) |
| Keyboard Shortcuts | ![Shortcuts](docs/screenshots/history/47_phase11_keyboard_shortcuts.png) |
| Update available | ![Update](docs/screenshots/history/48_phase11_update_dialog.png) |
| Preferences → Py Design Studio updates | ![Updates setting](docs/screenshots/history/49_phase11_prefs_updates.png) |

### Test checklist
- [ ] Install `pycode_0.11.0_amd64.deb` (double-click) → Py Design Studio in the menu under Programming → it opens
- [ ] F1 → the User Guide; search "breakpoint"; Help → Keyboard Shortcuts
- [ ] "?" in the Run and Debug panel opens Debugging
- [ ] Preferences → Appearance → choose an image → the menu entry's icon changes (log out/in if the menu caches icons) → Reset to Default
- [ ] Publish Py Design Studio to GitHub and push the tag `v0.11.0` → Actions builds all four installers → a Release appears
- [ ] Later, with v0.11.1 or newer released: Help → Check for Updates… → Download and Install

### Tested in the build environment
- **Built the real .deb here** (PyInstaller + Py Design Studio's packager, 2–3 minutes), **installed it with apt** (dependencies resolved), and started the installed app: the full Monaco editor, 43 extensions and the User Guide loaded.
- **Drove the installed app over MCP** with the official SDK: the bridge started Py Design Studio by itself; writing a file, running Python with keyboard input, building, and packaging a C project as a .deb through the bundled packager all worked. Repeated after trimming Qt.
- **User Guide:** all 14 pages, every link and image checked, search, anchors, Back, Keyboard Shortcuts, "?" buttons.
- **Updater** against a stand-in for GitHub: update found (bar, dialog), skipped version, "latest", "no releases yet", download through a redirect with the checksum verified, a wrong checksum refused, running from source.
- **Launcher icon** with the installed .deb's real menu entry: per-user override with your icon, reset, AppImage launcher and its icon.
- **Regressions:** Phase 2–10 tests rerun and pass.

### Not yet tested
- **The GitHub Actions release run** (needs your repository) and the **Windows, macOS and AppImage installers** it builds.
- **Updating a real installed copy**, which needs two published releases.
- The Windows/macOS launcher icon changes (PowerShell / Finder).

### Known limitations
| Limitation | Planned fix |
|---|---|
| Installers are unsigned (Windows SmartScreen and macOS Gatekeeper warn the first time) | Your decision for later |
| The .deb is ~166 MB (Qt WebEngine is most of it) | — |
| The local .deb needs the glibc of the computer that built it; the Actions build (Ubuntu 22.04) works on Mint 21 and 22 | — |
| Updating a .deb asks for your password (apt) | — |
| Linux ARM and Windows ARM installers | Later, if wanted |

---

## 18. Phase 12: Visual designer integration ✅

### What was built
**1. "Desktop GUI App — visual designer" projects** (File → New Project → Template). Each has a form and the code that uses it, with a working example (a text field, a **Say Hello** button and a Quit menu item):

| Language | Toolkit | Files | How the form gets into the program |
|---|---|---|---|
| Python | Qt (PySide6) | `main.py`, `mainwindow.ui`, `requirements.txt` | Loaded at start-up with `QUiLoader`, so a saved form shows on the next Run with no build step |
| C++ | Qt 6 | `CMakeLists.txt`, `main.cpp`, `mainwindow.h/.cpp/.ui` | CMake's `AUTOUIC` turns the form into code during the build |
| Java | JavaFX | `Main.java`, `MainController.java`, `main.fxml` | Loaded with `FXMLLoader`; the form is copied next to the classes |
| C# | Avalonia | `.csproj`, `Program.cs`, `App.axaml(.cs)`, `MainWindow.axaml(.cs)` | Compiled with the project |

**2. Designers as extensions (Tools / Frameworks):**

| Extension | What it is | How it installs |
|---|---|---|
| **Qt Designer** | Qt's drag-and-drop designer for `.ui` (Python and C++) | PySide6 in Py Design Studio's tools folder (`pyside6-designer`): no admin, same on all three systems |
| **Scene Builder (JavaFX)** | Gluon's designer for `.fxml` | Linux: Flathub (`com.gluonhq.SceneBuilder`, for your user); Windows: winget `Gluon.SceneBuilder`; macOS: Homebrew cask |
| **JavaFX** | OpenJFX for Java builds | Linux: `openjfx` (apt/dnf); Windows/macOS: the OpenJFX 21 SDK in the tools folder |

They're offered automatically when a project has `.ui` or `.fxml` files. Qt Designer is also in the "Desktop / Systems" quick pick. The registry has **46 extensions**.

**3. Opening forms:** **double-click** a `.ui` or `.fxml` in the Explorer to open it in its designer. Py Design Studio watches the file: when the designer saves, an open text tab reloads and the status bar says so. Right-click a form for **Open in Designer / Open as Text / Connect Widgets to Code…** (also in the **Edit** menu). If the designer isn't installed, Py Design Studio offers it and opens the form as text meanwhile. **Preferences → Editor → Open form files** switches double-click to "as text". `.ui`, `.fxml`, `.axaml` and `.qrc` get XML colouring.

**4. Connect Widgets to Code…** lists each named widget and its events (Qt signals such as clicked / toggled / textChanged / valueChanged / triggered; JavaFX onAction; Avalonia Click / TextChanged / IsCheckedChanged / SelectionChanged). Already-connected events show ticked and greyed. Tick more, then **Add Handlers**: Py Design Studio writes the code and opens it at the first new handler.

| Toolkit | Code written |
|---|---|
| Python + Qt | `self.ui.<widget>.<signal>.connect(self.on_<widget>_<signal>)` + the method (with the signal's parameters) |
| C++ + Qt | `void on_<widget>_<signal>(…);` in `private slots:` + the definition (auto-connected by `setupUi`), needed `#include`s, `Q_UNUSED` for unused parameters |
| JavaFX | `onAction="#on<Widget>Action"` in the .fxml + `@FXML private void …(ActionEvent event)` in the controller, imports added |
| Avalonia | `<Event>="On<Widget><Event>"` in the .axaml + the handler in the code-behind with the right event-args type and `using` |

The starter projects mark where new code goes (e.g. `# --- Py Design Studio: handlers ---`). For code without the markers, Java and C# handlers go before the class's closing brace; Python and C++ need the markers, and Py Design Studio explains this instead of guessing.

**5. Build, run and package:**
- **Python:** Build checks every `.ui` file; a broken form appears in Problems with its line number. Packaging bundles `.ui`, `.qss` and `.qrc` files (PyInstaller `--add-data`).
- **Java:** JavaFX is added to javac/java automatically (`--module-path … --add-modules javafx.controls,javafx.fxml`) when sources import `javafx`, and `.fxml`, `.css` and image files are copied next to the classes. If JavaFX is missing, Py Design Studio offers the extension. Packaging puts the forms in the .jar; JavaFX apps package as a Linux .deb that depends on `openjfx`.
- Build steps can now be quick built-in actions (copying forms, checking forms) besides external commands.

**6. User Guide:** new page **Designing windows** (15 pages in total).

Version is now **0.12.0**.

### Upload the registry update
From **pycode-extensions-registry.zip**: `extensions/qt-designer`, `extensions/scene-builder`, `extensions/javafx` (new), `quick_picks.json`, `index.json` and `tools/manifest.py` (updated).

### Screenshots
| Screen | File |
|---|---|
| New Project → visual designer | ![New project](docs/screenshots/history/50_phase12_new_designer_project.png) |
| Connect Widgets to Code | ![Connect](docs/screenshots/history/51_phase12_connect_widgets.png) |
| Qt Designer opened from Py Design Studio | ![Qt Designer](docs/screenshots/history/52_phase12_qt_designer.png) |
| The JavaFX starter app (with a Clear button added through the form) | ![JavaFX](docs/screenshots/history/53_phase12_javafx_app.png) |
| Preferences → Editor → Open form files | ![Prefs](docs/screenshots/history/54_phase12_prefs_forms.png) |

### Test checklist
- [ ] New Project → Python → **Desktop GUI App — visual designer** → accept the Qt Designer extension → Ctrl+F5 (accept the .venv prompt) → the window opens; type a name → Say Hello
- [ ] Double-click `mainwindow.ui` → Qt Designer opens → drag a Check Box onto the window → name it `agreeBox` → Save
- [ ] Right-click `mainwindow.ui` → Connect Widgets to Code… → tick agreeBox → toggled → Add Handlers → write `print(checked)` → Run
- [ ] Same with C++ (needs C / C++, CMake, Qt 6, Qt Designer)
- [ ] New Project → Java → visual designer → accept JavaFX and Scene Builder → Run; double-click `main.fxml` → Scene Builder opens
- [ ] Build → Package… on the Python designer project → install the .deb → the window opens with its form

### Tested in the build environment
- **Real installs:** Qt Designer (PySide6 in the tools folder) and JavaFX (openjfx via apt), through the Extensions system.
- **Python:** project created; double-click launched `pyside6-designer` with the form; a save was noticed; Connect Widgets added two handlers (one with the signal's parameter); **the real app ran** with the new handlers (label updated, events fired); Build checked forms, and a broken form showed in Problems at line 71. **The real Qt Designer opened the project's form** on a virtual display (screenshot above).
- **C++:** built with CMake + Qt 6; two new slots added (parameters, `Q_UNUSED`); **rebuilt and ran**.
- **JavaFX:** built with JavaFX added automatically; `main.fxml` copied; a new Clear button connected (fxml + controller); **rebuilt and ran** on a virtual display (screenshot). Without Scene Builder, double-click offered it and opened the form as text.
- **Avalonia:** project created; two handlers generated with the right event-args types and `using`s.
- **Packaging:** the Python designer app's .deb bundles `mainwindow.ui`, and the **packaged app started**; the JavaFX .deb depends on `openjfx` and its .jar contains `main.fxml`.
- **Regressions:** Phase 2–11 tests rerun and pass.

### Not yet tested
- **Scene Builder** itself (Flatpak and Gluon's servers aren't available in the build environment).
- **Building the Avalonia project** (NuGet is blocked here); the code it generates was checked.
- **Windows/macOS** paths for Scene Builder and the JavaFX SDK.

### Known limitations
| Limitation | Planned fix |
|---|---|
| Avalonia has no standalone designer, so `.axaml` is edited as text | Phase 13 (Py Design Studio's own designer) |
| JavaFX apps package for Linux (.deb) only | Windows/macOS JavaFX packaging later |
| Connect Widgets adds handlers; it doesn't rename or remove them | Later |
| Python and C++ code without Py Design Studio's marker comments can't be changed automatically | Add the two marker lines (the guide shows them) |

---

## 19. Phase 13: Py Design Studio's own designer, final screenshots, version 1.0 ✅

### What was built
**1. Py Design Studio's designer, inside Py Design Studio.** Double-click a form (`.ui`, `.fxml` or `.axaml`) and it opens in a **Design view** in its editor tab:

| Part | What it does |
|---|---|
| **Palette** (left) | 14 widgets in four groups: Display (Label, List, Progress Bar), Buttons (Button, Check Box, Radio Button), Input (Text Field, Text Area, Drop-down List, Number Box, Slider), Containers (Panel, Group Box, Spacer). Drag onto the form, or double-click to add to the selected container |
| **Canvas** (middle) | The form drawn with real widgets. Click to select, drag to move (a blue line or box shows where it goes), corner handle to resize, right-click for Layout / Duplicate / Delete / Event Handler |
| **Object tree** (right, top) | Every widget and container; click to select |
| **Properties** (right, bottom) | Name (checked: unique, starts with a letter), text, placeholder, items, min/max/value, checked, tooltip, enabled, title, layout and spacing, grid row/column/span, free x/y/width/height |
| **Toolbar** | Undo / Redo (200 steps), Delete, Duplicate, ⚡ Event Handler, ▶ Preview, Open in External Designer, ‹/› Code, ? (User Guide) |

**2. Same document, two views.** The Design view and the text are one document. Every change in the designer goes into the editor as one undoable edit: the tab gets the unsaved dot, **Ctrl+S** saves, and Git sees the change. **‹/› Code** shows the XML, and the **◧ Design** button beside the tabs goes back, picking up any text edits. An invalid form opens in Code view with the reason.

**3. Layouts.**
- The window, Panels and Group Boxes can be **Vertical**, **Horizontal**, **Grid** or **Free**.
- Switching layout converts the children; switching to Free keeps them where they are on screen.
- Grids: drop beside a widget to start a new column, or between rows to insert a row.
- Free: widgets snap to an 8-px grid. Pink **alignment guides** appear when a widget's left, centre, right, top, middle or bottom lines up with another widget's, or when it sits one grid step after it. Arrow keys move the selected widget 1 px (Shift: 8 px).

**4. Three toolkits, one model.** `model.py` reads each format into one neutral model and writes it back:

| | Qt `.ui` | JavaFX `.fxml` | Avalonia `.axaml` |
|---|---|---|---|
| Vertical / Horizontal | `QVBoxLayout` / `QHBoxLayout` | `VBox` / `HBox` | `StackPanel` (Orientation) |
| Grid | `QGridLayout` (also reads `QFormLayout`) | `GridPane` | `Grid` (Row/ColumnDefinitions) |
| Free | widget `geometry` | `Pane` + `layoutX/Y` | `Canvas` + `Canvas.Left/Top` |
| Group Box | `QGroupBox` | `TitledPane` | `Expander` |
| Kept as they are | menu bar, actions, connections, resources, unknown widgets (`QTabWidget`, `QTableWidget`…) and properties | event attributes (`onAction`), `fx:controller`, unknown elements; imports are rewritten to match the tags used | `Click=` etc., `x:Class`, unknown elements and attributes |

Reading a form and writing it again gives exactly the same text, so opening and saving a form doesn't create Git noise.

**5. Event handlers from the canvas.** Double-click a widget (or press ⚡ Event Handler, or Enter). Py Design Studio saves the form and, if the handler for the widget's main event isn't there yet, adds it with the Phase 12 code generator. Then it opens the code at that handler.

**6. Preview.**
- Qt forms are loaded with Qt's own `QUiLoader` (menu bar included), so the preview shows exactly what the app will show.
- JavaFX and Avalonia forms are drawn with Qt widgets; Run shows their own look.

**7. Settings and menus.**
- **Preferences → Editor → Open form files** has three choices: *in Py Design Studio's designer* (the new default), *in an external designer*, or *as text*.
- The Explorer's right-click menu and the Edit menu have **Open in Py Design Studio Designer**, **Open in External Designer**, **Open as Text** and **Connect Widgets to Code…**

**8. Final screenshots.**
- A fresh set of Py Design Studio 1.0 screenshots is in `docs/screenshots/` (30 images).
- Every earlier phase's screenshots moved to `docs/screenshots/history/` (as you decided), and this guide's phase sections point there.
- The User Guide uses only the final set, and the installers bundle only the final set, not the history.

**9. User Guide.**
- **Designing windows** rewritten for Py Design Studio's designer.
- The designer's keys added to **Help → Keyboard Shortcuts**.
- The Preferences and Editor pages updated.

**10. Editor:** a new `replace_all` edit (Monaco and the plain-text fallback) that replaces a document's text as one undoable step.

Version is now **1.0.0**.

### Registry
No changes in Phase 13: Py Design Studio's designer is part of Py Design Studio, not an extension.

### Screenshots (final set)
| Screen | File |
|---|---|
| Welcome | ![Welcome](docs/screenshots/01_welcome.png) |
| Editor, dark, after Run | ![Dark](docs/screenshots/02_editor_dark.png) |
| Editor, light | ![Light](docs/screenshots/03_editor_light.png) |
| A build error in Problems | ![Problems](docs/screenshots/04_problems.png) |
| Extensions | ![Extensions](docs/screenshots/05_extensions.png) |
| New Project | ![New project](docs/screenshots/06_new_project.png) |
| Source Control | ![Source control](docs/screenshots/07_source_control.png) |
| Diff | ![Diff](docs/screenshots/08_diff.png) |
| Package | ![Package](docs/screenshots/09_package.png) |
| Preferences | ![Preferences](docs/screenshots/10_preferences.png) |
| User Guide | ![User Guide](docs/screenshots/11_user_guide.png) |
| **Py Design Studio's designer: Qt form** | ![Designer Qt](docs/screenshots/12_designer_qt.png) |
| **Preview** | ![Preview](docs/screenshots/13_designer_preview.png) |
| **Code view of a form** | ![Code view](docs/screenshots/14_form_code_view.png) |
| **JavaFX form in a grid** | ![JavaFX](docs/screenshots/15_designer_javafx.png) |
| **Avalonia form with a free-layout panel** | ![Avalonia](docs/screenshots/16_designer_avalonia_free.png) |
| **Alignment guides while dragging** | ![Guides](docs/screenshots/30_designer_alignment_guides.png) |

Images 17–29 are the latest shots of those screens from Phases 7–12, copied into the final set because those screens haven't changed since. They cover:
- smart completion and debugging
- Cloud Build
- AI chat, approvals, Connect AI Tools, AI ghost text and AI models
- the external Qt Designer
- run configurations
- the app icon
- the new designer project and Connect Widgets

They weren't retaken because they need sign-ins or language servers that a fresh test profile doesn't have.

### Test checklist
- [ ] New Project → Python → Desktop GUI App — visual designer → double-click `mainwindow.ui` → it opens in Py Design Studio's designer
- [ ] Drag a **Check Box** between the text field and the button → set its Name to `agreeBox` and Text to "I agree" → the tab shows the unsaved dot → Ctrl+S
- [ ] Double-click the check box → `on_agreeBox_toggled` is added to `main.py` and opened → add `print(checked)` → Ctrl+F5
- [ ] Ctrl+Z / Ctrl+Y in the designer; **‹/› Code** shows the XML; change a text there → **◧ Design** shows it
- [ ] Add a **Panel**, set Layout → Free, drag two buttons in; watch the pink guides line them up; arrow keys nudge
- [ ] ▶ Preview → type and click in the preview window
- [ ] Java (JavaFX) and C# (Avalonia) designer projects: open the form, add widgets, Run
- [ ] Preferences → Editor → Open form files → *in an external designer* → double-click opens Qt Designer again

### Tested in the build environment
- **Model:**
  - Read and written back **identically**: the three starter forms, and a complex Qt dialog (a QTabWidget with a QFormLayout page, a grid with a column-spanning QTableWidget, a spacer, `<connections>`).
  - QUiLoader loads the result.
  - Invalid XML gives a clear message.
- **Python + Qt**, driven with the real mouse and keyboard:
  - Palette drop between widgets, drag to reorder, undo/redo, Ctrl+D, Delete.
  - A Group Box with a Drop-down inside; property edits.
  - Code view shows the designer's text, and text edits come back to Design.
  - Saved; double-click added `on_agreeBox_toggled`.
  - **The real app ran** with the designed form.
- **Free layout:**
  - Drop at a position, arrow and Shift+arrow nudges, corner-handle resize; geometry written to the `.ui`.
  - Dragging a second button next to the first showed a guide and **aligned the left edges exactly**.
- **JavaFX:** Slider and Drop-down added; imports regenerated (`Slider`, `ComboBox`, `FXCollections`); `onAction` kept; **built and ran** on a virtual display.
- **Avalonia:** grid conversion and a drop into a new column (`ColumnDefinitions="*,*"`); the Phase 12 handler generator still reads the result.
- **Preview** of a Qt form, menu bar included, through QUiLoader.
- **Installer:** the Py Design Studio 1.0 Linux .deb was built (165 MB), installed with apt, and started (smoke test). It contains the 30 final screenshots and none of the history, and every User Guide image is present. A local build now skips the AppImage with a note when `appimagetool` isn't installed; the release workflow installs it.
- **Regressions:** Phase 2–12 tests rerun and pass. The Phase 12 test now selects *external designer*, since Py Design Studio's designer is the new default.

### Not yet tested
- Building and running the designed **Avalonia** app (NuGet is blocked in the build environment).
- Windows and macOS (CI builds them on a v1.0.0 tag).

### Known limitations
| Limitation | Planned fix |
|---|---|
| The palette has the 14 common widgets; tables, tab pages, menus and custom widgets are kept but edited in the external designer or Code view | More widgets in a later version |
| JavaFX/Avalonia previews are drawn with Qt widgets | Run the app for the real look |
| Style sheets / CSS aren't edited by the designer | Code view |
| Connect Widgets adds handlers; it doesn't rename or remove them | Later |

### The release workflow: one place for every project
Every project keeps its release workflow at **`.github/workflows/release.yml`**: Py Design Studio itself, and every project Py Design Studio sets up for Cloud Build. GitHub only runs workflows from the `.github/workflows/` folder, so a `release.yml` anywhere else (the top of the repo, `.github/` without `workflows/`, or `github/` without the dot) is ignored, and the Actions tab shows "Choose a workflow" instead.

- **Cloud Build** now writes `.github/workflows/release.yml` (the workflow's name on GitHub is "Release (Py Design Studio Cloud Build)"). Projects set up before 1.0.0 have `pycode-build.yml`; the next Cloud Build removes it and writes `release.yml`, in the same commit.
- **Both ways of tagging work**, for Py Design Studio and for Cloud Build projects: pushing a tag from the terminal, or publishing a release on GitHub's website (which creates the tag). If the release already exists, the workflow adds the installers to it instead of failing.
- The `.github` folder is **hidden** on Linux (its name starts with a dot). Press **Ctrl+H** in the file manager to see it, and make sure it's included when uploading a project through the website.

### Release v1.0.0
**1. Create the repo** `Wolfman-OG/Py-Design-Studio` on GitHub: Public, and **leave Add a README, .gitignore and licence off**, because the project has its own. If you name it differently, change **Preferences → Updates → Repository** in Py Design Studio.

**2. Put the files in it.** The repo's top level is the *contents* of the unzipped `Py-Design-Studio` folder (`.github/`, `docs/`, `packaging/`, `pycode/`, `.gitignore`, `LICENSE`, `Py Design Studio build guide.md`, `README.md`, `requirements.txt`, `run.py`). Don't add `build/`, `dist/`, `.venv/` or the `.deb`; `.gitignore` keeps them out.

| Way | How | Notes |
|---|---|---|
| **Terminal (recommended)** | In the unzipped `Py-Design-Studio` folder: `git init` → `git add .` → `git commit -m "Py Design Studio 1.0.0"` → `git branch -M main` → `git remote add origin https://github.com/Wolfman-OG/Py-Design-Studio.git` → `git push -u origin main` | All 318 files in one push. Use a **personal access token** as the password (GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic)), with **repo** and **workflow** ticked; without **workflow**, GitHub refuses the `.github/workflows` file |
| **GitHub's website** | Empty repo page → **uploading an existing file** (or `github.com/Wolfman-OG/Py-Design-Studio/upload`) | At most **100 files per upload**. `pycode/` (210 files) and `docs/` (99) go up in several uploads: create a folder with **Add file → Create new file** → type `pycode/.gitkeep`, open the folder, then **Add file → Upload files**. `pycode/editor/web/vs` alone has 104 files, so it needs two uploads |

**3. Check** that `release.yml` shows the path `.github / workflows / release.yml`, and that the **Actions** tab lists **Release Py Design Studio** (not "Choose a workflow"). Check all folders are complete before releasing: a missing file in `pycode/editor/web/vs` would break the editor in the built app.

**4. Tag and release**, either:
- on the website: **Releases → Draft a new release → Choose a tag** → `v1.0.0` → **Create new tag: v1.0.0 on publish** → target **main** → title `Py Design Studio 1.0.0` → **Publish release**; or
- in the terminal: `git tag v1.0.0 && git push origin v1.0.0`.

**5. Wait** about 15–25 minutes (Actions tab). The workflow builds the Linux .deb and AppImage, the Windows installer and the macOS .dmg on GitHub's machines, and adds them with `SHA256SUMS.txt` to the v1.0.0 release. If you published before every file was uploaded, the build fails: delete the release and its tag, finish uploading, and publish again.

**6.** Upload the registry zip to `Wolfman-OG/pycode-extensions` if you haven't since Phase 12.

**Later versions:** change `__version__` in `pycode/__init__.py`, commit, and release a new tag (e.g. `v1.0.1`) the same way. Installed copies of Py Design Studio offer the update.

---

## 20. Version 1.0.1: renamed to Py Design Studio, window and installer fixes ✅

### What changed
**1. The app is now called Py Design Studio** (it was PyCode up to 1.0.0):

| Item | PyCode 1.0.0 | Py Design Studio 1.0.1 |
|---|---|---|
| Name in windows, menus, dialogs, User Guide, README, release notes | PyCode | Py Design Studio |
| App id (folders, Linux package and command, `.desktop` file, MCP server) | `pycode` / `PyCode` | `py-design-studio` |
| Settings and data folders | `~/.config/PyCode`, `~/.local/share/PyCode` (Windows/macOS: the matching app-data folders) | `…/py-design-studio`, **moved automatically** on first start; the old name is left as a link |
| Keychain entries | `PyCode-GitHub`, `PyCode` | `Py Design Studio - GitHub`, `Py Design Studio`; old entries are copied on first use (no new sign-in) |
| Linux package | `pycode_1.0.0_amd64.deb`, `/opt/pycode`, command `pycode` | `py-design-studio_1.0.1_amd64.deb`, `/opt/py-design-studio`, command `py-design-studio`. It **replaces** the `pycode` package; `pycode` still works as a command, and `/opt/pycode/pycode` stays as a link (PyCode 1.0.0's updater restarts from there) |
| Windows installer | `PyCode-…-setup.exe`, `pycode.exe` | `Py_Design_Studio-…-setup.exe`, `py-design-studio.exe`; it **silently uninstalls PyCode first** |
| macOS | `PyCode.app` | `Py Design Studio.app` (bundle id `io.github.wolfman-og.py-design-studio`) |
| AppImage | `PyCode-…-x86_64.AppImage` | `Py_Design_Studio-…-x86_64.AppImage` |
| Project settings folder | `.pycode/` | `.py-design-studio/` for new projects; projects with `.pycode/` keep using it (nothing is moved, so their Cloud Build workflow keeps working) |
| Event-handler markers in code | `# --- PyCode: handlers ---` | `# --- Py Design Studio: handlers ---`; the old markers are still recognised |
| MCP server name | `pycode` | `py-design-studio`; **Add to Claude Desktop** replaces the old entry |
| PyInstaller spec, build guide | `packaging/pycode.spec`, `PyCode build guide.md` | `packaging/py-design-studio.spec`, `Py Design Studio build guide.md` |
| Update check default | `Wolfman-OG/PyCode` | `Wolfman-OG/Py-Design-Studio` (saved settings with the old value are switched) |

**Kept on purpose:**
- **The Python package folder `pycode/`.** It's the code's internal name, seen only by developers. Renaming it would touch every import in about 120 files, and it would also break Cloud Build in existing projects (their `.pycode/ci` copy imports it), with no visible benefit.
- **The extension registry repo `Wolfman-OG/pycode-extensions`.** Its address is built into 1.0.0, so renaming it would cut existing installs off from extensions. Its text now says Py Design Studio.
- **Internal environment variables** like `PYCODE_DEBUG`: developer switches.

**Updating from PyCode 1.0.0 keeps everything.** PyCode 1.0.0's update check follows GitHub's redirect from the renamed repo, and finds the new installers by file type (`_amd64.deb`, `setup.exe`, `.dmg`), not by name. The new User Guide section **Installing and updating → Coming from PyCode** explains it for users.

**2. Maximize button on Linux Mint.**
- **Cause:** the main window asked for a minimum width of **1391 pixels**: a line of text on the Welcome page that never wrapped (786 px), the bottom panel (679 px) and the side bar (432 px). On screens narrower than that (1366 and 1280 px are common on laptops), Linux Mint's window manager decides the window can't be maximized and hides the button.
- **Fix:**
  - The Welcome text wraps.
  - The side bar, editor and bottom panel have small fixed minimums (170, 360 and 360 px).
  - The window's minimum is now **583 × 588**.
  - The first window size is 1280 × 800 or 90% of a smaller screen, centred, so it never opens taller than the screen.

**3. Install progress centred in the status bar.** The "Installing … (1/3)" text and its progress bar now sit in the middle of the status bar, on top of it, rather than among the items on the right. Long text is shortened with "…", with the full text in a tooltip.

**4. Installation record and undo** (`pycode/extensions/journal.py`, `pycode/dialogs/install_history.py`):
- **What is recorded.** Every extension installation keeps a record in `<app data>/extensions/install-history.json`:
  - Each step is written down **before** it runs, then marked done or failed with **what it changed**.
  - For apt, dnf, winget and Homebrew steps, the packages are checked before and after the step, so only packages that **weren't on the computer before** are recorded. This happens even when a step fails part-way.
  - For every step, new folders in the app's toolchains and tools folders are recorded.
  - The file is synced to disk after each change, so the record survives a crash or power cut.
- **When an install is interrupted** (the app closed, crashed or lost power), the next start marks it *interrupted*. Using the state saved before the cut-off step, it works out what that step had already changed (packages and folders), then opens **Installation History**.
- **When an install fails or is cancelled** after changing something, the window opens straight away.
- **The window** shows each step as ✓ done, ⚠ stopped part-way, ✗ failed or ○ not started, with the changes listed under each. It offers:
  - **Undo These Changes:** removes the added packages (`apt-get remove`, `dnf remove`, `winget uninstall`, `brew uninstall`, asking for the password where needed) and deletes the created folders. Deletion only happens inside the app's own folders.
  - **Try Again**, and **Keep As Is**.
- **Extensions → History…** opens the full record at any time. Finished installs can be undone there too, which also uninstalls the extension.
- **Elsewhere:** a new User Guide section (Extensions → Installation History), with "?" help from the window, and new troubleshooting rows.

**5. Screenshots.**
- The final set in `docs/screenshots/` was retaken with the new name.
- Six screens copied from earlier phases last time are now fresh too: 23 Run Configuration, 24 Connect AI Tools, 26 App icon, 27 AI models, 28 New designer project and 29 Connect Widgets.
- New: 31 Installation History and 32 install progress in the status bar.
- The 1.0.0 final set moved to `docs/screenshots/history/v1.0.0-final/`.
- Still copied from earlier phases, because they need language servers, AI services or GitHub sign-ins that a fresh test profile doesn't have: 17 completion, 18 debugging, 19 Cloud Build, 20 AI chat, 21 approval, 22 external Qt Designer and 25 AI ghost text. They may show the old name in places.

| Screen | File |
|---|---|
| Installation History after an interrupted install | ![History](docs/screenshots/31_install_history.png) |
| Install progress, centred in the status bar | ![Status](docs/screenshots/32_install_status.png) |
| Welcome with the new name | ![Welcome](docs/screenshots/01_welcome.png) |

**6. Smaller changes.**
- The Extensions panel's bottom row is now **Setup… · History… · Create…** (Create Extension).
- The designer templates describe the window as "designed visually" (Py Design Studio's designer, or Qt Designer / Scene Builder).

### Tested in the build environment
- **Maximize:** the window's real X11 size hints on a 1366 × 768 virtual screen were *minimum 583 × 588, no maximum*. Before the fix the minimum width was 1391. It now opens at 1229 × 691, centred.
- **Installation record**, with real apt packages (`sl`):
  - **Install fails part-way:** the record shows `sl` added and `coreutils` not (it was already installed), plus the folder created and the failed step. Undo removed `sl` and the folder; `coreutils` stayed.
  - **Install killed in the middle of a step** (SIGKILL, like a power cut): on the next start the record was *interrupted*, and the cut-off step's folder was worked out from the saved state. Undo removed `sl` and the folder.
  - **Finished install:** undo from History removed `sl` and uninstalled the extension.
- **Rename**, from a fake PyCode 1.0.0 home folder:
  - Settings and data folders were moved, with the old names left as links. Theme and font size were kept, and the custom icon was set to be re-applied.
  - The update repo was switched, and paths inside `state.json` were updated. A virtual environment was still reachable through the old path, and PyCode's own old launcher was removed. A second start did nothing.
  - The old keychain token and AI key were copied to the new names.
  - Code with `PyCode:` markers got a new handler in the right place, with its markers unchanged.
  - An old project kept `.pycode/` and its workflow still runs `.pycode/ci/package.py`; a new project got `.py-design-studio/`. The Cloud Build copy of the packager runs on its own.
- **Installers:**
  - A test .deb had `Replaces/Conflicts/Breaks` and both compatibility links. A test Windows installer, built with the real NSIS, contained the step that silently removes the old app.
  - The **real Py Design Studio 1.0.1 .deb was installed over the installed PyCode 1.0.0**: apt removed `pycode` and set up `py-design-studio`. `py-design-studio`, `pycode` and `/opt/pycode/pycode` all start 1.0.1 (smoke test), and the empty old folders are tidied up after installing.
- **Regressions:** all earlier phase tests rerun (with the test harness moved to the new app id).

### Which Linux installer to use
A Linux .deb or AppImage only runs on systems whose core library (glibc) is at least as new as the machine that built it.
- **GitHub's release workflow** builds on **Ubuntu 22.04** (glibc 2.35), so its installers work on **Linux Mint 21 and newer** (and Ubuntu 22.04+). That's the Linux installer to hand out.
- A **local build** on a newer system (like this build environment, Ubuntu 24.04 with glibc 2.39) works only on Linux Mint 22 and newer; on Mint 21, apt reports "Dependency is not satisfiable: libc6 (>=2.39)". `packaging/build.py` now prints a note when that happens.
- To get the Mint 21-compatible installer **without publishing a release**: **Actions → Release Py Design Studio → Run workflow**. When it finishes, download the **py-design-studio-linux** artifact (a zip with the .deb and AppImage) from the run's page.

The 1.0.1 .deb delivered from this build environment needs glibc 2.39 (Linux Mint 22+); use GitHub's build for Mint 21.

### Not yet tested
- The Windows installer actually removing an installed PyCode 1.0.0 on Windows (the NSIS script compiles; there's no Windows machine here).
- macOS.

### Release v1.0.1
1. Put the new files in your repo, either by uploading the complete project (all folders) or with a single `git push`. See the note on uploading below.
2. Rename the repo to `Py-Design-Studio` on GitHub if you haven't (Settings → General → Repository name). If you choose a different name, change `updates.repo` in `pycode/settings.py` and `pycode/updater.py` before releasing.
3. Releases → Draft a new release → tag `v1.0.1` → **Create new tag on publish** → Publish.
4. Upload the updated registry files to `Wolfman-OG/pycode-extensions` (text only: "PyCode" became "Py Design Studio").

**Uploading through the website:** the rename changed many files, including two renamed files and new ones:
- renamed: `packaging/py-design-studio.spec` (was `pycode.spec`) and `Py Design Studio build guide.md` (was `PyCode build guide.md`); delete the old copies from the repo.
- new: `pycode/migrate.py`, `pycode/packager/projectdir.py`, `pycode/extensions/journal.py`, `pycode/dialogs/install_history.py`.

The simplest route is the terminal (`git add -A`, then `git commit` and `git push`, which handles renames and deletions). On the website, upload every folder again; uploading a file over an existing one replaces it.

---

## 21. Change log

| Date | Change | Reason |
|---|---|---|
| 2026-12-24 | **Version 1.0.1: renamed to Py Design Studio** (app, installers, folders, docs); PyCode 1.0.0 settings, extensions, sign-ins, projects and markers carry over | User request |
| 2026-12-24 | Window minimum size reduced (was 1391 px wide), first size fits the screen | The maximize button was missing on Linux Mint |
| 2026-12-24 | Install progress centred in the status bar | User request |
| 2026-12-24 | Linux installers for Linux Mint 21+ come from the GitHub workflow (Ubuntu 22.04); local builds print a note when they need a newer glibc | The locally built 1.0.1 .deb needed glibc 2.39 and wouldn't install on Mint 21 |
| 2026-12-24 | Installation record with Undo / Try Again / Keep, and Extensions → History… | Interrupted installs gave no sign of what changed or how to roll back |
| 2026-12-24 | The internal Python package (`pycode/`) and the registry repo (`pycode-extensions`) keep their names | Renaming them breaks existing projects' Cloud Build and 1.0.0's extension downloads, for no visible gain |
| 2026-12-19 | macOS removed from local development. macOS builds go through GitHub Actions | No Mac needed to develop or test |
| 2026-12-19 | Added **Preferences** menu (Light/Dark, Auto Code Completion) | User request |
| 2026-12-19 | Split completion into smart suggestions (LSP) and AI line completion (Phase 10) | Whole-line completion needs AI |
| 2026-12-19 | Languages became one-click **Extensions** (VS Code style). Core install kept small | User request |
| 2026-12-19 | Added Extension categories (Languages, Runtimes, Frameworks, Tools, Themes) with dependencies | User request |
| 2026-12-19 | Added auto-install when needed (Automatic / Ask me first / Never) + project recommendations | User request |
| 2026-12-19 | Added first-launch **Choose Your Extensions** screen with Quick picks | User request: install up front |
| 2026-12-19 | Added Extension Creator, so new languages need no manual file editing | User request |
| 2026-12-19 | GUI support: code-only templates **and** visual designers (Phases 12–13) | User request |
| 2026-12-19 | Added built-in **MCP server** (Phase 9) and AI chat panel (Phase 10) | User request |
| 2026-12-19 | Decisions: name PyCode, MIT license, unsigned, AI local + cloud, own extensions only | User decisions |
| 2026-12-19 | Editor component changed from QScintilla to **Monaco** | QScintilla's Python bindings are PyQt-only (GPL). Monaco is MIT, VS Code's editor, and LSP-ready |
| 2026-12-19 | **Phase 1 complete** (v0.1.0) | |
| 2026-12-19 | Added `docs/screenshots/` with Phase 1 screenshots | User request |
| 2026-12-19 | Registry address set to `Wolfman-OG/pycode-extensions` in settings defaults | Registry repo created |
| 2026-12-19 | **Phase 2 complete** (v0.2.0): Extensions system, 28 extensions, Setup screen, auto-detect, Extension Creator, theme extensions | |
| 2026-12-19 | Registry `index.json` includes every manifest in full | PyCode needs only one download to know everything |
| 2026-12-19 | apt installs refresh package lists and retry, all under one password prompt | Out-of-date package lists made installs fail in testing |
| 2026-12-19 | Explorer toggle moved: Ctrl+B now toggles the whole sidebar; Ctrl+Shift+E / Ctrl+Shift+X switch between Explorer and Extensions | The sidebar now holds two views |
| 2026-12-19 | Custom checkbox style in lists and trees | Unticked boxes were invisible on dark themes |
| 2026-12-19 | Project templates no longer ignore `.pycode/` in `.gitignore` | So project recommendations can be shared through Git |
| 2026-12-19 | Added TypeScript language extension (not in the original list) | Common companion to JavaScript/React |
| 2026-12-20 | **Phase 3 complete** (v0.3.0): Build & Run for Python, C, C++, JavaScript, Problems tab, clickable errors, squiggles, full terminal, GUI templates | |
| 2026-12-20 | Build output goes to the Output panel; Run happens in the Terminal | Programs can take keyboard input, as in VS Code |
| 2026-12-20 | Edit-menu shortcuts and Ctrl+W only work while the editor has focus | So Ctrl+C reaches the terminal |
| 2026-12-20 | Added Qt 6 (C++) extension (29 total) and to the Desktop / Systems Quick pick | Needed by the C++ GUI template |
| 2026-12-20 | Built-in extension list merges with the online registry (newer version wins) | New PyCode versions shouldn't lose extensions before the registry is updated |
| 2026-12-20 | Install bar: one combined message, 🧩 marker, shown immediately on opening a project | It was showing a partial list and was easy to miss |
| 2026-12-20 | Portable downloads can be split by CPU (x64 / arm64); no portable registry entries yet | nodejs.org was blocked from the build environment, so checksums couldn't be verified |
| 2026-12-20 | Added `pywinpty` to requirements.txt (Windows only) | Full terminal on Windows |
| 2026-12-20 | **Phase 4 complete** (v0.4.0): Build & Run for C#, Java (javac/Maven/Gradle), PHP (CLI + web server), Assembly (per OS), COBOL, Bun, Deno | |
| 2026-12-20 | Java GUI template uses **Swing** instead of JavaFX | Swing is built into every JDK, so no extra download. JavaFX can come with the designer work (Scene Builder) in Phase 12 |
| 2026-12-20 | C# GUI template builds the Avalonia window in code (no XAML files) | Matches "code only". XAML forms come with the visual designer in Phase 12 |
| 2026-12-20 | New "Web App" template type (PHP first) | PHP projects are usually web pages, not desktop apps |
| 2026-12-20 | Assembly console template is written for the OS you create it on | Assembly isn't portable between systems |
| 2026-12-20 | Framework project templates postponed | They depend on each framework's own generator. Planned as template packs through Extensions |
| 2026-12-20 | **Phase 5 complete** (v0.5.0): Source Control panel, GitHub sign-in, clone, publish, branches, diff view, one-click extension publishing | |
| 2026-12-20 | GitHub sign-in uses your own OAuth App (device flow) or a token | Device flow needs an app Client ID. Using another app's ID wouldn't be appropriate |
| 2026-12-20 | Token stored with `keyring` (system keychain); `keyring` added to requirements | Keeps the token out of plain files |
| 2026-12-20 | Git is installed through a new **Git** extension (Tools, 30 total) but checked by PyCode at start-up | Reuses the extension installer; Git stays part of PyCode's core features |
| 2026-12-20 | GitHub API addresses are settings | GitHub Enterprise support, and offline testing against a stand-in server |
| 2026-12-20 | .NET errors without a code (e.g. NuGet failures) now appear in Problems | They only showed in the Output panel before |
| 2026-12-20 | **Phase 6 complete** (v0.6.0): Build → Package… with Linux .deb, AppImage and Windows .exe (NSIS) | |
| 2026-12-20 | Windows installers are built on Linux with NSIS, and C/C++, C# and JavaScript programs are cross-built | Fewer things need Cloud Build |
| 2026-12-20 | .deb dependencies detected automatically from the program's libraries | Installs pull in what the app needs (e.g. GnuCOBOL's runtime) |
| 2026-12-20 | New Tools extensions: NSIS, MinGW-w64, appimagetool (33 total) | Packaging tools install like any other extension |
| 2026-12-20 | Package settings saved per project in `.pycode/package.json` | Remembered, and shareable through Git |
| 2026-12-20 | Default app icon added (`resources/app_icon.png` / `.ico`) | Packages always have an icon |
| 2026-12-20 | **Decision:** in Phase 13, a fresh set of screenshots of the finished app goes in `docs/screenshots/`, and all phase-by-phase screenshots move to `docs/screenshots/history/` (guide links updated) | User decision: keep the history |
| 2026-12-20 | **Phase 7 complete** (v0.7.0): Cloud Build with GitHub Actions for Windows, macOS and Linux; live progress; automatic download; GitHub Releases on version tags | |
| 2026-12-20 | Cloud Build runs a copy of PyCode's own packager (`.pycode/ci/`) instead of separate cloud scripts | The same rules locally and in the cloud |
| 2026-12-20 | Linux cloud builds run on Ubuntu 22.04 | So .deb packages also install on Linux Mint 21 |
| 2026-12-20 | macOS support added to the packager (.app + .dmg, Qt deploy tools, Electron per OS) | Needed for Cloud Build |
| 2026-12-20 | Remote address read with `git config remote.origin.url` instead of `git remote get-url` | `get-url` returns rewritten addresses, which broke GitHub detection |
| 2026-12-20 | Status bar indicators (branch, progress, Cloud Build) moved to permanent slots | Temporary messages were overlapping them |
| 2026-12-20 | **Phase 8 complete** (v0.8.0): language servers (completion, live errors, hover, definition, references, rename, format), debugger (breakpoints, stepping, variables, watch, call stack, debug console), run configurations | |
| 2026-12-20 | Python language server is **python-lsp-server** (with pyflakes, autopep8) instead of pyright | Installs with pip alone; pyright would need Node.js |
| 2026-12-20 | Manifests use a `provides` section (`lsp`, `debug`) instead of the planned "languageServer" section | One format for both servers and debuggers |
| 2026-12-20 | Language servers and debuggers are separate **Tools** extensions, installed automatically with their language (`recommends`) | A language can't depend on a tool that depends on it; also lets you remove one without the other |
| 2026-12-20 | F5 runs when there are no breakpoints and debugs when there are; **Ctrl+F5** always runs | Keeps the Phase 3 F5 habit while matching VS Code when debugging |
| 2026-12-20 | Java and JavaScript debugging postponed | Kept Phase 8 to adapters that could be tested here |
| 2026-12-20 | Added Go, JavaScript/TypeScript and Rust language servers (not in the original list) | Cheap to add with the same system |
| 2026-12-20 | Registry has 43 extensions (10 new Tools) | |
| 2026-12-20 | **Phase 9 complete** (v0.9.0): MCP server with 31 tools, approvals with diffs, access levels, AI ACTIVITY log, Connect AI Tools (Claude Desktop, Claude Code, others), AI menu, real AI & MCP preferences | |
| 2026-12-20 | MCP over **Streamable HTTP on 127.0.0.1 + a stdio bridge** (`run.py --mcp-bridge`) | Claude Desktop and Claude Code start a command; the bridge connects that to the running PyCode |
| 2026-12-20 | Access settings simplified to **Read only / Ask me / Trusted** plus per-project "Always Allow" (replaces the planned list of "ask before…" checkboxes) | Fewer settings; the prompt itself offers "Always Allow" |
| 2026-12-20 | Shell commands, pushing and other folders always ask (also in Trusted mode); pushing and other folders can't be "always allowed" | They reach outside the project or can't be undone |
| 2026-12-20 | Added an **AI** menu (Connect AI Tools, MCP Server On, AI Activity, AI Settings) | Easier to find than Help/Preferences |
| 2026-12-20 | Added `run.py --package-cli` | The AI package tool runs the same packager as the Package dialog and Cloud Build |
| 2026-12-20 | **New feature (user request): custom app icon** in Preferences → Appearance. Built in Phase 10; app-menu launchers/shortcuts follow it in Phase 11 | User request |
| 2026-12-20 | **Phase 10 complete** (v0.10.0): AI line completion (ghost text), AI CHAT panel with PyCode tools and approvals, Ollama / Anthropic / OpenAI-compatible providers, AI Models page, custom app icon | |
| 2026-12-20 | Cloud AI supports **Anthropic (Claude)** and any **OpenAI-compatible** service (instead of one unnamed "cloud" option) | Covers Claude, OpenAI, OpenRouter, Groq and local LM Studio |
| 2026-12-20 | Chat and line completion can use **different providers** (e.g. local completion, cloud chat) | Small fast models suit completion; bigger ones suit chat |
| 2026-12-20 | The AI chat uses the **Phase 9 tool set and approvals** instead of separate "apply" logic | One set of rules for every AI change |
| 2026-12-20 | New Preferences page **AI Models**; AI & MCP keeps the tool permissions | The AI & MCP page was getting crowded |
| 2026-12-20 | PyCode shows its own icon in the window/taskbar by default | It had none |
| 2026-12-20 | **New feature (user request): built-in User Guide** (Help → User Guide, F1; search; Keyboard Shortcuts; "?" buttons). Built in Phase 11; later phases add pages; final screenshots in Phase 13 | User request |
| 2026-12-20 | **Phase 11 complete** (v0.11.0): PyCode's own installers (.deb, AppImage, per-user Windows installer, .dmg) built by GitHub Actions on v* tags, auto-update with checksum checks, custom icon on launchers and shortcuts, User Guide | |
| 2026-12-20 | Windows installer is **per-user** (no admin) | Updates without admin rights; the user owns the shortcuts, so the custom icon can be applied |
| 2026-12-20 | **Command Palette moved from F1 to Ctrl+Shift+P**; F1 opens the User Guide | F1 is Help in most apps; Ctrl+Shift+P matches VS Code |
| 2026-12-20 | PyCode's installers reuse PyCode's own packager (with PyInstaller) | Same code path as the apps you package |
| 2026-12-20 | Qt Quick 3D, QML and Qt translations left out of the bundle | ~100 MB smaller, not used by PyCode |
| 2026-12-20 | Windows build includes `pycode-cli.exe` | AI tools and the command-line packager need console input/output |
| 2026-12-20 | **Phase 12 complete** (v0.12.0): visual designer projects (Python/C++ Qt, JavaFX, Avalonia), Qt Designer / Scene Builder / JavaFX extensions, open forms in their designer with save detection, Connect Widgets to Code, JavaFX builds, forms in packages | |
| 2026-12-20 | Qt Designer installs from **PySide6 into PyCode's tools folder** (instead of system packages) | No admin, identical on Linux, Windows and macOS, works for Python and C++ |
| 2026-12-20 | Python designer projects **load the .ui at start-up** (QUiLoader) instead of compiling it | No build step; a saved form shows on the next Run |
| 2026-12-20 | C++ handlers use Qt's **auto-connection naming** (`on_<widget>_<signal>`) | Same as Qt Creator; no connect() lines to maintain |
| 2026-12-20 | Scene Builder installs from **Flathub** on Linux | Official Linux build without admin rights |
| 2026-12-20 | **Avalonia's previewer isn't included**: `.axaml` is edited as text | Avalonia has no standalone designer; PyCode's own designer (Phase 13) is the plan |
| 2026-12-20 | JavaFX packaging limited to the Linux .deb (depends on openjfx) | Bundling JavaFX per system needs platform-specific SDKs |
| 2026-12-20 | Registry has 46 extensions | |
| 2026-12-20 | **Phase 13 complete — version 1.0.0**: PyCode's own designer for Qt, JavaFX and Avalonia forms (palette, canvas, object tree, properties, layouts, alignment guides, undo/redo, preview, handlers from the canvas), final screenshots with the history kept | |
| 2026-12-20 | Forms open in **PyCode's designer by default** (external designer and text still available in Preferences) | Works for all three toolkits with nothing to install; fills the Avalonia gap |
| 2026-12-20 | PyCode's designer edits the **same text document** (Design / Code views of one tab) | One undo history; the unsaved dot and saving work as usual |
| 2026-12-20 | Widgets the designer doesn't know are **kept untouched** | Opening and saving a form never loses anything made in Qt Designer or Scene Builder |
| 2026-12-20 | **Every project keeps its release workflow at `.github/workflows/release.yml`**: Cloud Build writes `release.yml` (was `pycode-build.yml`; older projects are switched on their next Cloud Build) | User request: one folder structure for all projects, the same as PyCode's own repo |
| 2026-12-20 | PyCode's release workflow adds the installers to an existing release instead of failing | Releases created on GitHub's website make the tag (and the release) first |
| 2026-12-20 | Release steps cover uploading through GitHub's website (100-file limit, hidden `.github` folder, creating folders) and tagging there | Publishing PyCode through the browser |
| 2026-12-20 | The status bar shows the version (v1.0.0) instead of the build phase | The build plan is finished |
| 2026-12-20 | Final screenshots in `docs/screenshots/`, earlier ones in `docs/screenshots/history/`; installers bundle the final set only | User request: keep the history; smaller installers |
| 2026-12-19 | Phase 1: Monaco web workers loaded via data-URL loader + `--allow-file-access-from-files` | Workers failed from local files, which slowed the editor and logged errors |

---

## 22. Project complete

All 13 phases are done, and Py Design Studio is at **1.0.1** (renamed from PyCode, with the fixes in section 20). To use it you only need the latest **Py-Design-Studio-1.0.1.zip** (the code) and, for the extensions, the registry repo; the earlier zips aren't needed. To publish, follow **Release v1.0.1** in section 20.

Ideas for later (from the known limitations): more designer widgets, JavaFX packaging for Windows and macOS, renaming or removing handlers, and code signing if you decide to.
