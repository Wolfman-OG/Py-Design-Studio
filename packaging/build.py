"""Build Py Design Studio's own installers (Phase 11; formerly PyCode).

    python packaging/build.py                      # this computer's system, default formats
    python packaging/build.py --formats deb        # Linux: deb, appimage   Windows: nsis   macOS: dmg
    python packaging/build.py --skip-freeze        # reuse the last PyInstaller build

Steps: PyInstaller bundles Python, PySide6 (Qt WebEngine included) and the app into build/pyinstaller/dist/py-design-studio,
then the app's own packager wraps it. Output goes to dist/ together with SHA256SUMS.txt (the updater checks it).
The GitHub Actions workflow .github/workflows/release.yml runs this on Linux, Windows and macOS for each v* tag.
"""
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from pycode import __app_id__, __app_name__, __version__  # noqa: E402
from pycode.packager import installers  # noqa: E402
from pycode.packager.payload import Payload  # noqa: E402
from pycode.packager.tasks import PackagingError, run_tasks_blocking  # noqa: E402

TARGET = "windows" if sys.platform.startswith("win") else "macos" if sys.platform == "darwin" else "linux"
DEFAULT_FORMATS = {"linux": ["deb", "appimage"], "windows": ["nsis"], "macos": ["dmg"]}
RES = os.path.join(ROOT, "pycode", "resources")
DESCRIPTION = ("Open-source multi-language IDE\n"
               "Edit, build, run, debug and package Python, C, C++, C#, Java, JavaScript, PHP, Assembly and COBOL,\n"
               "with Git/GitHub, Cloud Build, language servers and AI tools. Languages install as extensions.")
# Libraries Qt WebEngine needs from the system (glibc, graphics and audio stay with the OS).
DEB_DEPENDS = ["libgl1", "libegl1", "libxkbcommon0", "libxkbcommon-x11-0", "libxcb-cursor0",
               "libnss3", "libfontconfig1", "libdbus-1-3", "libasound2t64 | libasound2"]
DEB_RECOMMENDS = ["git", "python3-venv"]


def freeze():
    spec = os.path.join(ROOT, "packaging", "py-design-studio.spec")
    env = dict(os.environ, PYCODE_VERSION=__version__)
    cmd = [sys.executable, "-m", "PyInstaller", spec, "--noconfirm", "--clean",
           "--distpath", os.path.join(ROOT, "build", "pyinstaller", "dist"),
           "--workpath", os.path.join(ROOT, "build", "pyinstaller", "work")]
    print("$ " + " ".join(cmd), flush=True)
    if subprocess.run(cmd, cwd=ROOT, env=env).returncode != 0:
        raise PackagingError("PyInstaller failed.")


def sha256sums(dist: str, files: list[str]):
    lines = []
    for f in files:
        h = hashlib.sha256()
        with open(f, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        lines.append(f"{h.hexdigest()}  {os.path.basename(f)}")
    path = os.path.join(dist, "SHA256SUMS.txt")
    existing = {}
    if os.path.isfile(path):                    # several jobs may add to the same release
        for line in open(path, encoding="utf-8"):
            if "  " in line:
                existing[line.split("  ", 1)[1].strip()] = line.strip()
    for line in lines:
        existing[line.split("  ", 1)[1]] = line
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(existing[k] for k in sorted(existing)) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--formats", default="", help="comma-separated; default for this system")
    ap.add_argument("--skip-freeze", action="store_true")
    args = ap.parse_args(argv)
    formats = [f.strip() for f in args.formats.split(",") if f.strip()] or DEFAULT_FORMATS[TARGET]
    tag = os.environ.get("GITHUB_REF_NAME", "")
    if tag.startswith("v") and tag[1:] != __version__:
        print(f"WARNING: tag {tag} doesn't match pycode/__init__.py version {__version__}", flush=True)
    dist = os.path.join(ROOT, "dist")
    work = os.path.join(ROOT, "build", "installers")
    os.makedirs(dist, exist_ok=True)
    try:
        if not args.skip_freeze:
            freeze()
        frozen = os.path.join(ROOT, "build", "pyinstaller", "dist")
        # Formerly PyCode: the .deb replaces the "pycode" package (and keeps the pycode command and the old
        # program path, which PyCode 1.0.0's updater restarts); the Windows installer removes PyCode first.
        info = installers.AppInfo(name=__app_name__, slug=__app_id__, version=__version__, publisher="Wolfman-OG",
                                  description=DESCRIPTION, gui=True, email="noreply@github.com",
                                  icon=os.path.join(RES, "app_icon.ico" if TARGET == "windows" else "app_icon.png"),
                                  categories="Development;IDE;TextEditor;", wm_class=__app_id__,
                                  replaces=["pycode"], aliases=["pycode"],
                                  compat_links={"/opt/pycode/pycode": f"/opt/{__app_id__}/{__app_id__}"},
                                  deb_postinst="# empty folders left by the old pycode package\n"
                                               "find /opt/pycode -mindepth 1 -depth -type d -empty -delete 2>/dev/null || true")
        import platform
        glibc = platform.libc_ver()[1] or "2.35"          # the bundle needs at least the build machine's glibc
        if TARGET == "linux" and tuple(int(x) for x in glibc.split(".")[:2]) > (2, 35):
            print(f"Note: this machine has glibc {glibc}, so this .deb/AppImage needs glibc {glibc} or newer and "
                  "won't install on Linux Mint 21 / Ubuntu 22.04. The GitHub release workflow builds on Ubuntu "
                  "22.04 (glibc 2.35), which covers Linux Mint 21 and newer.", flush=True)
        payload = Payload(tasks=[], app_dir=os.path.join(frozen, __app_id__),
                          exe=f"{__app_id__}.exe" if TARGET == "windows" else __app_id__,
                          deb_depends=[f"libc6 (>= {glibc})"] + DEB_DEPENDS, deb_recommends=DEB_RECOMMENDS,
                          mac_app=os.path.join(frozen, f"{__app_name__}.app") if TARGET == "macos" else "")
        outputs, tasks = [], []
        for fmt in formats:
            if fmt == "deb":
                t, out = installers.deb_tasks(info, payload, work, dist)
            elif fmt == "appimage":
                if not (installers.find_tool("appimagetool") or os.path.isfile(
                        os.path.join(ROOT, "build", "tools", "appimagetool"))):
                    print("Skipping AppImage: appimagetool isn't installed (the GitHub release workflow installs it; "
                          "locally, put it on PATH or in build/tools/).", flush=True)
                    continue
                t, out = installers.appimage_tasks(info, payload, work, dist)
            elif fmt == "nsis":
                makensis = installers.find_tool("makensis") or "makensis"
                t, out = installers.nsis_tasks(info, payload, work, dist, makensis, per_user=True)
            elif fmt == "dmg":
                t, out = installers.dmg_tasks(info, payload, work, dist)
            else:
                raise PackagingError(f"Unknown format {fmt} (use deb, appimage, nsis or dmg).")
            tasks += t
            outputs.append(out)
        run_tasks_blocking(tasks, [os.path.join(ROOT, "build", "tools")])
        sha256sums(dist, outputs)
    except PackagingError as exc:
        print(f"\nERROR: {exc}", flush=True)
        return 1
    print("\nBuilt:")
    for out in outputs:
        print(f"  {out}  ({os.path.getsize(out) / 1e6:.1f} MB)")
    print(f"  {os.path.join(dist, 'SHA256SUMS.txt')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
