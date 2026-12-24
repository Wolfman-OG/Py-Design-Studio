"""Wrap an app folder into installers.

  .deb      dpkg-deb: installs to /opt/<name>, a command in /usr/bin, a menu entry and icon.
            Uninstall from the Software Manager or `sudo apt remove <name>`.
  AppImage  appimagetool: one file that runs on most Linux systems (chmod +x, double-click).
  .exe      NSIS: Windows installer with Start-menu + desktop shortcuts and an uninstaller
            listed in "Apps & features". makensis also runs on Linux.
  .dmg      macOS disk image with the .app and an Applications shortcut (drag to install).
            Built on macOS (Cloud Build) with hdiutil. Unsigned for now.
"""
import glob
import os
import plistlib
import re
import shutil
import subprocess
from dataclasses import dataclass, field

from pycode.packager.tasks import PackagingError, Task

RESOURCES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources")
DEFAULT_ICON_PNG = os.path.join(RESOURCES, "app_icon.png")
DEFAULT_ICON_ICO = os.path.join(RESOURCES, "app_icon.ico")


@dataclass
class AppInfo:
    name: str            # "My App"
    slug: str            # "my-app"
    version: str         # "1.0.0"
    publisher: str
    description: str
    gui: bool
    icon: str = ""       # .png (Linux) / .ico (Windows); default icon if empty
    email: str = ""
    categories: str = ""     # .desktop Categories (default by gui/console)
    wm_class: str = ""       # .desktop StartupWMClass, lets the taskbar match windows to the launcher
    replaces: list = field(default_factory=list)   # older names of this app (slugs) to replace on install
    aliases: list = field(default_factory=list)    # extra commands in /usr/bin that start the app (.deb)
    compat_links: dict = field(default_factory=dict)  # .deb: extra symlinks {path in the package: target}
    deb_postinst: str = ""   # .deb: shell lines run after installing


def make_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9+.-]+", "-", name.lower()).strip("-.")
    return slug if len(slug) >= 2 else (slug + "-app").strip("-")


def deb_version(version: str) -> str:
    v = re.sub(r"[^A-Za-z0-9.+~-]", "", version.strip()) or "1.0.0"
    return v if v[0].isdigit() else "0." + v


def find_tool(name: str, extra=None) -> str | None:
    """Like `which`, plus the usual install folders for NSIS on Windows."""
    from pycode.build.providers import which
    found = which(name, extra)
    if found:
        return found
    if name == "makensis":
        for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")):
            candidate = os.path.join(base, "NSIS", "makensis.exe") if base else ""
            if candidate and os.path.isfile(candidate):
                return candidate
    return None


def _copytree(src: str, dst: str):
    if os.path.isdir(src):
        shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
    else:
        os.makedirs(dst, exist_ok=True)


def _desktop_file(info: AppInfo, exec_cmd: str) -> str:
    category = info.categories or ("Utility;" if info.gui else "Development;ConsoleOnly;")
    text = ("[Desktop Entry]\n"
            "Type=Application\n"
            f"Name={info.name}\n"
            f"Comment={(info.description or info.name).splitlines()[0]}\n"
            f"Exec={exec_cmd}\n"
            f"Icon={info.slug}\n"
            f"Terminal={'false' if info.gui else 'true'}\n"
            f"Categories={category}\n")
    if info.wm_class:
        text += f"StartupWMClass={info.wm_class}\n"
    return text


def _icon_png(info: AppInfo) -> str:
    return info.icon if info.icon.lower().endswith(".png") and os.path.isfile(info.icon) else DEFAULT_ICON_PNG


# ---- .deb ----------------------------------------------------------------------------
def deb_tasks(info: AppInfo, payload, work: str, dist: str) -> tuple[list[Task], str]:
    arch = "amd64"
    try:
        arch = subprocess.run(["dpkg", "--print-architecture"], capture_output=True, text=True).stdout.strip() or arch
    except OSError:
        pass
    version = deb_version(info.version)
    root = os.path.join(work, f"{info.slug}_{version}_{arch}")
    out = os.path.join(dist, f"{info.slug}_{version}_{arch}.deb")

    def build_tree():
        shutil.rmtree(root, ignore_errors=True)
        opt = os.path.join(root, "opt", info.slug)
        _copytree(payload.app_dir, opt)
        if payload.exe and not os.path.exists(os.path.join(opt, payload.exe)):
            raise PackagingError(f"The program {payload.exe} wasn't found in the app folder.")
        os.makedirs(os.path.join(root, "usr", "bin"))
        launcher = os.path.join(root, "usr", "bin", info.slug)
        with open(launcher, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(f'#!/bin/sh\nexec "/opt/{info.slug}/{payload.exe}" "$@"\n')
        for alias in info.aliases:             # e.g. the app's earlier command name, kept working
            os.symlink(info.slug, os.path.join(root, "usr", "bin", alias))
        for rel_path, target in info.compat_links.items():
            link = os.path.join(root, rel_path.lstrip("/"))
            os.makedirs(os.path.dirname(link), exist_ok=True)
            os.symlink(target, link)
        apps = os.path.join(root, "usr", "share", "applications")
        os.makedirs(apps)
        with open(os.path.join(apps, f"{info.slug}.desktop"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(_desktop_file(info, f"{info.slug} %F" if info.categories else info.slug))
        icons = os.path.join(root, "usr", "share", "icons", "hicolor", "256x256", "apps")
        os.makedirs(icons)
        shutil.copy2(_icon_png(info), os.path.join(icons, f"{info.slug}.png"))
        size_kb = sum(os.path.getsize(os.path.join(d, f)) for d, _, files in os.walk(root) for f in files
                      if not os.path.islink(os.path.join(d, f))) // 1024
        depends = ", ".join(sorted(set(payload.deb_depends)))
        lines = [f"Package: {info.slug}", f"Version: {version}", f"Section: {'devel' if 'Development' in (info.categories or '') else 'utils'}", "Priority: optional",
                 f"Architecture: {arch}", f"Maintainer: {info.publisher or 'Unknown'} <{info.email or 'noreply@example.com'}>",
                 f"Installed-Size: {max(size_kb, 1)}"]
        if depends:
            lines.append(f"Depends: {depends}")
        if info.replaces:                      # installing this removes the app under its old package name
            old = ", ".join(info.replaces)
            lines += [f"Replaces: {old}", f"Conflicts: {old}", f"Breaks: {old}"]
        if getattr(payload, "deb_recommends", None):
            lines.append(f"Recommends: {', '.join(payload.deb_recommends)}")
        desc = (info.description or info.name).strip().splitlines() or [info.name]
        lines.append(f"Description: {desc[0]}")
        lines += [" " + (l if l.strip() else ".") for l in desc[1:]] or [f" {info.name}, packaged with Py Design Studio."]
        os.makedirs(os.path.join(root, "DEBIAN"))
        with open(os.path.join(root, "DEBIAN", "control"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
        # permissions dpkg expects
        for d, dirs, files in os.walk(root):
            for name in dirs:
                os.chmod(os.path.join(d, name), 0o755)
            for name in files:
                path = os.path.join(d, name)
                if os.path.islink(path):
                    continue
                os.chmod(path, 0o755 if os.access(path, os.X_OK) or path == launcher else 0o644)
        os.chmod(launcher, 0o755)
        os.chmod(os.path.join(root, "DEBIAN", "control"), 0o644)
        if info.deb_postinst:
            post = os.path.join(root, "DEBIAN", "postinst")
            with open(post, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("#!/bin/sh\nset -e\n" + info.deb_postinst.rstrip() + "\nexit 0\n")
            os.chmod(post, 0o755)
        os.makedirs(dist, exist_ok=True)

    return [Task("Building the .deb folder tree", func=build_tree),
            Task("dpkg-deb --build", ["dpkg-deb", "--root-owner-group", "--build", root, out], work)], out


# ---- AppImage ----------------------------------------------------------------------------
def appimage_tasks(info: AppInfo, payload, work: str, dist: str) -> tuple[list[Task], str]:
    appdir = os.path.join(work, f"{info.slug}.AppDir")
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", info.name)
    out = os.path.join(dist, f"{safe_name}-{info.version}-x86_64.AppImage")

    def build_appdir():
        shutil.rmtree(appdir, ignore_errors=True)
        lib = os.path.join(appdir, "usr", "lib", info.slug)
        _copytree(payload.app_dir, lib)
        apprun = os.path.join(appdir, "AppRun")
        with open(apprun, "w", encoding="utf-8", newline="\n") as fh:
            fh.write('#!/bin/sh\nHERE="$(dirname "$(readlink -f "$0")")"\n'
                     f'exec "$HERE/usr/lib/{info.slug}/{payload.exe}" "$@"\n')
        os.chmod(apprun, 0o755)
        with open(os.path.join(appdir, f"{info.slug}.desktop"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(_desktop_file(info, info.slug))
        shutil.copy2(_icon_png(info), os.path.join(appdir, f"{info.slug}.png"))
        os.makedirs(dist, exist_ok=True)

    env = {"ARCH": "x86_64", "APPIMAGE_EXTRACT_AND_RUN": "1"}   # works without FUSE
    return [Task("Building the AppDir", func=build_appdir),
            Task("appimagetool", ["appimagetool", "--no-appstream", appdir, out], work, env)], out


# ---- Windows installer (NSIS) ------------------------------------------------------------------
def _nsis_escape(text: str) -> str:
    return text.replace("$", "$$").replace('"', "'")


def _nsis_remove_old(info: AppInfo, hive: str) -> str:
    """NSIS lines that silently uninstall the app under its older names (AppInfo.replaces) first."""
    out = ""
    for old in info.replaces:
        key = f"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\{old}"
        out += f'''  ReadRegStr $0 {hive} "{key}" "UninstallString"
  ReadRegStr $1 {hive} "{key}" "InstallLocation"
  StrCmp $0 "" +5
    DetailPrint "Removing the earlier version ({old})…"
    ExecWait '$0 /S _?=$1'
    Delete "$1\\Uninstall.exe"
    RMDir "$1"
'''
    return out


def nsis_tasks(info: AppInfo, payload, work: str, dist: str, makensis: str = "makensis",
               per_user: bool = False) -> tuple[list[Task], str]:
    """per_user: install for the current user only (no admin prompt, in %LOCALAPPDATA%\\Programs), like
    VS Code's "User Installer". Py Design Studio itself uses this so it can update without admin rights."""
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", info.name)
    out = os.path.join(dist, f"{safe_name}-{info.version}-setup.exe")
    script = os.path.join(work, "installer.nsi")
    icon = info.icon if info.icon.lower().endswith(".ico") and os.path.isfile(info.icon) else DEFAULT_ICON_ICO

    def write_script():
        os.makedirs(work, exist_ok=True)
        os.makedirs(dist, exist_ok=True)
        if not os.path.isfile(os.path.join(payload.app_dir, payload.exe)):
            raise PackagingError(f"The Windows program {payload.exe} wasn't found in {payload.app_dir}.")
        name, pub, ver = _nsis_escape(info.name), _nsis_escape(info.publisher or "Unknown"), _nsis_escape(info.version)
        key = f"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\{info.slug}"
        exe = payload.exe.replace("/", "\\")
        src = payload.app_dir.replace("/", "\\") if os.sep == "\\" else payload.app_dir
        hive = "HKCU" if per_user else "HKLM"
        install_dir = f"$LOCALAPPDATA\\Programs\\{name}" if per_user else f"$PROGRAMFILES64\\{name}"
        level = "user" if per_user else "admin"
        context = "current" if per_user else "all"
        text = f'''Unicode true
!include "MUI2.nsh"
!include "x64.nsh"

Name "{name}"
OutFile "{out}"
InstallDir "{install_dir}"
InstallDirRegKey {hive} "{key}" "InstallLocation"
RequestExecutionLevel {level}
SetCompressor /SOLID lzma
!define MUI_ICON "{icon}"
!define MUI_UNICON "{icon}"
!define MUI_ABORTWARNING

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\\{exe}"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

VIProductVersion "{_vi_version(info.version)}"
VIAddVersionKey "ProductName" "{name}"
VIAddVersionKey "CompanyName" "{pub}"
VIAddVersionKey "FileVersion" "{ver}"
VIAddVersionKey "FileDescription" "{name} installer"

Section "Install"
  SetRegView 64
  SetShellVarContext {context}
{_nsis_remove_old(info, hive)}  SetOutPath "$INSTDIR"
  File /r "{src}{os.sep}*.*"
  File "/oname=$INSTDIR\\app.ico" "{icon}"
  WriteUninstaller "$INSTDIR\\Uninstall.exe"
  CreateDirectory "$SMPROGRAMS\\{name}"
  CreateShortcut "$SMPROGRAMS\\{name}\\{name}.lnk" "$INSTDIR\\{exe}" "" "$INSTDIR\\app.ico"
  CreateShortcut "$SMPROGRAMS\\{name}\\Uninstall {name}.lnk" "$INSTDIR\\Uninstall.exe"
  CreateShortcut "$DESKTOP\\{name}.lnk" "$INSTDIR\\{exe}" "" "$INSTDIR\\app.ico"
  WriteRegStr {hive} "{key}" "DisplayName" "{name}"
  WriteRegStr {hive} "{key}" "DisplayVersion" "{ver}"
  WriteRegStr {hive} "{key}" "Publisher" "{pub}"
  WriteRegStr {hive} "{key}" "DisplayIcon" "$INSTDIR\\app.ico"
  WriteRegStr {hive} "{key}" "InstallLocation" "$INSTDIR"
  WriteRegStr {hive} "{key}" "UninstallString" '"$INSTDIR\\Uninstall.exe"'
  WriteRegDWORD {hive} "{key}" "NoModify" 1
  WriteRegDWORD {hive} "{key}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  SetRegView 64
  SetShellVarContext {context}
  Delete "$DESKTOP\\{name}.lnk"
  RMDir /r "$SMPROGRAMS\\{name}"
  RMDir /r "$INSTDIR"
  DeleteRegKey {hive} "{key}"
SectionEnd
'''
        with open(script, "w", encoding="utf-8") as fh:
            fh.write(text)

    return [Task("Writing the installer script", func=write_script),
            Task("makensis (building the .exe installer)", [makensis, "-V2", script], work)], out


# ---- macOS .app + .dmg ----------------------------------------------------------------------------
def _make_icns(png: str, out: str):
    """PNG → .icns with macOS's sips + iconutil (skipped when they aren't available)."""
    if not (shutil.which("sips") and shutil.which("iconutil")):
        return False
    iconset = out[:-5] + ".iconset"
    os.makedirs(iconset, exist_ok=True)
    for size in (16, 32, 64, 128, 256, 512):
        for scale, suffix in ((1, ""), (2, "@2x")):
            px = size * scale
            subprocess.run(["sips", "-z", str(px), str(px), png, "--out",
                            os.path.join(iconset, f"icon_{size}x{size}{suffix}.png")], capture_output=True)
    ok = subprocess.run(["iconutil", "-c", "icns", iconset, "-o", out], capture_output=True).returncode == 0
    shutil.rmtree(iconset, ignore_errors=True)
    return ok


def build_app_bundle(info: AppInfo, payload, app_path: str):
    """Create <Name>.app around the app folder (or copy a ready-made .app)."""
    shutil.rmtree(app_path, ignore_errors=True)
    if payload.mac_app:
        if not os.path.isdir(payload.mac_app):
            raise PackagingError(f"The macOS app {payload.mac_app} wasn't built.")
        shutil.copytree(payload.mac_app, app_path, symlinks=True)
        return
    contents = os.path.join(app_path, "Contents")
    macos_dir = os.path.join(contents, "MacOS")
    resources = os.path.join(contents, "Resources")
    os.makedirs(macos_dir)
    _copytree(payload.app_dir, os.path.join(resources, "app"))
    if payload.exe and not os.path.exists(os.path.join(resources, "app", payload.exe)):
        raise PackagingError(f"The program {payload.exe} wasn't found in the app folder.")
    launcher = os.path.join(macos_dir, info.slug)
    target = f'"$DIR/../Resources/app/{payload.exe}"'
    body = f"exec {target} \"$@\"" if info.gui else f"open -a Terminal {target}"
    with open(launcher, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f'#!/bin/sh\nDIR="$(cd "$(dirname "$0")" && pwd)"\n{body}\n')
    os.chmod(launcher, 0o755)
    has_icon = _make_icns(_icon_png(info), os.path.join(resources, f"{info.slug}.icns"))
    publisher = re.sub(r"[^a-z0-9]+", "", (info.publisher or "pydesignstudio").lower()) or "pydesignstudio"
    plist = {"CFBundleName": info.name, "CFBundleDisplayName": info.name,
             "CFBundleIdentifier": f"com.{publisher}.{re.sub(r'[^a-z0-9]+', '', info.slug)}",
             "CFBundleVersion": info.version, "CFBundleShortVersionString": info.version,
             "CFBundleExecutable": info.slug, "CFBundlePackageType": "APPL",
             "LSMinimumSystemVersion": "11.0", "NSHighResolutionCapable": True}
    if has_icon:
        plist["CFBundleIconFile"] = info.slug
    with open(os.path.join(contents, "Info.plist"), "wb") as fh:
        plistlib.dump(plist, fh)


def dmg_tasks(info: AppInfo, payload, work: str, dist: str) -> tuple[list[Task], str]:
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", info.name)
    out = os.path.join(dist, f"{safe_name}-{info.version}-macos.dmg")
    root = os.path.join(work, "dmg-root")
    app_path = os.path.join(root, f"{info.name}.app")

    def build():
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        build_app_bundle(info, payload, app_path)
        os.symlink("/Applications", os.path.join(root, "Applications"))
        os.makedirs(dist, exist_ok=True)
        if os.path.exists(out):
            os.remove(out)

    tasks = [Task("Building the .app bundle", func=build)]
    if payload.qt:
        tasks.append(Task("Adding the Qt frameworks (macdeployqt)", ["macdeployqt", app_path], work))
    tasks.append(Task("Creating the .dmg (hdiutil)", ["hdiutil", "create", "-volname", info.name, "-srcfolder", root,
                                                     "-ov", "-format", "UDZO", out], work))
    return tasks, out


def _vi_version(version: str) -> str:
    nums = [int(n) for n in re.findall(r"\d+", version)[:4]]
    return ".".join(str(n) for n in (nums + [0, 0, 0, 0])[:4])


def summarize(paths: list[str]) -> list[tuple[str, str]]:
    out = []
    for p in paths:
        for match in sorted(glob.glob(p)) or [p]:
            if os.path.isfile(match):
                size = os.path.getsize(match)
                out.append((match, f"{size / 1048576:.1f} MB" if size >= 1048576 else f"{size // 1024} KB"))
    return out
