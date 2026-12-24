"""Extension manifest format (schema 1) and helpers.

No Qt imports here, so this file can also run inside the registry repo's tools.

A manifest looks like this (only id, name, version and category are required):

{
  "schema": 1,
  "id": "python",                       lowercase letters, digits and dashes
  "name": "Python",
  "version": "1.0.0",
  "category": "Languages",              Languages | Runtimes | Frameworks | Tools | Themes
  "publisher": "Wolfman-OG",
  "description": "…",
  "dependencies": ["…"],                other extension ids, installed first
  "recommends": ["…"],                  installed alongside when available (Phase 8: language servers, debuggers)
  "size": {"download_mb": 30, "disk_mb": 120},   estimates shown on the Setup screen
  "language": {"provides": ["python"], "monaco": "python", "file_types": [".py"]},
  "detect": {
    "files": ["requirements.txt"],      file names that mean "this project needs me"
    "file_types": [".py"],              file extensions that mean the same
    "contains": {"package.json": ["\"react\""]}   text inside a file
  },
  "toolchain": {
    "check": {"all": "python3 --version", "windows": "python --version"},
    "install": {
      "linux":   {"apt": ["python3"], "dnf": ["python3"]},
      "windows": {"winget": ["Python.Python.3.12"]},
      "macos":   {"brew": ["python"]}
    },
    "manual_url": "https://www.python.org/downloads/"
  },
  "theme": {"base": "dark", "qt": {…}, "monaco": {…}},    Themes only
  "provides": {                         language servers / debuggers this extension supplies
    "lsp":   {"languages": ["python"], "command": {"all": ["{tools}/python-tools/bin/pylsp"]}},
    "debug": {"languages": ["python"], "type": "debugpy", "adapter": {"all": ["…", "-m", "debugpy.adapter"]}}
  }
}

{tools} is replaced by Py Design Studio's own tools folder (no admin rights needed), e.g.
~/.local/share/Py Design Studio/tools on Linux.

Install methods per OS: apt, dnf, winget, brew, brew_cask, script (shell command),
portable ({"url", "sha256", "archive": "zip"|"tar.gz"|"tar.xz", "bin": "sub/folder"}).
A portable entry can also be split by CPU: {"x64": {...}, "arm64": {...}}.
"""
import os
import platform
import re
import shlex
import shutil
import sys

SCHEMA = 1
TOOLS_DIR = ""          # set by the Extensions Manager at start-up
CATEGORIES = ["Languages", "Runtimes", "Frameworks", "Tools", "Themes"]
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def os_key() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def cpu_key() -> str:
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64", "x64"):
        return "x64"
    if machine in ("aarch64", "arm64", "armv8l"):
        return "arm64"
    return machine


def parse_version(text: str) -> tuple:
    parts = [int(p) for p in re.findall(r"\d+", str(text))[:3]]
    return tuple(parts + [0] * (3 - len(parts)))


def is_newer(candidate: str, current: str) -> bool:
    return parse_version(candidate) > parse_version(current)


def validate(m: dict) -> list[str]:
    """Return a list of problems (empty list = valid)."""
    errors = []
    if not isinstance(m, dict):
        return ["manifest is not a JSON object"]
    for key in ("id", "name", "version", "category"):
        if not m.get(key):
            errors.append(f"missing '{key}'")
    if m.get("id") and not ID_PATTERN.match(str(m["id"])):
        errors.append("id must use lowercase letters, digits and dashes")
    if m.get("category") and m["category"] not in CATEGORIES:
        errors.append(f"category must be one of {', '.join(CATEGORIES)}")
    deps = m.get("dependencies", [])
    if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
        errors.append("dependencies must be a list of extension ids")
    if m.get("id") in deps:
        errors.append("an extension can't depend on itself")
    if m.get("category") == "Themes" and not isinstance(m.get("theme"), dict):
        errors.append("theme extensions need a 'theme' section")
    return errors


# ---- toolchain helpers -------------------------------------------------------
def _quoted_tools() -> str:
    if os_key() == "windows":
        return f'"{TOOLS_DIR}"' if " " in TOOLS_DIR else TOOLS_DIR
    return shlex.quote(TOOLS_DIR)


def expand(text: str) -> str:
    """Replace {tools} in a shell command string (quoted, so paths with spaces work)."""
    return text.replace("{tools}", _quoted_tools()) if "{tools}" in text else text


def expand_argv(argv: list[str]) -> list[str]:
    return [a.replace("{tools}", TOOLS_DIR) for a in argv]


def per_os(value):
    """Pick the entry for this OS from {"all": …, "windows": …} (or return value as-is)."""
    if isinstance(value, dict):
        return value.get(os_key()) or value.get("all")
    return value


def check_command(m: dict) -> list[str] | None:
    """The command (as argv) that proves the toolchain is installed, or None."""
    check = per_os((m.get("toolchain") or {}).get("check"))
    if not check:
        return None
    return shlex.split(expand(check), posix=os_key() != "windows")


def install_methods(m: dict) -> dict:
    return ((m.get("toolchain") or {}).get("install") or {}).get(os_key()) or {}


def manual_url(m: dict) -> str:
    return (m.get("toolchain") or {}).get("manual_url", "")


def plan_install(m: dict) -> list[dict]:
    """Pick the install steps for this computer. [] = no automatic method."""
    methods = install_methods(m)
    os_name = os_key()
    portable = methods.get("portable")
    if isinstance(portable, dict) and "url" not in portable:
        portable = portable.get(cpu_key())          # split by CPU type
    if isinstance(portable, dict) and portable.get("url"):
        return [{"kind": "portable", **portable}]
    if os_name == "linux":
        if methods.get("apt") and shutil.which("apt-get"):
            return [{"kind": "apt", "packages": methods["apt"]}]
        if methods.get("dnf") and shutil.which("dnf"):
            return [{"kind": "dnf", "packages": methods["dnf"]}]
    elif os_name == "windows":
        if methods.get("winget") and shutil.which("winget"):
            return [{"kind": "winget", "id": pkg} for pkg in methods["winget"]]
    elif os_name == "macos":
        steps = []
        if methods.get("brew") and shutil.which("brew"):
            steps.append({"kind": "brew", "packages": methods["brew"]})
        if methods.get("brew_cask") and shutil.which("brew"):
            steps.append({"kind": "brew_cask", "packages": methods["brew_cask"]})
        if steps:
            return steps
    if methods.get("script"):
        return [{"kind": "script", "command": methods["script"]}]
    return []


def _elevate(argv: list[str]) -> list[str] | None:
    """Run as administrator on Linux: pkexec shows a graphical password prompt."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return argv
    if shutil.which("pkexec"):
        return ["pkexec", "env", "DEBIAN_FRONTEND=noninteractive", *argv]
    return None


def step_argv(step: dict) -> tuple[list[str] | None, str]:
    """(argv, human description) for a command step. argv None = can't run here."""
    kind = step["kind"]
    if kind == "apt":
        pkgs = " ".join(shlex.quote(p) for p in step["packages"])
        # If the package lists are out of date the install fails, so refresh them and retry
        # (one password prompt for both).
        script = f"apt-get install -y {pkgs} || (apt-get update && apt-get install -y {pkgs})"
        return _elevate(["/bin/sh", "-c", script]), f"sudo apt install {pkgs}"
    if kind == "dnf":
        pkgs = step["packages"]
        return _elevate(["dnf", "install", "-y", *pkgs]), f"sudo dnf install {' '.join(pkgs)}"
    if kind == "winget":
        return (["winget", "install", "--id", step["id"], "-e", "--silent",
                 "--accept-package-agreements", "--accept-source-agreements"],
                f"winget install {step['id']}")
    if kind == "brew":
        return ["brew", "install", *step["packages"]], f"brew install {' '.join(step['packages'])}"
    if kind == "brew_cask":
        return (["brew", "install", "--cask", *step["packages"]],
                f"brew install --cask {' '.join(step['packages'])}")
    # ---- undo steps (installation record → "Undo These Changes") ----
    if kind == "apt_remove":
        pkgs = step["packages"]
        return _elevate(["apt-get", "remove", "-y", *pkgs]), f"sudo apt remove {' '.join(pkgs)}"
    if kind == "dnf_remove":
        pkgs = step["packages"]
        return _elevate(["dnf", "remove", "-y", *pkgs]), f"sudo dnf remove {' '.join(pkgs)}"
    if kind == "winget_uninstall":
        return (["winget", "uninstall", "--id", step["id"], "-e", "--silent", "--accept-source-agreements"],
                f"winget uninstall {step['id']}")
    if kind == "brew_uninstall":
        return ["brew", "uninstall", *step["packages"]], f"brew uninstall {' '.join(step['packages'])}"
    if kind == "brew_cask_uninstall":
        return (["brew", "uninstall", "--cask", *step["packages"]],
                f"brew uninstall --cask {' '.join(step['packages'])}")
    if kind == "script":
        cmd = expand(step["command"])
        if os_key() == "windows":
            return ["cmd", "/c", cmd], cmd
        return ["/bin/sh", "-c", cmd], cmd
    return None, kind


def provided(m: dict, what: str) -> dict:
    """The "provides" → "lsp"/"debug" section, or {}."""
    return ((m.get("provides") or {}).get(what)) or {}


def language_ids(m: dict) -> list[str]:
    return list((m.get("language") or {}).get("provides", []))


def file_types(m: dict) -> list[str]:
    types = set((m.get("language") or {}).get("file_types", []))
    types |= set((m.get("detect") or {}).get("file_types", []))
    return sorted(t.lower() for t in types)


def package_check(step: dict) -> list[str] | None:
    """A command that lists which of a step's packages are on the computer now (None: not a package step)."""
    kind = step["kind"]
    if kind == "apt":
        return ["dpkg-query", "-W", "-f=${Package} ${Status}\n", *step["packages"]]
    if kind == "dnf":
        return ["rpm", "-q", "--qf", "%{NAME}\n", *step["packages"]]
    if kind == "winget":
        return ["winget", "list", "--id", step["id"], "-e", "--accept-source-agreements"]
    if kind in ("brew", "brew_cask"):
        return ["brew", "list", *(["--cask"] if kind == "brew_cask" else []), "--versions", *step["packages"]]
    return None


def installed_from_check(step: dict, code: int, output: str) -> set[str]:
    """Which of the step's packages the package_check output says are installed."""
    kind = step["kind"]
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if kind == "apt":
        return {line.split()[0].split(":")[0] for line in lines if line.endswith("install ok installed")}
    if kind == "dnf":
        wanted = set(step["packages"])
        return {line for line in lines if line in wanted}
    if kind == "winget":
        return {step["id"]} if code == 0 and step["id"].lower() in output.lower() else set()
    if kind in ("brew", "brew_cask"):
        wanted = set(step["packages"])
        return {line.split()[0] for line in lines if line.split()[0] in wanted}
    return set()


def undo_for(step: dict, added: set[str]) -> tuple[list[dict], list[str]]:
    """(undo steps, plain-English changes) for packages a step added."""
    if not added:
        return [], []
    kind = step["kind"]
    names = sorted(added)
    if kind == "apt":
        return [{"kind": "apt_remove", "packages": names}], [f"Installed system packages (apt): {', '.join(names)}"]
    if kind == "dnf":
        return [{"kind": "dnf_remove", "packages": names}], [f"Installed system packages (dnf): {', '.join(names)}"]
    if kind == "winget":
        return [{"kind": "winget_uninstall", "id": step["id"]}], [f"Installed with winget: {step['id']}"]
    if kind == "brew":
        return [{"kind": "brew_uninstall", "packages": names}], [f"Installed with Homebrew: {', '.join(names)}"]
    if kind == "brew_cask":
        return [{"kind": "brew_cask_uninstall", "packages": names}], [f"Installed app with Homebrew: {', '.join(names)}"]
    return [], []
