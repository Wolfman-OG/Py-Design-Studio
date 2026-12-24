"""Build the app folder ("payload") that goes inside an installer.

For each language and target OS this decides whether it can be built here, and
returns the tasks that produce a ready-to-run folder in build/package/<os>/app.

  Python      PyInstaller (on the same OS only)          self-contained
  C / C++     gcc/g++/clang · MinGW-w64 cross (Windows)  static on Windows; Qt via windeployqt/macdeployqt
  C#          dotnet publish --self-contained (any OS, from any OS)
  Java        jpackage app image with its own Java runtime (same OS only)
  JavaScript  Bun --compile (any OS, from any OS) · Electron via electron-builder (same OS)
  PHP         project files + launcher (Linux .deb, needs php-cli)
  Assembly    NASM build (same OS; the source is OS-specific)
  COBOL       cobc (Linux)
"""
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field

from pycode.build import providers as pv
from pycode.packager.tasks import PackagingError, Task

HOST = pv.OS_NAME                  # "linux" | "windows" | "macos"
EXCLUDE = {".git", ".venv", "venv", "env", "node_modules", "build", "dist", "__pycache__", ".pycode", ".py-design-studio", ".idea", ".vscode"}


class Unavailable(Exception):
    """This language/target can't be packaged here. cloud=True means Cloud Build (Phase 7) can do it."""

    def __init__(self, reason: str, cloud: bool = False, needs: list[str] | None = None):
        super().__init__(reason)
        self.reason = reason
        self.cloud = cloud
        self.needs = needs or []      # extension ids that would make it possible


@dataclass
class Payload:
    tasks: list[Task]
    app_dir: str                      # folder that becomes /opt/<slug> or Program Files\<App>
    exe: str                          # launcher, relative to app_dir
    self_contained: bool = True       # True = no system libraries needed (no .deb Depends)
    deb_depends: list[str] = field(default_factory=list)
    deb_recommends: list[str] = field(default_factory=list)
    finished_installers: list[str] = field(default_factory=list)   # Electron: installers made by electron-builder
    notes: list[str] = field(default_factory=list)
    appimage_ok: bool = True          # False when the app needs system packages (e.g. PHP)
    mac_app: str = ""                 # a ready-made macOS .app (PyInstaller --windowed, jpackage)
    qt: bool = False                  # Qt app: run macdeployqt on the .app


# ---- helpers -------------------------------------------------------------------
def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except OSError:
        return ""


def _need(tool: str, ext_id: str, extra, label: str = ""):
    if not pv.which(tool, extra):
        raise Unavailable(f"needs {label or tool}", needs=[ext_id])


def _fresh(path: str):
    def run():
        shutil.rmtree(path, ignore_errors=True)
        os.makedirs(path, exist_ok=True)
    return run


def detect_gui(folder: str, lang: str) -> bool:
    """Best guess: is this a desktop GUI app (menu entry, no terminal) or a console app?"""
    patterns = {
        "python": r"^\s*(?:from|import)\s+(PySide6|PySide2|PyQt[56]|tkinter|wx|kivy|customtkinter|flet)\b",
        "java": r"import\s+(javax\.swing|java\.awt|javafx)",
        "csharp": r"Avalonia|System\.Windows\.Forms|<OutputType>WinExe",
        "cpp": r"find_package\s*\(\s*Qt[56]|#include\s*<Q[A-Z]|gtk",
        "c": r"#include\s*<gtk/",
    }
    if lang == "javascript":
        return "electron" in _read(os.path.join(folder, "package.json"))
    pattern = patterns.get(lang)
    if not pattern:
        return False
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in EXCLUDE]
        for name in files:
            if name.endswith((".py", ".java", ".cs", ".csproj", ".cpp", ".cc", ".h", ".hpp", ".c", ".txt")):
                if re.search(pattern, _read(os.path.join(root, name)), re.M):
                    return True
    return False


def linux_depends(binary: str) -> list[str]:
    """Debian packages providing the shared libraries a Linux program uses (via ldd + dpkg -S)."""
    if HOST != "linux" or not shutil.which("dpkg") or not os.path.isfile(binary):
        return []
    try:
        out = subprocess.run(["ldd", binary], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    libs = re.findall(r"=>\s+(/\S+)", out)
    packages = set()
    for lib in libs:
        real = os.path.realpath(lib)
        for path in (lib, real):
            try:
                found = subprocess.run(["dpkg", "-S", path], capture_output=True, text=True, timeout=30).stdout
            except (OSError, subprocess.SubprocessError):
                continue
            if found:
                packages.add(found.split(":", 1)[0].split(",")[0].strip())
                break
    return sorted(packages)


# ---- entry point ---------------------------------------------------------------
def make_payload(folder: str, target: str, slug: str, gui: bool, extra: list[str], icon: str = "") -> Payload:
    """target = 'linux', 'windows' or 'macos'. Raises Unavailable if it can't be built here."""
    lang = pv.pick_language(folder, None)
    if lang is None:
        raise Unavailable("no supported project found in this folder")
    stage = os.path.join(folder, "build", "package", target)
    builders = {"python": _python, "c": _c_cpp, "cpp": _c_cpp, "csharp": _csharp, "java": _java,
                "javascript": _javascript, "typescript": _javascript, "php": _php,
                "assembly": _assembly, "cobol": _cobol}
    return builders[lang](folder, target, slug, gui, extra, stage, lang, icon)


# ---- Python ---------------------------------------------------------------------
def _python(folder, target, slug, gui, extra, stage, lang, icon):
    if target != HOST:
        raise Unavailable(f"Python apps are packaged with PyInstaller on {'macOS' if target == 'macos' else target.title()} itself",
                          cloud=True)
    plan = pv.make_plan(folder, None, extra)
    entry = os.path.join(folder, plan.target)
    base = "python" if HOST == "windows" else "python3"
    vpy = pv.venv_python(folder)
    tasks = []
    if not vpy:
        tasks.append(Task("Creating a virtual environment (.venv)", [base, "-m", "venv", ".venv"], folder))
        vpy = os.path.join(folder, ".venv", "Scripts", "python.exe") if HOST == "windows" else os.path.join(folder, ".venv", "bin", "python")
    if os.path.isfile(os.path.join(folder, "requirements.txt")):
        tasks.append(Task("Installing requirements", [vpy, "-m", "pip", "install", "-q", "-r", "requirements.txt"], folder))
    tasks.append(Task("Installing PyInstaller", [vpy, "-m", "pip", "install", "-q", "pyinstaller"], folder))
    work = os.path.join(folder, "build", "pyinstaller")
    args = [vpy, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--name", slug,
            "--distpath", stage, "--workpath", work, "--specpath", work]
    if gui:
        args.append("--windowed")
    if icon and HOST == "windows" and icon.lower().endswith(".ico"):
        args += ["--icon", icon]
    for src, dest in _form_files(folder):            # Phase 12: Qt Designer forms and style sheets
        args += ["--add-data", f"{src}{os.pathsep}{dest}"]
    args.append(entry)
    tasks.insert(0, Task("Preparing", func=_fresh(stage)))
    tasks.append(Task("Bundling with PyInstaller", args, folder))
    exe = slug + (".exe" if target == "windows" else "")
    mac_app = os.path.join(stage, slug + ".app") if target == "macos" and gui else ""
    return Payload(tasks, os.path.join(stage, slug), exe, mac_app=mac_app,
                   notes=["PyInstaller bundles Python and your libraries, so users don't need Python installed."])


# ---- C / C++ ----------------------------------------------------------------------
def _c_cpp(folder, target, slug, gui, extra, stage, lang, icon):
    app = os.path.join(stage, "app")
    cmake = os.path.isfile(os.path.join(folder, "CMakeLists.txt"))
    qt = cmake and re.search(r"find_package\s*\(\s*Qt[56]", _read(os.path.join(folder, "CMakeLists.txt")))
    exe_name = slug + (".exe" if target == "windows" else "")
    tasks = [Task("Preparing", func=_fresh(app))]

    if target == "windows" and HOST != "windows":
        if qt:
            raise Unavailable("Qt for Windows can't be cross-compiled here", cloud=True)
        prefix = "x86_64-w64-mingw32-"
        _need(prefix + "g++", "mingw-w64", extra, "the MinGW-w64 cross-compiler")
        cc, cxx = prefix + "gcc", prefix + "g++"
    elif target != HOST:
        label = {"macos": "macOS"}.get(target, target.title())
        raise Unavailable(f"{lang.upper() if lang == 'c' else 'C++'} for {label} must be built on {label}", cloud=True)
    else:
        cc, cxx = "gcc", "g++"
        _need(cxx, "c-cpp", extra, "g++")

    static = ["-static", "-static-libgcc", "-static-libstdc++"] if target == "windows" else []
    if cmake:
        _need("cmake", "cmake", extra, "CMake")
        bdir = os.path.join("build", f"release-{target}")
        conf = ["cmake", "-S", ".", "-B", bdir, "-DCMAKE_BUILD_TYPE=Release"]
        if pv.which("ninja", extra):
            conf += ["-G", "Ninja"]
        if target == "windows" and HOST != "windows":
            conf += ["-DCMAKE_SYSTEM_NAME=Windows", f"-DCMAKE_C_COMPILER={cc}", f"-DCMAKE_CXX_COMPILER={cxx}",
                     "-DCMAKE_EXE_LINKER_FLAGS=-static -static-libgcc -static-libstdc++"]
        target_name = pv._cmake_target(os.path.join(folder, "CMakeLists.txt"))
        tasks += [Task("Configuring (CMake, Release)", conf, folder),
                  Task("Building (CMake, Release)", ["cmake", "--build", bdir, "--config", "Release"], folder)]

        def copy_exe():
            suffix = ".exe" if target == "windows" else ""
            for cand in (os.path.join(folder, bdir, target_name + suffix),
                         os.path.join(folder, bdir, "Release", target_name + suffix)):
                if os.path.isfile(cand):
                    shutil.copy2(cand, os.path.join(app, exe_name))
                    return
            raise PackagingError(f"Couldn't find the built program {target_name}{suffix} in {bdir}")

        tasks.append(Task("Copying the program", func=copy_exe))
    else:
        plan = pv.make_plan(folder, None, extra)
        is_cpp = plan.language == "C++"
        srcs = pv._files(folder, pv.CPP_EXT) if is_cpp else pv._files(folder, pv.C_EXT)
        flags = (["-std=c++17"] if is_cpp else ["-std=c11"]) + ["-O2", "-s"]
        if os.path.isdir(os.path.join(folder, "include")):
            flags.append("-Iinclude")
        libs = [] if is_cpp else ["-lm"]
        compiler = cxx if is_cpp else cc
        tasks.append(Task(f"Compiling (Release, {compiler})",
                          [compiler, *flags, *srcs, "-o", os.path.join(app, exe_name), *static, *libs], folder))

    if qt and target == "windows" and HOST == "windows":
        tasks.append(Task("Adding the Qt libraries (windeployqt)",
                          ["windeployqt", "--release", "--no-translations", os.path.join(app, exe_name)], folder))
    payload = Payload(tasks, app, exe_name, self_contained=target != "linux", qt=bool(qt))
    if target == "linux":
        def deps():
            payload.deb_depends[:] = linux_depends(os.path.join(app, exe_name))
        tasks.append(Task("Finding the libraries it needs", func=deps))
    return payload


# ---- C# ---------------------------------------------------------------------------
def _csharp(folder, target, slug, gui, extra, stage, lang, icon):
    _need("dotnet", "dotnet", extra, "the .NET SDK")
    plan = pv.make_plan(folder, None, extra)
    project = plan.target
    rid = {"linux": "linux-x64", "windows": "win-x64", "macos": "osx-arm64"}[target]
    app = os.path.join(stage, "app")
    text = _read(os.path.join(folder, project))
    m = re.search(r"<AssemblyName>([^<]+)</AssemblyName>", text)
    assembly = m.group(1) if m else os.path.splitext(os.path.basename(project))[0]
    exe = assembly + (".exe" if target == "windows" else "")
    tasks = [Task("Preparing", func=_fresh(app)),
             Task(f"dotnet publish ({rid}, self-contained, single file)",
                  ["dotnet", "publish", project, "-c", "Release", "-r", rid, "--self-contained", "true",
                   "-p:PublishSingleFile=true", "-p:IncludeNativeLibrariesForSelfExtract=true", "--nologo", "-o", app],
                  folder)]
    return Payload(tasks, app, exe, notes=[".NET is bundled, so users don't need it installed."])


# ---- Java --------------------------------------------------------------------------
FORM_TYPES = (".ui", ".qss", ".qrc")


def _form_files(folder: str) -> list[tuple[str, str]]:
    """Form files to bundle with a Python app: (file, folder inside the bundle)."""
    out = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in pv.SKIP and d not in ("build", "dist") and not d.startswith(".")]
        for name in files:
            if name.lower().endswith(FORM_TYPES):
                rel = os.path.relpath(root, folder)
                out.append((os.path.join(root, name), "." if rel == "." else rel))
    return out


def _java(folder, target, slug, gui, extra, stage, lang, icon):
    if target != HOST:
        raise Unavailable(f"Java apps are packaged with jpackage on {'macOS' if target == 'macos' else target.title()} itself",
                          cloud=True)
    _need("jpackage", "jdk", extra, "jpackage (part of the JDK)")
    names = {n.lower() for n in os.listdir(folder)}
    javafx = pv.uses_javafx(folder, pv._java_files(folder))
    if javafx:
        if target != "linux":
            raise Unavailable("JavaFX apps can be packaged as a Linux .deb for now (Windows and macOS: later)")
        if not pv.javafx_lib(extra):
            raise Unavailable("install the JavaFX extension first")
    jar_dir = os.path.join(folder, "build", "package", "jar")
    tasks = [Task("Preparing", func=_fresh(jar_dir)), Task("Cleaning", func=_fresh(stage))]
    main_class = None
    sources = pv._java_files(folder)
    for f in sources:
        main_class = pv._java_main_class(os.path.join(folder, f))
        if main_class:
            break
    if not main_class:
        raise Unavailable("no class with a main method found")
    if "pom.xml" in names:
        tasks.append(Task("mvn package", ["mvn", "-q", "-B", "package", "-DskipTests"], folder))
        built = os.path.join(folder, "target")
    elif names & {"build.gradle", "build.gradle.kts"}:
        gradle = "./gradlew" if "gradlew" in names else "gradle"
        tasks.append(Task("gradle jar", [gradle, "-q", "jar"], folder))
        built = os.path.join(folder, "build", "libs")
    else:
        classes = os.path.join(jar_dir, "classes")
        fx = []
        if javafx:
            fx = ["--module-path", pv.javafx_lib(extra), "--add-modules", pv.JAVAFX_MODULES]
        resources = pv.java_resources(folder, sources)
        tasks += [Task("Compiling", ["javac", "-encoding", "UTF-8", *fx, "-d", classes, *sources], folder),
                  Task("Copying forms and resources", func=lambda: pv.copy_resources(folder, resources, classes)),
                  Task("Creating the .jar", ["jar", "--create", "--file", os.path.join(jar_dir, f"{slug}.jar"),
                                             "--main-class", main_class, "-C", classes, "."], folder)]
        built = None

    def collect_jar():
        if built is None:
            shutil.rmtree(os.path.join(jar_dir, "classes"), ignore_errors=True)
            return
        jars = [j for j in os.listdir(built) if j.endswith(".jar") and not j.endswith(("-sources.jar", "-javadoc.jar"))]
        if not jars:
            raise PackagingError(f"No .jar found in {built}")
        newest = max(jars, key=lambda j: os.path.getmtime(os.path.join(built, j)))
        shutil.copy2(os.path.join(built, newest), os.path.join(jar_dir, f"{slug}.jar"))

    tasks.append(Task("Collecting the .jar", func=collect_jar))
    args = ["jpackage", "--type", "app-image", "--input", jar_dir, "--main-jar", f"{slug}.jar",
            "--main-class", main_class, "--name", slug, "--dest", stage]
    if target == "windows" and not gui:
        args.append("--win-console")
    if javafx:                                       # JavaFX comes from Linux's openjfx package
        args += ["--java-options", f"--module-path /usr/share/openjfx/lib --add-modules {pv.JAVAFX_MODULES}"]
    tasks.append(Task("jpackage (bundling a Java runtime)", args, folder))
    if target == "macos":
        return Payload(tasks, os.path.join(stage, slug + ".app"), "", mac_app=os.path.join(stage, slug + ".app"),
                       notes=["A Java runtime is bundled, so users don't need Java installed."])
    exe = f"{slug}.exe" if target == "windows" else os.path.join("bin", slug)
    if javafx:
        return Payload(tasks, os.path.join(stage, slug), exe, deb_depends=["openjfx"], appimage_ok=False,
                       notes=["A Java runtime is bundled; JavaFX comes from the openjfx package (installed with the .deb)."])
    return Payload(tasks, os.path.join(stage, slug), exe,
                   notes=["A Java runtime is bundled, so users don't need Java installed."])


# ---- JavaScript / TypeScript ---------------------------------------------------------
def _javascript(folder, target, slug, gui, extra, stage, lang, icon):
    pkg_path = os.path.join(folder, "package.json")
    pkg = {}
    if os.path.isfile(pkg_path):
        try:
            pkg = json.load(open(pkg_path, encoding="utf-8"))
        except (OSError, ValueError):
            pkg = {}
    deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
    if "electron" in deps:
        if target != HOST:
            raise Unavailable(f"Electron installers for {'macOS' if target == 'macos' else target.title()} are built there",
                              cloud=True)
        _need("npx", "nodejs", extra, "Node.js / npm")
        tasks = []
        if not os.path.isdir(os.path.join(folder, "node_modules")):
            tasks.append(Task("npm install", pv.tool_argv("npm", "install"), folder))
        out = os.path.join(folder, "build", "package", "electron")
        os_args = {"linux": ["--linux", "deb", "AppImage"], "windows": ["--win", "nsis"], "macos": ["--mac", "dmg"]}[target]
        tasks += [Task("Cleaning", func=_fresh(out)),
                  Task(f"electron-builder ({' '.join(os_args)})",
                       pv.tool_argv("npx", "--yes", "electron-builder", *os_args,
                                    "--publish", "never", f"-c.directories.output={out}"), folder)]
        payload = Payload(tasks, out, "", notes=["Electron apps are packaged by electron-builder."])

        def collect():
            payload.finished_installers[:] = [os.path.join(out, f) for f in os.listdir(out)
                                              if f.endswith((".deb", ".AppImage", ".exe", ".dmg"))]
        tasks.append(Task("Collecting installers", func=collect))
        return payload
    _need("bun", "bun", extra, "Bun (compiles JavaScript into a single program)")
    plan = pv.make_plan(folder, None, extra)
    entry = plan.target if os.path.isfile(os.path.join(folder, plan.target)) else (pkg.get("main") or "")
    if not entry or not os.path.isfile(os.path.join(folder, entry)):
        raise Unavailable("couldn't find the entry file (main.js / index.ts)")
    app = os.path.join(stage, "app")
    exe = slug + (".exe" if target == "windows" else "")
    bun_target = {"linux": "bun-linux-x64", "windows": "bun-windows-x64", "macos": "bun-darwin-arm64"}[target]
    tasks = [Task("Preparing", func=_fresh(app))]
    if pkg.get("dependencies") and not os.path.isdir(os.path.join(folder, "node_modules")):
        tasks.append(Task("bun install", ["bun", "install"], folder))
    tasks.append(Task(f"bun build --compile ({bun_target})",
                      ["bun", "build", "--compile", "--minify", f"--target={bun_target}", entry,
                       "--outfile", os.path.join(app, exe)], folder))
    return Payload(tasks, app, exe, notes=["Bun compiles the app into one program; no Node.js needed."])


# ---- PHP ------------------------------------------------------------------------------
def _php(folder, target, slug, gui, extra, stage, lang, icon):
    if target != "linux":
        raise Unavailable(f"PHP packaging for {'macOS' if target == 'macos' else 'Windows'} isn't available yet "
                          "(it needs a bundled PHP runtime)")
    app = os.path.join(stage, "app")
    plan = pv.make_plan(folder, None, extra)
    web = bool(plan.open_url)

    def copy():
        shutil.rmtree(app, ignore_errors=True)
        shutil.copytree(folder, app, ignore=shutil.ignore_patterns(*EXCLUDE))
        if web:
            docroot = "public" if os.path.isfile(os.path.join(app, "public", "index.php")) else "."
            script = ("#!/bin/sh\nDIR=\"$(dirname \"$(readlink -f \"$0\")\")\"\nPORT=${PORT:-8000}\n"
                      f"echo \"Starting {slug} on http://127.0.0.1:$PORT (Ctrl+C to stop)\"\n"
                      "(sleep 1; xdg-open \"http://127.0.0.1:$PORT\" >/dev/null 2>&1) &\n"
                      f"exec php -S 127.0.0.1:$PORT -t \"$DIR/{docroot}\"\n")
        else:
            entry = plan.target if plan.target.endswith(".php") else "index.php"
            script = f"#!/bin/sh\nDIR=\"$(dirname \"$(readlink -f \"$0\")\")\"\nexec php \"$DIR/{entry}\" \"$@\"\n"
        path = os.path.join(app, "run.sh")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(script)
        os.chmod(path, 0o755)

    return Payload([Task("Copying the project files", func=copy)], app, "run.sh", self_contained=False,
                   deb_depends=["php-cli"], appimage_ok=False,
                   notes=["The .deb depends on php-cli, which installs PHP automatically."])


# ---- Assembly / COBOL ---------------------------------------------------------------------
def _assembly(folder, target, slug, gui, extra, stage, lang, icon):
    if target != HOST:
        raise Unavailable("assembly source is written for one OS; create the project on that OS", cloud=False)
    plan = pv.make_plan(folder, None, extra)
    app = os.path.join(stage, "app")
    exe = slug + (".exe" if target == "windows" else "")
    tasks = [Task("Preparing", func=_fresh(app))]
    for step in plan.build:
        tasks.append(Task(step.title, step.argv, step.cwd))
    built = plan.run.strip("'\"").replace("./", "", 1)

    def copy():
        os.makedirs(app, exist_ok=True)
        shutil.copy2(os.path.join(folder, built), os.path.join(app, exe))
    tasks.insert(1, Task("Creating build folder", func=lambda: os.makedirs(os.path.join(folder, "build"), exist_ok=True)))
    tasks.append(Task("Copying the program", func=copy))
    payload = Payload(tasks, app, exe, self_contained=False)
    tasks.append(Task("Finding the libraries it needs",
                      func=lambda: payload.deb_depends.extend(linux_depends(os.path.join(app, exe)))))
    return payload


def _cobol(folder, target, slug, gui, extra, stage, lang, icon):
    if target != HOST or target != "linux":
        raise Unavailable("COBOL packaging is available for Linux only")
    _need("cobc", "cobol", extra, "GnuCOBOL")
    plan = pv.make_plan(folder, None, extra)
    app = os.path.join(stage, "app")
    main = plan.target
    others = [s for s in pv._files(folder, pv.COBOL_EXT, 100) if s != main]
    tasks = [Task("Preparing", func=_fresh(app)),
             Task("Compiling (GnuCOBOL, optimised)", ["cobc", "-x", "-O2", "-o", os.path.join(app, slug), main, *others], folder)]
    payload = Payload(tasks, app, slug, self_contained=False)
    tasks.append(Task("Finding the libraries it needs",
                      func=lambda: payload.deb_depends.extend(linux_depends(os.path.join(app, slug)))))
    return payload


if __name__ == "__main__":   # quick manual check: python -m pycode.packager.payload <folder>
    print(make_payload(sys.argv[1], HOST, "app", False, []))
