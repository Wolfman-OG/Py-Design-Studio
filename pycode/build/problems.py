"""Turn compiler/interpreter output into clickable locations and Problems.

Understands: GCC/Clang/MinGW (C, C++), Python tracebacks and syntax errors,
Node.js syntax errors and stack traces, CMake, .NET/MSBuild (C#), javac, Maven,
PHP lint/runtime errors, NASM and GnuCOBOL (the last two use the GCC format).
"""
import os
import re
from dataclasses import dataclass


@dataclass
class Problem:
    path: str
    line: int
    col: int
    severity: str     # "error" | "warning" | "info"
    message: str
    source: str = ""


GCC = re.compile(r"^(?P<path>(?:[A-Za-z]:)?[^:\s][^:]*?):(?P<line>\d+):(?:(?P<col>\d+):)?\s*"
                 r"(?P<sev>fatal error|error|warning|note):\s*(?P<msg>.*)$")
PY_FILE = re.compile(r'^\s*File "(?P<path>[^"]+)", line (?P<line>\d+)')
PY_ERR = re.compile(r"^(?P<type>[A-Za-z_][\w.]*(?:Error|Exception|Warning|Interrupt|Exit))(?::\s*(?P<msg>.*))?$")
NODE_LOC = re.compile(r"^(?P<path>(?:[A-Za-z]:)?[\\/][^:*?\"<>|]+\.(?:m?js|cjs|ts|jsx|tsx)):(?P<line>\d+)$")
NODE_STACK = re.compile(r"(?:\(|at )(?P<path>(?:file://)?(?:[A-Za-z]:)?[\\/][^():]+):(?P<line>\d+):(?P<col>\d+)\)?")
MSBUILD = re.compile(r"^\s*(?P<path>(?:[A-Za-z]:)?[^:(]+?)\((?P<line>\d+),(?P<col>\d+)(?:,\d+,\d+)?\):\s*"
                     r"(?P<sev>error|warning)\s*(?P<code>[A-Z]+\d+)?\s*:\s*(?P<msg>.*?)(?:\s+\[[^\]]+\])?$")
MAVEN = re.compile(r"^\[(?P<sev>ERROR|WARNING)\]\s+(?P<path>(?:[A-Za-z]:)?[^:\[]+?):\[(?P<line>\d+),(?P<col>\d+)\]\s*(?P<msg>.*)$")
PHP = re.compile(r"(?:PHP )?(?P<sev>Parse error|Fatal error|Warning|Notice|Deprecated):\s*(?P<msg>.*?) in "
                 r"(?P<path>.+?)(?: on line |:)(?P<line>\d+)$")
CMAKE = re.compile(r"^CMake (?P<sev>Error|Warning)(?: \(dev\))? at (?P<path>[^:]+):(?P<line>\d+)")
SEVERITY = {"fatal error": "error", "error": "error", "warning": "warning", "note": "info",
            "Error": "error", "Warning": "warning", "ERROR": "error", "WARNING": "warning",
            "Parse error": "error", "Fatal error": "error", "Notice": "info", "Deprecated": "warning"}


class ProblemParser:
    """Feed lines one at a time. Each call returns (location | None, problem | None).
    location = (path, line, col) for making the line clickable."""

    def __init__(self, cwd: str):
        self.cwd = cwd
        self._py_loc = None       # last 'File "x", line n' seen
        self._node_loc = None     # last '/path/file.js:n' seen
        self._cmake = None        # CMake error waiting for its message

    def _resolve(self, path: str) -> str | None:
        path = path.strip()
        if path.startswith("file://"):
            path = path[7:]
        if not os.path.isabs(path):
            path = os.path.join(self.cwd, path)
        path = os.path.normpath(path)
        return path if os.path.isfile(path) else None

    def feed(self, line: str):
        text = line.rstrip()

        if self._cmake is not None:
            path, ln, sev = self._cmake
            if text.strip():
                self._cmake = None
                return None, Problem(path, ln, 1, sev, text.strip(), "CMake")
            return None, None

        m = MSBUILD.match(text)
        if m:
            path = self._resolve(m["path"])
            if path:
                ln, col = int(m["line"]), int(m["col"])
                return (path, ln, col), Problem(path, ln, col, SEVERITY[m["sev"]],
                                                f"{m['code']}: {m['msg']}" if m["code"] else m["msg"], ".NET")

        m = MAVEN.match(text)
        if m:
            path = self._resolve(m["path"])
            if path:
                ln, col = int(m["line"]), int(m["col"])
                return (path, ln, col), Problem(path, ln, col, SEVERITY[m["sev"]], m["msg"], "Maven")

        m = PHP.search(text)
        if m:
            path = self._resolve(m["path"])
            if path:
                ln = int(m["line"])
                return (path, ln, 1), Problem(path, ln, 1, SEVERITY[m["sev"]], f"{m['sev']}: {m['msg']}", "PHP")

        m = GCC.match(text)
        if m:
            path = self._resolve(m["path"])
            if path:
                ln, col = int(m["line"]), int(m["col"] or 1)
                return (path, ln, col), Problem(path, ln, col, SEVERITY[m["sev"]], m["msg"], "compiler")

        m = PY_FILE.match(text)
        if m:
            path = self._resolve(m["path"])
            if path:
                self._py_loc = (path, int(m["line"]), 1)
                return self._py_loc, None

        m = CMAKE.match(text)
        if m:
            path = self._resolve(m["path"])
            if path:
                self._cmake = (path, int(m["line"]), SEVERITY[m["sev"]])
                return (path, int(m["line"]), 1), None

        m = NODE_LOC.match(text)
        if m:
            path = self._resolve(m["path"])
            if path:
                self._node_loc = (path, int(m["line"]), 1)
                return self._node_loc, None

        m = PY_ERR.match(text)
        if m and (self._py_loc or self._node_loc):
            loc = self._py_loc or self._node_loc
            self._py_loc = self._node_loc = None
            message = f"{m['type']}: {m['msg']}" if m["msg"] else m["type"]
            return loc, Problem(loc[0], loc[1], loc[2], "error", message,
                                "Python" if loc[0].endswith((".py", ".pyw")) else "Node.js")

        m = NODE_STACK.search(text)
        if m:
            path = self._resolve(m["path"])
            if path:
                return (path, int(m["line"]), int(m["col"])), None
        return None, None
