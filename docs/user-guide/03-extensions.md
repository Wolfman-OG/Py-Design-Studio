# Extensions

Py Design Studio installs small at first. **Languages, runtimes, frameworks, tools, language servers and themes are extensions** you add with one click, like in VS Code.

![Extensions panel](../screenshots/05_extensions.png)

## The Extensions panel

Open it from the activity bar or with **Ctrl+Shift+X**.
- **Search** and **filter**: All, Installed, Updates, Not installed, or a category.
- Badges: ✓ installed · ⚠ needs setup · ⏸ disabled · ⬆ update available · ⏳ installing.
- The details pane shows **what will be installed on this computer**, its dependencies, size and file types.
- Buttons: **Install**, **Uninstall**, **Enable / Disable**, **Update** and **Repair**.

## How installing works

- **Dependencies first.** For example, Laravel installs PHP and Composer first.
- **Checks before downloading.** If a tool is already on your computer (say `gcc`), Py Design Studio uses it and downloads nothing.
- **Linux:** apt or dnf, with one password prompt. **Windows:** winget. **macOS:** Homebrew. Some tools install into Py Design Studio's own folder instead.
- If a system has no automatic installer, the extension shows **⚠ Needs setup** with a link to the download. Click **Repair** once it's installed.
- **Uninstall** warns if other extensions need it. Programs installed system-wide are left in place, since other apps may use them.
- Installing a language also installs its **language server and debugger** (you can turn this off with the `extensions.install_recommended` setting).
- While extensions install, the **status bar** shows the progress in its middle:

  ![Install progress in the status bar](../screenshots/32_install_status.png)

## Installation History

Py Design Studio keeps a record of every installation: each step, and exactly what it changed on your computer. For system packages it notes only those that **weren't already installed**, and it notes the folders it created.

![Installation History after an interrupted installation](../screenshots/31_install_history.png)

**If an installation is interrupted** (you close Py Design Studio, it crashes, or the computer loses power), or **stops part-way** because a step failed or you cancelled it, this window opens by itself and shows:

| Mark | Meaning |
|---|---|
| ✓ | The step finished. Underneath: what it changed |
| ⚠ | The step was cut off part-way. Py Design Studio works out what it had already changed the next time it starts |
| ✗ | The step failed |
| ○ | The step never started |

Then choose:
- **Undo These Changes**: removes what this installation added: the packages that weren't there before (apt, dnf, winget or Homebrew; asks for your password) and the folders it created. Anything that was already on your computer is left alone.
- **Try Again**: runs the installation again.
- **Keep As Is**: leaves everything in place and stops reminding you. You can still undo it later.

Open the record any time from **Extensions → History…**. Finished installations can be undone there too, which also uninstalls the extension.

## Automatic suggestions for projects

When you open a project, Py Design Studio looks at its files (for example `package.json`, `manage.py`, `.csproj`, `CMakeLists.txt`). If it needs something that isn't installed, a bar above the editor says so, e.g. *"This project uses JavaScript, Node.js, React. Install the extensions?"*

Choose what happens in **Preferences → Extensions**: install automatically, **ask me first** (default), or never.

**Share a project's extensions:** Extensions → Save Project Recommendations writes `.py-design-studio/extensions.json` (`.pycode/` in projects made with PyCode). Commit it, and anyone who opens the project in Py Design Studio is offered the same extensions.

## Themes

Theme extensions (e.g. Monokai, Solarized Light, High Contrast Dark) appear in **Preferences → Theme** once installed.

## Making your own extension

**Extensions → Create…** (Create Extension) opens a form with a live preview. **Install Locally** tests it. **Publish to GitHub** adds it to your extension registry (after signing in to GitHub).
