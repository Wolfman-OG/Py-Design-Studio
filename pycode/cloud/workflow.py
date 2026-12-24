"""Write the GitHub Actions workflow (.github/workflows/release.yml) for a project,
and copy the packager into the project's settings folder (.py-design-studio/ci, or .pycode/ci in
projects made with PyCode 1.0.0) so GitHub's machines use the same rules.

Jobs: one per chosen OS (Linux on ubuntu-22.04 so .deb packages also install on
Linux Mint 21, Windows on windows-latest, macOS on macos-latest / Apple Silicon),
plus a release job that attaches the installers to a GitHub Release when you
push a tag like v1.0.0.
"""
import os
import re
import shutil

from pycode import __version__
from pycode.build import providers as pv

# Every project keeps its release workflow at the same place as Py Design Studio's own: .github/workflows/release.yml
# (GitHub only runs workflows from .github/workflows/).
WORKFLOW_FILE = "release.yml"
WORKFLOW_PATH = os.path.join(".github", "workflows", WORKFLOW_FILE)
LEGACY_FILES = ["pycode-build.yml"]            # the name used before 1.0; replaced on the next Cloud Build
LEGACY_PATHS = [os.path.join(".github", "workflows", f) for f in LEGACY_FILES]
from pycode.packager import projectdir
PKG_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # the pycode package folder
VENDORED = ["__init__.py", "build/__init__.py", "build/providers.py", "packager/__init__.py",
            "packager/payload.py", "packager/installers.py", "packager/tasks.py", "packager/projectdir.py",
            "resources/app_icon.png", "resources/app_icon.ico"]

OS_LABEL = {"linux": "Linux", "windows": "Windows", "macos": "macOS"}
OS_FORMATS = {"linux": ["deb", "appimage"], "windows": ["nsis"], "macos": ["dmg"]}
FORMAT_LABEL = {"deb": ".deb", "appimage": "AppImage", "nsis": ".exe installer", "dmg": ".dmg"}
RUNNER = {"linux": "ubuntu-22.04", "windows": "windows-latest", "macos": "macos-latest"}


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except OSError:
        return ""


def project_kind(folder: str) -> dict:
    """What the workflow needs to know about the project."""
    lang = pv.pick_language(folder, None) or ""
    cmake = _read(os.path.join(folder, "CMakeLists.txt"))
    pkg = _read(os.path.join(folder, "package.json"))
    asm = ""
    if lang == "assembly":
        files = pv._files(folder, pv.ASM_EXT, 1)
        asm = _read(os.path.join(folder, files[0])) if files else ""
    return {"lang": lang,
            "qt": bool(re.search(r"find_package\s*\(\s*Qt[56]", cmake)),
            "cmake": bool(cmake),
            "electron": '"electron"' in pkg,
            "asm_os": "windows" if "win64" in asm or "extern printf" in asm else
                      ("macos" if "0x2000004" in asm else "linux")}


def cloud_support(folder: str) -> dict:
    """os -> (supported, formats, reason)"""
    k = project_kind(folder)
    lang = k["lang"]
    out = {}
    for os_name in ("linux", "windows", "macos"):
        formats = list(OS_FORMATS[os_name])
        ok, reason = True, ""
        if not lang:
            ok, reason = False, "no supported project found"
        elif lang == "php" and os_name != "linux":
            ok, reason = False, "PHP packages need a bundled PHP runtime (not available yet)"
        elif lang == "cobol" and os_name != "linux":
            ok, reason = False, "COBOL packaging is available for Linux only"
        elif lang == "assembly" and k["asm_os"] != os_name:
            ok, reason = False, f"this assembly source is written for {OS_LABEL[k['asm_os']]}"
        if lang == "php" and os_name == "linux":
            formats = ["deb"]
        out[os_name] = (ok, formats if ok else [], reason)
    return out


# ---- YAML pieces -----------------------------------------------------------------
def _setup_steps(k: dict, os_name: str) -> list[str]:
    lang = k["lang"]
    steps = ["      - uses: actions/setup-python@v5\n        with:\n          python-version: '3.12'"]
    if lang == "csharp":
        steps.append("      - uses: actions/setup-dotnet@v4\n        with:\n          dotnet-version: '8.0.x'")
    elif lang == "java":
        steps.append("      - uses: actions/setup-java@v4\n        with:\n          distribution: temurin\n          java-version: '21'")
    elif lang in ("javascript", "typescript"):
        if k["electron"]:
            steps.append("      - uses: actions/setup-node@v4\n        with:\n          node-version: '20'")
        else:
            steps.append("      - uses: oven-sh/setup-bun@v2")
    elif lang in ("c", "cpp") and k["qt"] and os_name != "linux":
        steps.append("      - uses: jurplel/install-qt-action@v4\n        with:\n          version: '6.8.*'\n          cache: true")
        if os_name == "windows":
            steps.append("      - uses: ilammy/msvc-dev-cmd@v1")
    if os_name == "macos" and lang == "assembly":
        steps.append("      - run: brew install nasm")
    return steps


def _linux_tools(k: dict) -> str:
    apt = ["dpkg-dev", "file"]
    if k["lang"] in ("c", "cpp"):
        apt.append("build-essential")
        if k["qt"]:
            apt += ["qt6-base-dev", "cmake", "ninja-build"]
        elif k["cmake"]:
            apt += ["cmake", "ninja-build"]
    elif k["lang"] == "cobol":
        apt.append("gnucobol")
    elif k["lang"] == "assembly":
        apt.append("nasm")
    elif k["lang"] == "php":
        apt.append("php-cli")
    return ("      - name: Install packaging tools\n"
            "        run: |\n"
            "          sudo apt-get update\n"
            f"          sudo apt-get install -y {' '.join(apt)}\n"
            "          sudo wget -q -O /usr/local/bin/appimagetool "
            "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage\n"
            "          sudo chmod +x /usr/local/bin/appimagetool")


def generate(folder: str, oses: list[str]) -> str:
    """Return the workflow YAML for the chosen operating systems."""
    k = project_kind(folder)
    support = cloud_support(folder)
    chosen = [o for o in ("linux", "windows", "macos") if o in oses and support[o][0]]
    lines = [
        f"# Created by Py Design Studio {__version__} (Build → Cloud Build). Py Design Studio rewrites this file when you start a",
        "# Cloud Build, so make changes in Py Design Studio rather than here.",
        "name: Release (Py Design Studio Cloud Build)",
        "",
        "on:",
        "  workflow_dispatch:",
        "  push:",
        "    tags: ['v*']",
        "",
        "permissions:",
        "  contents: write",
        "",
        "jobs:",
    ]
    for os_name in chosen:
        formats = support[os_name][1]
        label = f"{OS_LABEL[os_name]} ({', '.join(FORMAT_LABEL[f] for f in formats)})"
        steps = ["      - uses: actions/checkout@v4"] + _setup_steps(k, os_name)
        if os_name == "linux":
            steps.append(_linux_tools(k))
        steps.append("      - name: Build installers\n"
                     f"        run: python {projectdir.rel(folder, 'ci', 'package.py').replace(os.sep, '/')} --target {os_name} --formats {','.join(formats)}")
        steps.append("      - uses: actions/upload-artifact@v4\n"
                     "        with:\n"
                     f"          name: {os_name}-packages\n"
                     "          path: dist/*\n"
                     "          if-no-files-found: error")
        lines += [f"  {os_name}:", f"    name: {label}", f"    runs-on: {RUNNER[os_name]}", "    steps:"] + steps + [""]
    if chosen:
        lines += [
            "  release:",
            "    name: GitHub Release (version tags only)",
            "    if: startsWith(github.ref, 'refs/tags/v')",
            f"    needs: [{', '.join(chosen)}]",
            "    runs-on: ubuntu-latest",
            "    steps:",
            "      - uses: actions/download-artifact@v4",
            "        with:",
            "          path: dist",
            "          merge-multiple: true",
            "      - uses: softprops/action-gh-release@v2",
            "        with:",
            "          files: dist/*",
            "",
        ]
    return "\n".join(lines)


def write_files(folder: str, oses: list[str]) -> list[str]:
    """Write the workflow and the packager copy. Returns the paths (relative) written."""
    written = []
    for old in LEGACY_PATHS:                    # an older Py Design Studio wrote pycode-build.yml: move to release.yml
        if os.path.isfile(os.path.join(folder, old)):
            os.remove(os.path.join(folder, old))
    wf = os.path.join(folder, WORKFLOW_PATH)
    os.makedirs(os.path.dirname(wf), exist_ok=True)
    with open(wf, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(generate(folder, oses))
    written.append(WORKFLOW_PATH)
    ci = projectdir.path(folder, "ci")
    shutil.rmtree(os.path.join(ci, "pycode"), ignore_errors=True)
    for rel in VENDORED:
        src = os.path.join(PKG_ROOT, rel)
        dst = os.path.join(ci, "pycode", rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if rel == "__init__.py":
            with open(dst, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(f'"""Copy of the Py Design Studio packager used by Cloud Build."""\n__version__ = "{__version__}"\n')
        else:
            shutil.copy2(src, dst)
    shutil.copy2(os.path.join(PKG_ROOT, "packager", "cli.py"), os.path.join(ci, "package.py"))
    with open(os.path.join(ci, "README.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# Py Design Studio Cloud Build files\n\nA copy of Py Design Studio's packager, used by "
                 "`.github/workflows/release.yml` to build installers on GitHub's machines.\n"
                 "Py Design Studio refreshes these files each time you start a Cloud Build.\n")
    written.append(projectdir.rel(folder, "ci"))
    if os.path.isfile(projectdir.path(folder, "package.json")):
        written.append(projectdir.rel(folder, "package.json"))
    return written
