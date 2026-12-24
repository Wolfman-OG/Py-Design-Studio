"""Work out how to build and run a project or file.

Python, C, C++ (gcc/g++ or CMake), JavaScript (Node.js / npm / Bun / Deno),
C# (.NET), Java (javac, Maven, Gradle), PHP (CLI or built-in web server),
Assembly (NASM, per OS) and COBOL (GnuCOBOL).
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass, field


IS_WINDOWS = sys.platform.startswith("win")
EXE = ".exe" if IS_WINDOWS else ""
SKIP = {".git", ".venv", "venv", "env", "node_modules", "build", "dist", "__pycache__", ".pycode", ".py-design-studio"}
CPP_EXT = (".cpp", ".cc", ".cxx")
C_EXT = (".c",)
PY_EXT = (".py", ".pyw")
JS_EXT = (".js", ".mjs", ".cjs")
TS_EXT = (".ts", ".mts", ".tsx")
CS_EXT = (".cs",)
JAVA_EXT = (".java",)
PHP_EXT = (".php",)
ASM_EXT = (".asm", ".nasm", ".s")
COBOL_EXT = (".cob", ".cbl")
OS_NAME = "windows" if IS_WINDOWS else ("macos" if sys.platform == "darwin" else "linux")


class NotSupportedYet(Exception):
    def __init__(self, language: str, phase: int):
        super().__init__(f"Build & Run for {language} arrives in Phase {phase}.")
        self.language = language
        self.phase = phase


class NothingToRun(Exception):
    pass


@dataclass
class Step:
    argv: list[str]
    cwd: str
    title: str
    mkdir: str = ""          # folder to create before this step
    func: object = None      # Phase 12: a quick built-in step (copy forms, check form files) instead of argv


@dataclass
class Plan:
    language: str                    # display name
    ext_id: str                      # extension that provides the tools
    cwd: str                         # project folder (or the file's folder)
    build: list[Step] = field(default_factory=list)
    compiled: bool = False           # Run builds first when True
    run: str = ""                    # command typed into the terminal
    run_resolver: object = None      # callable returning the run command after a build
    needs: list[str] = field(default_factory=list)   # programs that must exist
    setup_prompt: str = ""
    setup_command: str = ""
    setup_run: str = ""              # run command to use after the setup (e.g. the new venv's python)
    clean_dir: str = ""
    clean_dirs: list[str] = field(default_factory=list)
    target: str = ""                 # what is being built/run, for messages
    open_url: str = ""               # opened in the browser after Run (web servers)


# ---- helpers -----------------------------------------------------------------
def which(name: str, extra: list[str] | None = None) -> str | None:
    path = os.pathsep.join((extra or []) + [os.environ.get("PATH", "")])
    return shutil.which(name, path=path)


def quote(arg: str) -> str:
    return subprocess.list2cmdline([arg]) if IS_WINDOWS else shlex.quote(arg)


def shell_join(argv: list[str]) -> str:
    return " ".join(quote(a) for a in argv)


def tool_argv(tool: str, *args) -> list[str]:
    """npm/npx are .cmd scripts on Windows and must go through cmd."""
    if IS_WINDOWS and tool in ("npm", "npx"):
        return ["cmd", "/c", tool, *args]
    return [tool, *args]


def _files(folder: str, exts: tuple, limit: int = 300) -> list[str]:
    """Source files in the folder root and src/ (not recursive beyond that)."""
    found = []
    for sub in ("", "src"):
        base = os.path.join(folder, sub)
        if os.path.isdir(base):
            for name in sorted(os.listdir(base)):
                if name.lower().endswith(exts) and os.path.isfile(os.path.join(base, name)):
                    found.append(os.path.join(sub, name) if sub else name)
                    if len(found) >= limit:
                        return found
    return found


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_.")
    return cleaned or "app"


def venv_python(folder: str) -> str | None:
    for venv in (".venv", "venv", "env"):
        candidate = os.path.join(folder, venv, "Scripts", "python.exe") if IS_WINDOWS \
            else os.path.join(folder, venv, "bin", "python")
        if os.path.isfile(candidate):
            return candidate
    return None


# ---- language detection -----------------------------------------------------
def _has(folder: str, exts: tuple) -> bool:
    return bool(_files(folder, exts, 1))


def pick_language(folder: str, file: str | None) -> str | None:
    if file:
        ext = os.path.splitext(file)[1].lower()
        by_ext = {PY_EXT: "python", CPP_EXT + (".hpp", ".hh", ".hxx"): "cpp", C_EXT: "c", JS_EXT: "javascript",
                  TS_EXT: "typescript", CS_EXT + (".csproj",): "csharp", JAVA_EXT: "java", PHP_EXT: "php",
                  ASM_EXT: "assembly", COBOL_EXT + (".cpy",): "cobol"}
        for exts, lang in by_ext.items():
            if ext in exts:
                return lang
        if ext == ".h":
            return "cpp" if _files(os.path.dirname(file), CPP_EXT, 1) else "c"
    if folder:
        names = {n.lower() for n in os.listdir(folder)} if os.path.isdir(folder) else set()
        if "cmakelists.txt" in names:
            return "cpp"
        if any(n.endswith((".sln", ".csproj")) for n in names):
            return "csharp"
        if names & {"pom.xml", "build.gradle", "build.gradle.kts"}:
            return "java"
        if names & {"deno.json", "deno.jsonc"}:
            return "typescript" if _has(folder, TS_EXT) else "javascript"
        if "package.json" in names:
            return "javascript"
        if names & {"composer.json", "artisan", "index.php"} or os.path.isfile(os.path.join(folder, "public", "index.php")):
            return "php"
        if names & {"main.py", "app.py", "requirements.txt", "pyproject.toml", "setup.py"}:
            return "python"
        for exts, lang in ((CPP_EXT, "cpp"), (C_EXT, "c"), (CS_EXT, "csharp"), (JAVA_EXT, "java"),
                           (PHP_EXT, "php"), (ASM_EXT, "assembly"), (COBOL_EXT, "cobol"),
                           (PY_EXT, "python"), (JS_EXT, "javascript"), (TS_EXT, "typescript")):
            if _has(folder, exts):
                return lang
    return None


def make_plan(folder: str, file: str | None, extra: list[str] | None = None) -> Plan:
    """folder = open project folder ('' if none). file = active editor file (may be None)."""
    if file and not folder:
        folder = os.path.dirname(file)
    elif file and folder and not os.path.abspath(file).startswith(os.path.abspath(folder) + os.sep):
        folder = os.path.dirname(file)   # a file from outside the project: build it on its own
    lang = pick_language(folder, file)
    if lang == "python":
        return _python(folder, file, extra)
    if lang in ("c", "cpp"):
        return _c_cpp(folder, file, lang, extra)
    if lang in ("javascript", "typescript"):
        return _javascript(folder, file, extra, typescript=lang == "typescript")
    if lang == "csharp":
        return _csharp(folder, file, extra)
    if lang == "java":
        return _java(folder, file, extra)
    if lang == "php":
        return _php(folder, file, extra)
    if lang == "assembly":
        return _assembly(folder, file, extra)
    if lang == "cobol":
        return _cobol(folder, file, extra)
    raise NothingToRun("Open a file or project in a supported language (Python, C, C++, C#, Java, "
                       "JavaScript, TypeScript, PHP, Assembly or COBOL) to build and run it.")


# ---- Python -------------------------------------------------------------------
def _python(folder: str, file: str | None, extra) -> Plan:
    base = "python" if IS_WINDOWS else "python3"
    interp = venv_python(folder)
    target = file if file and file.lower().endswith(PY_EXT) else None
    if not target:
        for name in ("main.py", "app.py", "__main__.py", "run.py"):
            if os.path.isfile(os.path.join(folder, name)):
                target = os.path.join(folder, name)
                break
    if not target:
        py = _files(folder, PY_EXT, 1)
        if not py:
            raise NothingToRun("No Python file to run. Add a main.py or open a .py file.")
        target = os.path.join(folder, py[0])
    rel = os.path.relpath(target, folder)
    plan = Plan("Python", "python", folder, target=rel, needs=[interp or base])
    py = interp or base
    exclude = r"(^|[\\/])(\.venv|venv|env|node_modules|build|dist)([\\/]|$)"
    plan.build = [Step([py, "-m", "compileall", "-q", "-x", exclude, "."], folder, "Checking Python files")]
    ui_files = [os.path.join(r, f) for r, d, fs in os.walk(folder) if not any(x in r for x in (".venv", "build", "dist"))
                for f in fs if f.endswith(".ui")][:200]
    if ui_files:
        plan.build.append(Step(["(check)", f"{len(ui_files)} form(s)"], folder, "Checking Qt Designer forms",
                               func=lambda: check_forms(ui_files)))
    plan.run = shell_join([py, rel])
    req = os.path.join(folder, "requirements.txt")
    if not interp and os.path.isfile(req):
        venv_py = os.path.join(".venv", "Scripts", "python.exe") if IS_WINDOWS else os.path.join(".venv", "bin", "python")
        plan.setup_prompt = ("This project has a requirements.txt but no virtual environment.\n\n"
                             "Create one (.venv) and install the requirements before running?")
        plan.setup_command = f"{quote(base)} -m venv .venv && {quote(venv_py)} -m pip install -r requirements.txt"
        plan.setup_run = shell_join([venv_py, rel])
    return plan


# ---- C / C++ -----------------------------------------------------------------
def _cmake_target(cmake_file: str) -> str:
    try:
        text = open(cmake_file, encoding="utf-8", errors="ignore").read()
    except OSError:
        return "app"
    project = re.search(r"project\s*\(\s*([A-Za-z0-9_.-]+)", text, re.I)
    m = re.search(r"(?:qt_add_executable|add_executable)\s*\(\s*([^\s)]+)", text, re.I)
    name = m.group(1) if m else (project.group(1) if project else "app")
    if "${PROJECT_NAME}" in name and project:
        name = name.replace("${PROJECT_NAME}", project.group(1))
    return name


def _c_cpp(folder: str, file: str | None, lang: str, extra) -> Plan:
    cmake_file = os.path.join(folder, "CMakeLists.txt")
    if os.path.isfile(cmake_file):
        plan = Plan("C++ (CMake)", "cmake", folder, compiled=True, needs=["cmake"], clean_dir="build")
        gen = []
        if not os.path.isfile(os.path.join(folder, "build", "CMakeCache.txt")):
            if which("ninja", extra):
                gen = ["-G", "Ninja"]
            elif IS_WINDOWS and which("mingw32-make", extra):
                gen = ["-G", "MinGW Makefiles"]
        plan.build = [Step(["cmake", "-S", ".", "-B", "build", "-DCMAKE_BUILD_TYPE=Debug", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON", *gen], folder, "Configuring (CMake)"),
                      Step(["cmake", "--build", "build"], folder, "Building (CMake)")]
        name = _cmake_target(cmake_file)
        plan.target = name

        def resolve():
            for rel in (os.path.join("build", name + EXE), os.path.join("build", "Debug", name + EXE)):
                if os.path.isfile(os.path.join(folder, rel)):
                    return quote(rel if IS_WINDOWS else "./" + rel)
            return ""

        plan.run_resolver = resolve
        return plan

    if file and file.lower().endswith(CPP_EXT + C_EXT) and not _files(folder, CPP_EXT + C_EXT, 2)[1:]:
        sources = [os.path.relpath(file, folder)]
    else:
        sources = _files(folder, CPP_EXT) if lang == "cpp" or _files(folder, CPP_EXT, 1) else []
        if not sources:
            sources = _files(folder, C_EXT)
        if not sources and file:
            sources = [os.path.relpath(file, folder)]
    if not sources:
        raise NothingToRun("No C or C++ source files found.")
    is_cpp = any(s.lower().endswith(CPP_EXT) for s in sources)
    if is_cpp:
        sources = [s for s in sources if s.lower().endswith(CPP_EXT)]
    compiler = "g++" if is_cpp else "gcc"
    name = _safe_name(os.path.basename(os.path.abspath(folder)) if len(sources) > 1 or not file
                      else os.path.splitext(os.path.basename(sources[0]))[0])
    out = os.path.join("build", name + EXE)
    flags = ["-std=c++17"] if is_cpp else ["-std=c11"]
    flags += ["-Wall", "-Wextra", "-g"]
    if os.path.isdir(os.path.join(folder, "include")):
        flags.append("-Iinclude")
    libs = [] if is_cpp else ["-lm"]
    plan = Plan("C++" if is_cpp else "C", "c-cpp", folder, compiled=True, needs=[compiler],
                clean_dir="build", target=out)
    plan.build = [Step([compiler, *flags, *sources, "-o", out, *libs], folder,
                       f"Compiling {len(sources)} file{'s' if len(sources) != 1 else ''} with {compiler}",
                       mkdir=os.path.join(folder, "build"))]
    plan.run = quote(out if IS_WINDOWS else "./" + out)
    return plan


# ---- JavaScript ------------------------------------------------------------------
def _javascript(folder: str, file: str | None, extra, typescript: bool = False) -> Plan:
    names = {n.lower() for n in os.listdir(folder)} if os.path.isdir(folder) else set()
    script = file if file and file.lower().endswith(JS_EXT + TS_EXT) else None
    # Deno projects (deno.json) and Bun projects (bun.lock / bunfig.toml)
    if names & {"deno.json", "deno.jsonc"} or (typescript and not which("bun", extra) and which("deno", extra)):
        target = script or next((os.path.join(folder, n) for n in ("main.ts", "main.js", "mod.ts", "index.ts")
                                 if os.path.isfile(os.path.join(folder, n))), None)
        if not target:
            raise NothingToRun("No main.ts or main.js to run with Deno.")
        rel = os.path.relpath(target, folder)
        plan = Plan("Deno", "deno", folder, needs=["deno"], target=rel)
        plan.build = [Step(["deno", "check", rel], folder, f"Type-checking {rel}")]
        plan.run = shell_join(["deno", "run", "--allow-all", rel])
        return plan
    if names & {"bun.lock", "bun.lockb", "bunfig.toml"} or typescript:
        if typescript and not which("bun", extra) and "bun.lock" not in names:
            raise NothingToRun("To run TypeScript directly, install the Bun or Deno extension "
                               "(or add a build step to package.json).")
        plan = Plan("Bun", "bun", folder, needs=["bun"])
        pkg = {}
        if "package.json" in names:
            try:
                pkg = json.load(open(os.path.join(folder, "package.json"), encoding="utf-8"))
            except (OSError, ValueError):
                pkg = {}
        if "start" in (pkg.get("scripts") or {}) and not script:
            plan.run, plan.target = "bun run start", "bun run start"
        else:
            target = script or next((os.path.join(folder, n) for n in ("index.ts", "main.ts", "index.js", "main.js")
                                     if os.path.isfile(os.path.join(folder, n))), None)
            if not target:
                raise NothingToRun("No file to run with Bun.")
            plan.target = os.path.relpath(target, folder)
            plan.run = shell_join(["bun", "run", plan.target])
        if (pkg.get("dependencies") or pkg.get("devDependencies")) and "node_modules" not in names:
            plan.setup_prompt = "This project's packages aren't installed yet.\n\nRun bun install first?"
            plan.setup_command = "bun install"
        return plan
    pkg_path = os.path.join(folder, "package.json")
    plan = Plan("JavaScript", "nodejs", folder, needs=["node"])
    if os.path.isfile(pkg_path):
        try:
            pkg = json.load(open(pkg_path, encoding="utf-8"))
        except (OSError, ValueError):
            pkg = {}
        scripts = pkg.get("scripts") or {}
        plan.needs = ["node", "npm"]
        if "build" in scripts:
            plan.build = [Step(tool_argv("npm", "run", "build"), folder, "npm run build")]
        if "start" in scripts and not (file and file.lower().endswith(JS_EXT) and os.path.basename(file) != pkg.get("main", "")
                                       and "electron" not in json.dumps(pkg)):
            plan.run = "npm start"
            plan.target = "npm start"
        has_deps = bool(pkg.get("dependencies") or pkg.get("devDependencies"))
        if has_deps and not os.path.isdir(os.path.join(folder, "node_modules")):
            plan.setup_prompt = "This project's npm packages aren't installed yet.\n\nRun npm install first?"
            plan.setup_command = "npm install"
    if not plan.run:
        target = file if file and file.lower().endswith(JS_EXT) else None
        if not target:
            for name in ("main.js", "index.js", "app.js", "server.js"):
                if os.path.isfile(os.path.join(folder, name)):
                    target = os.path.join(folder, name)
                    break
        if not target:
            js = _files(folder, JS_EXT, 1)
            if not js:
                raise NothingToRun("No JavaScript file to run. Add a main.js or open a .js file.")
            target = os.path.join(folder, js[0])
        rel = os.path.relpath(target, folder)
        plan.run = shell_join(["node", rel])
        plan.target = rel
    if not plan.build:
        files = _files(folder, JS_EXT, 100) or [plan.target]
        plan.build = [Step(["node", "--check", f], folder, f"Checking {f}") for f in files if f.lower().endswith(JS_EXT)]
    return plan


# ---- C# ---------------------------------------------------------------------------
def _find_up(start_dir: str, stop: str, patterns: tuple) -> str | None:
    """Nearest file ending with one of patterns, from start_dir up to stop."""
    current = os.path.abspath(start_dir)
    stop = os.path.abspath(stop)
    while True:
        try:
            for name in sorted(os.listdir(current)):
                if name.lower().endswith(patterns):
                    return os.path.join(current, name)
        except OSError:
            pass
        if current == stop or os.path.dirname(current) == current or not current.startswith(stop):
            return None
        current = os.path.dirname(current)


def _csharp(folder: str, file: str | None, extra) -> Plan:
    project = _find_up(os.path.dirname(file), folder, (".csproj",)) if file else None
    if not project:
        project = _find_up(folder, folder, (".csproj",))
    if not project:
        for entry in sorted(os.listdir(folder)):
            sub = os.path.join(folder, entry)
            if os.path.isdir(sub) and entry not in SKIP:
                project = _find_up(sub, sub, (".csproj",))
                if project:
                    break
    if not project:
        raise NothingToRun("C# needs a .csproj project file. Create one with File → New Project → C#.")
    rel = os.path.relpath(project, folder)
    plan = Plan("C#", "csharp", folder, compiled=True, needs=["dotnet"], target=rel,
                clean_dirs=[os.path.join(os.path.dirname(rel), d) for d in ("bin", "obj")])
    plan.build = [Step(["dotnet", "build", rel, "--nologo"], folder, "dotnet build")]
    plan.run = shell_join(["dotnet", "run", "--project", rel, "--no-build"])
    return plan


# ---- Java ---------------------------------------------------------------------------
def _java_files(folder: str, limit: int = 2000) -> list[str]:
    found = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP and d not in ("target", "out", "bin") and not d.startswith(".")]
        for name in files:
            if name.endswith(".java"):
                found.append(os.path.relpath(os.path.join(root, name), folder))
                if len(found) >= limit:
                    return sorted(found)
    return sorted(found)


def _java_main_class(path: str) -> str | None:
    """Fully-qualified class name if the file has a main method."""
    try:
        text = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        return None
    if not re.search(r"static\s+void\s+main\s*\(", text):
        return None
    pkg = re.search(r"^\s*package\s+([\w.]+)\s*;", text, re.M)
    cls = os.path.splitext(os.path.basename(path))[0]
    return f"{pkg.group(1)}.{cls}" if pkg else cls


def _java(folder: str, file: str | None, extra) -> Plan:
    names = {n.lower() for n in os.listdir(folder)}
    if "pom.xml" in names:
        mvn = "mvnw.cmd" if IS_WINDOWS and "mvnw.cmd" in names else ("./mvnw" if "mvnw" in names else "mvn")
        plan = Plan("Java (Maven)", "java", folder, compiled=True, needs=["java", "mvn" if mvn == "mvn" else "java"],
                    clean_dirs=["target"], target="pom.xml")
        plan.build = [Step([mvn, "-q", "-B", "compile"], folder, "mvn compile")]
        main = None
        if file and file.endswith(".java"):
            main = _java_main_class(file)
        if not main:
            for f in _java_files(folder):
                main = _java_main_class(os.path.join(folder, f))
                if main:
                    break
        plan.run = f"{mvn} -q exec:java" + (f" -Dexec.mainClass={main}" if main else "")
        return plan
    if names & {"build.gradle", "build.gradle.kts"}:
        gradle = "gradlew.bat" if IS_WINDOWS and "gradlew.bat" in names else ("./gradlew" if "gradlew" in names else "gradle")
        plan = Plan("Java (Gradle)", "java", folder, compiled=True,
                    needs=["java"] + (["gradle"] if gradle == "gradle" else []), clean_dirs=["build"], target="Gradle")
        plan.build = [Step([gradle, "-q", "classes"], folder, "gradle classes")]
        plan.run = f"{gradle} -q run"
        return plan
    sources = _java_files(folder)
    if file and file.endswith(".java") and os.path.relpath(file, folder) not in sources:
        sources.append(os.path.relpath(file, folder))
    if not sources:
        raise NothingToRun("No Java source files found.")
    main = _java_main_class(file) if file and file.endswith(".java") else None
    if not main:
        for f in sources:
            main = _java_main_class(os.path.join(folder, f))
            if main:
                break
    if not main:
        raise NothingToRun("No class with a main method found.")
    out = os.path.join("build", "classes")
    plan = Plan("Java", "java", folder, compiled=True, needs=["javac", "java"], clean_dirs=["build"], target=main)
    fx = []
    if uses_javafx(folder, sources):
        lib = javafx_lib(extra)
        if not lib:
            plan.language, plan.ext_id = "Java (JavaFX)", "javafx"
            plan.needs = ["javac", "java", "JavaFX"]          # missing → Py Design Studio offers the JavaFX extension
            return plan
        plan.language = "Java (JavaFX)"
        fx = ["--module-path", lib, "--add-modules", JAVAFX_MODULES]
    plan.build = [Step(["javac", "-encoding", "UTF-8", "-Xlint:unchecked", *fx, "-d", out, *sources], folder,
                       f"Compiling {len(sources)} Java file{'s' if len(sources) != 1 else ''}",
                       mkdir=os.path.join(folder, out))]
    resources = java_resources(folder, sources)
    if resources:
        plan.build.append(Step(["(copy)", f"{len(resources)} resource file(s)", "→", out], folder,
                               "Copying forms and resources", func=lambda: copy_resources(folder, resources, out)))
    plan.run = shell_join(["java", *fx, "-cp", out, main])
    return plan


def check_forms(paths: list[str]):
    """Raise with "file:line: error:" (clickable in Output) when a form isn't valid XML."""
    import xml.etree.ElementTree as ET
    for p in paths:
        try:
            ET.parse(p)
        except ET.ParseError as exc:
            line = getattr(exc, "position", (1, 0))[0]
            raise RuntimeError(f"\n{p}:{line}: error: the form isn't valid ({exc})")


# ---- JavaFX (Phase 12) -------------------------------------------------------------------
JAVAFX_MODULES = "javafx.controls,javafx.fxml"
RESOURCE_TYPES = (".fxml", ".css", ".png", ".jpg", ".jpeg", ".gif", ".properties", ".ttf")


def uses_javafx(folder: str, sources: list[str]) -> bool:
    for f in sources[:400]:
        try:
            if "import javafx." in open(os.path.join(folder, f), encoding="utf-8", errors="ignore").read(20000):
                return True
        except OSError:
            pass
    return False


def javafx_lib(extra=None) -> str | None:
    """The JavaFX SDK's lib folder: Py Design Studio's JavaFX extension, Linux's openjfx package, or $PATH_TO_FX."""
    candidates = [os.environ.get("PATH_TO_FX", "")]
    try:
        from pycode.extensions import manifest as mf
        if mf.TOOLS_DIR:
            candidates.append(os.path.join(mf.TOOLS_DIR, "javafx-sdk", "lib"))
    except Exception:
        pass
    candidates += ["/usr/share/openjfx/lib", "/usr/lib/jvm/openjfx", "/usr/local/opt/openjfx/lib"]
    for c in candidates:
        if c and os.path.isfile(os.path.join(c, "javafx.controls.jar")):
            return c
    return None


def java_resources(folder: str, sources: list[str]) -> list[tuple[str, str]]:
    """Form and resource files next to the Java sources, with their path inside the classes folder."""
    roots = set()
    for f in sources:
        path = os.path.join(folder, f)
        try:
            text = open(path, encoding="utf-8", errors="ignore").read(5000)
        except OSError:
            continue
        pkg = re.search(r"^\s*package\s+([\w.]+)\s*;", text, re.M)
        d = os.path.dirname(path)
        if pkg:
            parts = pkg.group(1).split(".")
            if d.replace("\\", "/").endswith("/".join(parts)):
                d = d[: -len(os.path.join(*parts))].rstrip("/\\") or folder
        roots.add(d)
    out = []
    for root in sorted(roots):
        for r, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if x not in SKIP and x not in ("build", "target", "out", "bin", "dist")
                       and not x.startswith(".")]
            for name in files:
                if name.lower().endswith(RESOURCE_TYPES):
                    src = os.path.join(r, name)
                    out.append((src, os.path.relpath(src, root)))
    return out


def copy_resources(folder: str, resources: list[tuple[str, str]], out: str):
    import shutil
    for src, rel in resources:
        dest = os.path.join(folder, out, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(src, dest)


# ---- PHP ----------------------------------------------------------------------------
def _is_web_php(path: str) -> bool:
    try:
        text = open(path, encoding="utf-8", errors="ignore").read(20000).lower()
    except OSError:
        return False
    return "<html" in text or "<!doctype" in text or "$_get" in text or "$_post" in text


def _php(folder: str, file: str | None, extra) -> Plan:
    plan = Plan("PHP", "php", folder, needs=["php"])
    php_files = [f for f in _files(folder, PHP_EXT, 200)]
    targets = php_files or ([os.path.relpath(file, folder)] if file else [])
    plan.build = [Step(["php", "-l", f], folder, f"Checking {f}") for f in targets[:100]]
    names = {n.lower() for n in os.listdir(folder)}
    if "artisan" in names:
        plan.language, plan.target = "PHP (Laravel)", "php artisan serve"
        plan.run = "php artisan serve --port=8000"
        plan.open_url = "http://127.0.0.1:8000"
        return plan
    docroot = "public" if os.path.isfile(os.path.join(folder, "public", "index.php")) else (
        "." if os.path.isfile(os.path.join(folder, "index.php")) else "")
    active_is_cli = bool(file and file.endswith(".php") and not _is_web_php(file))
    if docroot and not active_is_cli and _is_web_php(os.path.join(folder, docroot, "index.php")):
        plan.language, plan.target = "PHP (web)", f"web server on port 8000 ({docroot})"
        plan.run = shell_join(["php", "-S", "127.0.0.1:8000", "-t", docroot])
        plan.open_url = "http://127.0.0.1:8000"
        return plan
    target = file if file and file.endswith(".php") else (
        os.path.join(folder, "index.php") if os.path.isfile(os.path.join(folder, "index.php")) else
        (os.path.join(folder, targets[0]) if targets else None))
    if not target:
        raise NothingToRun("No PHP file to run.")
    plan.target = os.path.relpath(target, folder)
    plan.run = shell_join(["php", plan.target])
    return plan


# ---- Assembly (NASM) -------------------------------------------------------------------
def _assembly(folder: str, file: str | None, extra) -> Plan:
    source = file if file and file.lower().endswith(ASM_EXT) else None
    if not source:
        found = _files(folder, ASM_EXT, 1)
        if not found:
            raise NothingToRun("No .asm file found.")
        source = os.path.join(folder, found[0])
    rel = os.path.relpath(source, folder)
    name = _safe_name(os.path.splitext(os.path.basename(source))[0])
    text = open(source, encoding="utf-8", errors="ignore").read()
    uses_main = bool(re.search(r"global\s+_?main\b", text))
    plan = Plan("Assembly", "assembly", folder, compiled=True, clean_dirs=["build"], target=rel)
    build_dir = os.path.join(folder, "build")
    if OS_NAME == "windows":
        obj, exe = os.path.join("build", name + ".obj"), os.path.join("build", name + ".exe")
        plan.needs = ["nasm", "gcc"]
        plan.build = [Step(["nasm", "-f", "win64", rel, "-o", obj], folder, "Assembling (NASM, win64)", mkdir=build_dir),
                      Step(["gcc", obj, "-o", exe], folder, "Linking (gcc)")]
        plan.run = quote(exe)
    elif OS_NAME == "macos":
        obj, exe = os.path.join("build", name + ".o"), os.path.join("build", name)
        plan.needs = ["nasm", "ld"]
        plan.build = [Step(["nasm", "-f", "macho64", rel, "-o", obj], folder, "Assembling (NASM, macho64)", mkdir=build_dir),
                      Step(["/bin/sh", "-c", f"ld -o {quote(exe)} {quote(obj)} -lSystem -syslibroot \"$(xcrun --show-sdk-path)\" "
                                             f"-e _main -arch x86_64"], folder, "Linking (ld)")]
        plan.run = quote("./" + exe)
    else:
        obj, exe = os.path.join("build", name + ".o"), os.path.join("build", name)
        plan.needs = ["nasm", "gcc" if uses_main else "ld"]
        link = ["gcc", "-no-pie", obj, "-o", exe] if uses_main else ["ld", obj, "-o", exe]
        plan.build = [Step(["nasm", "-f", "elf64", "-g", "-F", "dwarf", rel, "-o", obj], folder,
                           "Assembling (NASM, elf64)", mkdir=build_dir),
                      Step(link, folder, f"Linking ({link[0]})")]
        plan.run = quote("./" + exe)
    return plan


# ---- COBOL ------------------------------------------------------------------------------
def _cobol(folder: str, file: str | None, extra) -> Plan:
    sources = _files(folder, COBOL_EXT, 100)
    main = os.path.relpath(file, folder) if file and file.lower().endswith(COBOL_EXT) else None
    if not main:
        for s in sources:
            text = open(os.path.join(folder, s), encoding="utf-8", errors="ignore").read().upper()
            if "PROCEDURE DIVISION" in text:
                main = s
                break
    if not main:
        raise NothingToRun("No COBOL program found.")
    others = [s for s in sources if s != main]
    name = _safe_name(os.path.splitext(os.path.basename(main))[0])
    exe = os.path.join("build", name + EXE)
    plan = Plan("COBOL", "cobol", folder, compiled=True, needs=["cobc"], clean_dirs=["build"], target=main)
    plan.build = [Step(["cobc", "-x", "-g", "-Wall", "-o", exe, main, *others], folder, "Compiling (GnuCOBOL)",
                       mkdir=os.path.join(folder, "build"))]
    plan.run = quote(exe if IS_WINDOWS else "./" + exe)
    return plan


def with_cd(plan: Plan, command: str) -> str:
    """Full terminal command: change to the project folder, then run."""
    cd = f"cd /d {quote(plan.cwd)}" if IS_WINDOWS else f"cd {quote(plan.cwd)}"
    return f"{cd} && {command}"
