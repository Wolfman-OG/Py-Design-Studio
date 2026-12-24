"""Moving over from PyCode 1.0.0 (the app's earlier name).

On the first start of Py Design Studio, the old settings and data folders are moved to the new ones:

    Linux     ~/.config/Py Design Studio               → ~/.config/py-design-studio            (settings)
              ~/.local/share/Py Design Studio          → ~/.local/share/py-design-studio       (extensions, tools)
    Windows   %LOCALAPPDATA%\\Py Design Studio          → %LOCALAPPDATA%\\py-design-studio
              %APPDATA%\\Py Design Studio               → %APPDATA%\\py-design-studio
    macOS     ~/Library/Preferences/Py Design Studio   → ~/Library/Preferences/py-design-studio
              ~/Library/Application Support/Py Design Studio → …/py-design-studio

Everything is kept: settings, installed extensions, downloaded tools, the installation record. Tools that
remember their own folder (Python virtual environments, for example) would break after a move, so the old
folder name is left behind as a link to the new folder (a symlink; a directory junction on Windows).
Paths inside the app's own JSON files are updated.

Nothing happens when the new folders already exist or the old ones don't.
"""
import os
import shutil
import subprocess
import sys

OLD_NAME = "PyCode"
JSON_FILES = ("settings.json", "extensions/state.json", "extensions/install-history.json", "mcp.json")


def _link(old: str, new: str):
    """Leave the old path pointing at the new folder."""
    try:
        if sys.platform.startswith("win"):
            subprocess.run(["cmd", "/c", "mklink", "/J", old, new], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            os.symlink(new, old, target_is_directory=True)
    except OSError:
        pass


def _rewrite_paths(folder: str, old: str, new: str):
    variants = [(old, new), (old.replace("\\", "\\\\"), new.replace("\\", "\\\\")),
                (old.replace("\\", "/"), new.replace("\\", "/"))]
    for rel in JSON_FILES:
        path = os.path.join(folder, *rel.split("/"))
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        changed = text
        for a, b in variants:
            changed = changed.replace(a, b)
        if changed != text:
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(changed)
            os.replace(tmp, path)


def _update_settings(folder: str):
    """The launchers have new names, so a custom app icon is applied to them again on this start; the
    update check follows the renamed GitHub repo."""
    import json
    path = os.path.join(folder, "settings.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return
    changed = isinstance(data.get("appearance"), dict) and data["appearance"].pop("app_icon_applied", None) is not None
    updates = data.get("updates")
    if isinstance(updates, dict) and updates.get("repo") == "Wolfman-OG/PyCode":   # the repo was renamed too
        updates["repo"] = "Wolfman-OG/Py-Design-Studio"
        changed = True
    if changed:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)


def move_folder(new: str, old_name: str = OLD_NAME) -> str:
    """Move <parent>/<old_name> to `new` (if it exists and `new` doesn't). Returns the old path moved, or ""."""
    if not new:
        return ""
    old = os.path.join(os.path.dirname(new), old_name)
    if os.path.normcase(os.path.abspath(old)) == os.path.normcase(os.path.abspath(new)):
        return ""
    if os.path.islink(old) or not os.path.isdir(old) or os.path.exists(new):
        return ""
    try:
        os.makedirs(os.path.dirname(new), exist_ok=True)
        shutil.move(old, new)
    except OSError:
        return ""
    _rewrite_paths(new, old, new)
    _update_settings(new)
    _link(old, new)
    return old


def from_pycode() -> list[str]:
    """Run once at start-up, after the application name is set. Returns the folders that were moved."""
    from PySide6.QtCore import QStandardPaths
    moved = []
    seen = set()
    for loc in (QStandardPaths.AppConfigLocation, QStandardPaths.AppDataLocation,
                QStandardPaths.AppLocalDataLocation):
        new = QStandardPaths.writableLocation(loc)
        if not new or new in seen:
            continue
        seen.add(new)
        old = move_folder(new)
        if old:
            moved.append(f"{old} → {new}")
    if not sys.platform.startswith("win") and sys.platform != "darwin":
        try:
            from pycode import app_icon
            app_icon.remove_old_launchers()
        except OSError:
            pass
    return moved
