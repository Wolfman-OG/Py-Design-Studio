# Cloud Build

**Build → Cloud Build…** (Ctrl+Alt+C) has GitHub's machines build your installers for **Windows, macOS and Linux**, including systems you can't build for yourself.

![Cloud Build progress](../screenshots/19_cloud_build.png)

**You need:** the project on GitHub (Source Control → Publish to GitHub…) and to be signed in. GitHub Actions is free for public repositories; private ones have a monthly allowance of free minutes.

1. Choose the systems and check the app name and version.
2. Py Design Studio adds a workflow (`.github/workflows/release.yml`) and its packager (`.py-design-studio/ci/`, or `.pycode/ci/` in projects made with PyCode) to the project, commits, pushes and starts the build.
3. The **Cloud Build** tab shows live progress for each system. The status bar shows ☁ while it runs.
4. When it's done, the installers download to `dist/cloud/<system>/`, with an **Open Folder** button.
5. If a system fails, the end of its log appears in the **Output** tab.

**Releases:** a version tag builds every system and attaches the installers to a **GitHub Release**. Make the tag either way:
- In the terminal: `git tag v1.2.0 && git push --tags`
- On GitHub's website: **Releases → Draft a new release → Choose a tag** → type `v1.2.0` → **Create new tag on publish** → **Publish release**. The installers are added to that release when the build finishes.

**Where the workflow lives:** GitHub only runs workflows from the **`.github/workflows/`** folder, so keep the file at `.github/workflows/release.yml`. If you upload a project through GitHub's website, include the hidden `.github` folder (Ctrl+H shows hidden files on Linux). Projects set up by an older Py Design Studio used `pycode-build.yml`; the next Cloud Build replaces it with `release.yml`.

The Cloud Build tab also has **Open on GitHub**, **Cancel Run**, **Download Installers** and **Refresh**.
