# PyInstaller spec for Py Design Studio itself (formerly PyCode). Run through packaging/build.py.
# One folder ("onedir") build: starts fast and lets the installers copy it as-is.
import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))          # noqa: F821 (SPECPATH comes from PyInstaller)
PKG = os.path.join(ROOT, "pycode")
IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"


def tree(rel):
    """Ship a folder of the pycode package as data, keeping its path."""
    return (os.path.join(PKG, rel), os.path.join("pycode", rel))


datas = [
    tree("editor/web"),                     # Monaco editor + the app's editor page
    tree("panels/terminal_web"),            # xterm.js
    tree("resources"),                      # icons
    (os.path.join(PKG, "extensions", "builtin_index.json"), "pycode/extensions"),
    (os.path.join(ROOT, "docs", "user-guide"), "docs/user-guide"),
    (os.path.join(ROOT, "LICENSE"), "."),
    (os.path.join(ROOT, "README.md"), "."),
    (os.path.join(ROOT, "Py Design Studio build guide.md"), "."),
]
# Cloud Build copies these packager source files into your projects, so they ship as files too.
for rel in ["__init__.py", "build/__init__.py", "build/providers.py", "packager/__init__.py", "packager/payload.py",
            "packager/installers.py", "packager/tasks.py", "packager/cli.py"]:
    datas.append((os.path.join(PKG, rel), os.path.join("pycode", os.path.dirname(rel))))
# the final screenshots only (not docs/screenshots/history/), listed one by one
import glob
datas += [(png, "docs/screenshots") for png in sorted(glob.glob(os.path.join(ROOT, "docs", "screenshots", "*.png")))]
datas = [d for d in datas if os.path.exists(d[0])]

hiddenimports = ["keyring.backends", "keyring.backends.SecretService", "keyring.backends.Windows",
                 "keyring.backends.macOS", "keyring.backends.fail"]
if IS_WIN:
    hiddenimports.append("winpty")

a = Analysis(                                                   # noqa: F821
    [os.path.join(ROOT, "run.py")],
    pathex=[ROOT],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization",
              "PySide6.QtQuick3D", "PySide6.QtMultimedia", "PySide6.QtBluetooth", "PySide6.QtSensors",
              "PySide6.QtSerialPort", "PySide6.QtTextToSpeech", "PySide6.QtLocation"],
    noarchive=False,
)
# Leave out Qt parts the app never uses (Qt Quick 3D, QML controls, Qt's own translations):
# saves ~100 MB. Qt WebEngine's English locale stays.
UNUSED = ("Quick3D", "QuickControls2", "QuickDialogs2", "QuickParticles", "QuickTimeline", "QuickShapes",
          "QuickVectorImage", "QuickLayouts", "Qt6Pdf", "Qt6Charts", "Qt6DataVisualization", "Qt6Graphs", "Qt6Multimedia",
          "Qt6SpatialAudio", "Qt6Sensors", "Qt6Scxml", "Qt6StateMachine", "Qt6VirtualKeyboard", "Qt6Location",
          "Qt6ShaderTools", "Qt6Quick3D", "Qt6Test", "Qt6Designer", "Qt6Help", "Qt6Sql", "Qt6TextToSpeech",
          "Qt6RemoteObjects", "Qt6Bluetooth", "Qt6Nfc", "Qt6SerialPort")


def needed(entry):
    dest = entry[0].replace("\\", "/")
    if "/Qt/qml/" in dest or "PySide6/qml/" in dest:
        return False
    if "/Qt/translations/" in dest and not dest.endswith("qtwebengine_locales/en-US.pak"):
        return False
    name = os.path.basename(dest)
    return not any(u in name for u in UNUSED)


a.binaries = [b for b in a.binaries if needed(b)]
a.datas = [d for d in a.datas if needed(d)]
pyz = PYZ(a.pure)                                               # noqa: F821
# Windows needs .ico and macOS needs .icns (PyInstaller can't convert a .png there without Pillow)
icon = os.path.join(PKG, "resources", "app_icon.ico" if IS_WIN else "app_icon.icns" if IS_MAC else "app_icon.png")

exe = EXE(                                                      # noqa: F821
    pyz, a.scripts, [], exclude_binaries=True, name="py-design-studio", console=False, icon=icon,
    upx=False, codesign_identity=None, entitlements_file=None,
)
executables = [exe]
if IS_WIN:
    # A console twin for AI tools (py-design-studio-cli --mcp-bridge) and the command-line packager: Windows only
    # gives programs built for the console reliable stdin/stdout.
    executables.append(EXE(pyz, a.scripts, [], exclude_binaries=True, name="py-design-studio-cli", console=True,  # noqa: F821
                           icon=icon, upx=False))

coll = COLLECT(*executables, a.binaries, a.datas, strip=False, upx=False, name="py-design-studio")  # noqa: F821

if IS_MAC:
    app = BUNDLE(                                               # noqa: F821
        coll, name="Py Design Studio.app", icon=os.path.join(PKG, "resources", "app_icon.icns"),
        bundle_identifier="io.github.wolfman-og.py-design-studio",
        info_plist={"CFBundleShortVersionString": os.environ.get("PYCODE_VERSION", "0.0.0"),
                    "CFBundleVersion": os.environ.get("PYCODE_VERSION", "0.0.0"),
                    "NSHighResolutionCapable": True, "LSMinimumSystemVersion": "11.0"},
    )
