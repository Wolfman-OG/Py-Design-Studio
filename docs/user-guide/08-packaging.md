# Packaging your app

**Build → Package…** (Ctrl+Alt+P) turns your project into installers in the project's `dist/` folder.

![Package dialog](../screenshots/09_package.png)

1. Fill in the **app details**: name, version, publisher, description, type (desktop or console) and an icon. They're saved in `.py-design-studio/package.json`.
2. Tick the **installers to create**. Each shows ✓ Ready, ⬇ Needs a tool (with an Install button), ☁ Use Cloud Build, or ✗ Not available for this language.
3. Click **Create Packages**. A summary lists the files with an **Open Folder** button.

| Installer | What your users get |
|---|---|
| **Linux .deb** | Installs to `/opt/<name>` with a menu entry and a command. Uninstall from the Software Manager |
| **Linux AppImage** | One file that runs on most Linux systems (make it executable, double-click) |
| **Windows .exe** | A standard installer with Start-menu and desktop shortcuts and an uninstaller. Can be built on Linux for C, C++, C# and JavaScript (Bun) |
| **macOS .dmg** | Built with [Cloud Build](09-cloud-build.md) |

Your users don't need Python, Java or .NET installed: Py Design Studio bundles what the app needs (PyInstaller, jpackage, self-contained .NET).

Installers aren't code-signed. On Windows, users click **More info → Run anyway** the first time. On macOS, they right-click the app → **Open**.

Systems you can't build for on this computer are marked ☁: use **Cloud Build**.
