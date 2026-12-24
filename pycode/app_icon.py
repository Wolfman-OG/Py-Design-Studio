"""The app's own icon, with an option to use your own image (Preferences → Appearance → App icon).

The chosen image is cropped to a centred square, resized, and saved in the app's settings folder:
    <config>/app_icon/custom.png        512×512, used for the window, taskbar/dock and About box
    <config>/app_icon/custom.ico        for Windows shortcuts (Phase 11)
    <config>/app_icon/png/<size>.png    16…512, for Linux app menus and macOS (Phase 11)
"""
import glob
import os

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QIcon, QImage, QImageReader, QImageWriter

RESOURCES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources")
DEFAULT_PNG = os.path.join(RESOURCES, "app_icon.png")
SIZES = (16, 24, 32, 48, 64, 128, 256, 512)
MIN_SIDE = 64
FILTER = "Images (*.png *.jpg *.jpeg *.svg *.ico *.bmp *.webp *.gif)"


def folder(config_dir: str) -> str:
    return os.path.join(config_dir, "app_icon")


def custom_png(config_dir: str) -> str:
    return os.path.join(folder(config_dir), "custom.png")


def current_png(settings, config_dir: str) -> str:
    path = custom_png(config_dir)
    if str(settings.get("appearance.app_icon", "")).startswith("custom") and os.path.isfile(path):
        return path
    return DEFAULT_PNG


def current_icon(settings, config_dir: str) -> QIcon:
    path = current_png(settings, config_dir)
    if path == DEFAULT_PNG:
        return QIcon(DEFAULT_PNG)
    icon = QIcon()
    for f in sorted(glob.glob(os.path.join(folder(config_dir), "png", "*.png"))):
        icon.addFile(f)
    icon.addFile(path)
    return icon


def prepare(source: str, config_dir: str) -> tuple[bool, str]:
    """Turn the user's image into the app's icon files. Returns (ok, message)."""
    reader = QImageReader(source)
    reader.setAutoTransform(True)
    if source.lower().endswith((".svg", ".svgz")):
        size = reader.size()
        if size.isValid() and size.width() > 0 and size.height() > 0:
            scale = 512 / max(size.width(), size.height())
            reader.setScaledSize(QSize(max(1, round(size.width() * scale)), max(1, round(size.height() * scale))))
        else:
            reader.setScaledSize(QSize(512, 512))
    image = reader.read()
    if image.isNull():
        return False, f"That file couldn't be read as an image ({reader.errorString()})."
    side = min(image.width(), image.height())
    if side < MIN_SIDE:
        return False, f"The image is too small ({image.width()}×{image.height()}). Use one at least " \
                      f"{MIN_SIDE}×{MIN_SIDE} pixels (256×256 or larger looks best)."
    square = image.copy(QRect((image.width() - side) // 2, (image.height() - side) // 2, side, side))
    square = square.convertToFormat(QImage.Format_ARGB32)
    big = square.scaled(512, 512, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    out = folder(config_dir)
    os.makedirs(os.path.join(out, "png"), exist_ok=True)
    if not big.save(custom_png(config_dir), "PNG"):
        return False, f"Couldn't save the icon in {out}."
    for s in SIZES:
        big.scaled(s, s, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(os.path.join(out, "png", f"{s}.png"), "PNG")
    if b"ico" in [bytes(f) for f in QImageWriter.supportedImageFormats()]:
        big.scaled(256, 256, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(os.path.join(out, "custom.ico"), "ICO")
    note = ""
    if side < 256:
        note = f" The image is {side}×{side} pixels, so it may look blurry at large sizes."
    if image.width() != image.height():
        note += " It wasn't square, so the middle part was used."
    return True, "Icon updated." + note


def reset(config_dir: str):
    out = folder(config_dir)
    for f in [custom_png(config_dir), os.path.join(out, "custom.ico")] + glob.glob(os.path.join(out, "png", "*.png")):
        try:
            os.remove(f)
        except OSError:
            pass


def apply(app, window, settings, config_dir: str):
    icon = current_icon(settings, config_dir)
    app.setWindowIcon(icon)
    window.setWindowIcon(icon)
    state = str(settings.get("appearance.app_icon", ""))
    if settings.get("appearance.app_icon_applied", None) != state:      # launchers only when it changed
        custom = current_png(settings, config_dir) != DEFAULT_PNG
        update_launchers(current_png(settings, config_dir), custom, config_dir)
        settings.set("appearance.app_icon_applied", state)


# ---- launchers and shortcuts (Phase 11) ------------------------------------------------------------
MARK_CUSTOM = "X-PyDesignStudio-Custom-Icon=true"   # a per-user copy of the system launcher, made for the icon
MARK_APPIMAGE = "X-PyDesignStudio-AppImage=true"    # the launcher the app adds for its AppImage
OLD_MARKS = ("X-PyCode-Custom-Icon=true", "X-PyCode-AppImage=true")   # PyCode 1.0.0's launchers
SLUG = "py-design-studio"


def remove_old_launchers():
    """Delete launchers PyCode 1.0.0 made itself (custom-icon copies, its AppImage entry): the renamed app
    has its own. A pycode.desktop the user made by hand is left alone."""
    path = os.path.join(_user_apps(), "pycode.desktop")
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return False
    if any(mark in text for mark in OLD_MARKS):
        os.remove(path)
        _refresh_menu()
        return True
    return False


def _user_apps() -> str:
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "applications")


def _user_icon(png: str, name: str) -> str:
    folder = os.path.join(os.path.dirname(_user_apps()), "icons", "hicolor", "512x512", "apps")
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, f"{name}.png")
    import shutil
    shutil.copy2(png, dest)
    return dest


def _set_key(lines: list[str], key: str, value: str) -> list[str]:
    out, done, in_main = [], False, False
    for line in lines:
        if line.startswith("["):
            in_main = line.strip() == "[Desktop Entry]"
        if in_main and line.startswith(key + "="):
            line, done = f"{key}={value}", True
        out.append(line)
    if not done:
        idx = next((i + 1 for i, l in enumerate(out) if l.strip() == "[Desktop Entry]"), len(out))
        out.insert(idx, f"{key}={value}")
    return out


def _refresh_menu():
    import shutil
    import subprocess
    tool = shutil.which("update-desktop-database")
    if tool:
        subprocess.run([tool, _user_apps()], capture_output=True)


def update_launchers(png: str, custom: bool = True, config_dir: str = ""):
    """Point the app's own launchers and shortcuts at the current icon."""
    import sys
    try:
        if sys.platform.startswith("win"):
            _update_windows_shortcuts(custom, config_dir)
        elif sys.platform == "darwin":
            _update_mac_bundle(png, custom)
        else:
            _update_linux_launcher(png, custom)
    except OSError:
        pass


def _update_linux_launcher(png: str, custom: bool):
    user_file = os.path.join(_user_apps(), f"{SLUG}.desktop")
    system_file = f"/usr/share/applications/{SLUG}.desktop"
    text = ""
    if os.path.isfile(user_file):
        with open(user_file, encoding="utf-8") as fh:
            text = fh.read()
    lines = text.splitlines()
    if MARK_APPIMAGE in text:                                    # our AppImage launcher: just swap the icon
        lines = _set_key(lines, "Icon", _user_icon(png, f"{SLUG}-custom" if custom else SLUG))
    elif custom:
        if not text:
            if not os.path.isfile(system_file):
                return                                           # not installed (running from source)
            with open(system_file, encoding="utf-8") as fh:
                lines = fh.read().splitlines() + [MARK_CUSTOM]
        elif MARK_CUSTOM not in text:
            return                                               # the user's own launcher: leave it alone
        lines = _set_key(lines, "Icon", _user_icon(png, f"{SLUG}-custom"))
    else:
        if MARK_CUSTOM in text:
            os.remove(user_file)                                 # back to the system launcher
            _refresh_menu()
        return
    os.makedirs(_user_apps(), exist_ok=True)
    with open(user_file, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    _refresh_menu()


def add_appimage_launcher(appimage: str, png: str) -> str:
    """Add the app's AppImage to the app menu (asked once on first start). Returns the launcher path."""
    lines = ["[Desktop Entry]", "Type=Application", "Name=Py Design Studio",
             "Comment=Open-source multi-language IDE", f'Exec="{appimage}" %F', f"Icon={_user_icon(png, SLUG)}",
             "Terminal=false", "Categories=Development;IDE;TextEditor;", f"StartupWMClass={SLUG}", MARK_APPIMAGE]
    os.makedirs(_user_apps(), exist_ok=True)
    path = os.path.join(_user_apps(), f"{SLUG}.desktop")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    _refresh_menu()
    return path


def _update_windows_shortcuts(custom: bool, config_dir: str):
    import subprocess
    import sys
    ico = os.path.join(folder(config_dir), "custom.ico")
    exe = sys.executable if getattr(sys, "frozen", False) else ""
    if not exe:
        return
    location = f"{ico},0" if custom and os.path.isfile(ico) else f"{exe},0"
    script = (
        "$s=New-Object -ComObject WScript.Shell;"
        "$paths=@([Environment]::GetFolderPath('Programs')+'\\Py Design Studio\\Py Design Studio.lnk',"
        "[Environment]::GetFolderPath('Desktop')+'\\Py Design Studio.lnk');"
        "foreach($p in $paths){if(Test-Path $p){$l=$s.CreateShortcut($p);"
        f"$l.IconLocation='{location}';$l.Save()}}}}")
    subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                     creationflags=0x08000000)               # CREATE_NO_WINDOW


def _update_mac_bundle(png: str, custom: bool):
    import subprocess
    import sys
    if not getattr(sys, "frozen", False):
        return
    bundle = os.path.abspath(os.path.join(os.path.dirname(sys.executable), "..", ".."))
    if not bundle.endswith(".app"):
        return
    image = f"$.NSImage.alloc.initWithContentsOfFile('{png}')" if custom else "$()"
    js = f"ObjC.import('AppKit'); $.NSWorkspace.sharedWorkspace.setIconForFileOptions({image}, '{bundle}', 0)"
    subprocess.Popen(["osascript", "-l", "JavaScript", "-e", js])
