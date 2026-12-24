# Installing and updating Py Design Studio

## Installing

Download the installer for your system from Py Design Studio's **Releases** page on GitHub.

| System | Installer | How |
|---|---|---|
| **Linux Mint / Ubuntu** | `py-design-studio_<version>_amd64.deb` | Double-click it (or `sudo apt install ./py-design-studio_*.deb`). Py Design Studio appears in the menu under Programming, and `py-design-studio` works in a terminal |
| **Any Linux** | `Py_Design_Studio-<version>-x86_64.AppImage` | Make it executable (right-click → Properties → Permissions, or `chmod +x`) and double-click. Py Design Studio offers to add itself to your app menu |
| **Windows** | `Py_Design_Studio-<version>-setup.exe` | Run it. It installs for your user account only, so no administrator password is needed. If SmartScreen warns, click **More info → Run anyway** |
| **macOS** | `Py_Design_Studio-<version>-macos.dmg` | Open it and drag Py Design Studio to Applications. The first time, right-click Py Design Studio → **Open** |

Everything Py Design Studio needs (Python, Qt, the editor) is included. Languages are added as extensions when you first start it.

## Updates

Py Design Studio checks for a new version once a day (turn this off in **Preferences → Extensions → Py Design Studio updates**). When one is available, a bar shows what's new. Or use **Help → Check for Updates…**.

**Download and Install** fetches the right file for your system, checks it against the release's checksums, then:
- **.deb:** installs it (asks for your password) and restarts Py Design Studio.
- **AppImage:** replaces the file and restarts Py Design Studio.
- **Windows:** runs the new installer (Py Design Studio closes first).
- **macOS:** opens the new disk image; drag Py Design Studio to Applications again.

**Skip This Version** stops reminders until the next one.

## Opening from the command line

- `py-design-studio` opens Py Design Studio; `py-design-studio <folder>` opens a folder; `py-design-studio <file>` opens a file.
- `py-design-studio --version` prints the version.
- The old command `pycode` still works (Linux .deb).

## Coming from PyCode

Py Design Studio was called **PyCode** up to version 1.0.0. Updating keeps everything:

- **Settings, installed extensions and downloaded tools** are moved to the new name's folders the first time Py Design Studio starts (the Output tab lists what was moved). The old folder name is left as a link, so tools that remember their folder keep working.
- **Your GitHub sign-in and AI keys** are copied to the new name the first time they're used. There's no need to sign in again.
- **Projects** you made with PyCode keep their `.pycode` settings folder, and everything in it (build settings, run configurations, Cloud Build files) keeps working. New projects use `.py-design-studio`.
- **Code with event handlers** written by PyCode (markers like `# --- PyCode: handlers ---`) is still recognised; new handlers go in the same places.
- **Linux (.deb):** installing Py Design Studio replaces the `pycode` package, and the `pycode` command still opens it.
- **Windows:** the installer removes PyCode first. Your settings are kept.
- **macOS:** after installing, you can drag the old **PyCode** app to the Bin.
- **AI tools:** open **AI → Connect AI Tools…** and click **Add Py Design Studio to Claude Desktop** again (it replaces the old "pycode" entry). For Claude Code, run the new command shown there, and remove the old entry once with `claude mcp remove pycode --scope user`.
- **Your own launcher icon** (Preferences → Appearance → App icon) is applied to the new launchers automatically.

