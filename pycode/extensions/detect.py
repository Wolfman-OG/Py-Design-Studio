"""Work out which extensions a project needs by looking at its files.

Also reads and writes the project's recommendations file: .py-design-studio/extensions.json
(.pycode/extensions.json in projects made with PyCode 1.0.0)
    {"recommendations": ["python", "django"]}
Anyone who clones the project gets those extensions installed (or offered).
"""
import json
import os

SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "venv", ".venv", "env", "__pycache__",
             "build", "dist", "bin", "obj", "target", ".idea", ".vscode", ".pycode", ".py-design-studio"}
MAX_FILES = 4000
MAX_DEPTH = 4
MAX_READ = 512 * 1024
from pycode.packager import projectdir

RECOMMENDATIONS = "extensions.json"         # in the project's settings folder


def _scan(folder: str) -> tuple[set[str], set[str], dict[str, list[str]]]:
    """Return (file names, file extensions, name -> paths) for a project folder."""
    names, exts, paths = set(), set(), {}
    count = 0
    base_depth = folder.rstrip(os.sep).count(os.sep)
    for root, dirs, files in os.walk(folder):
        depth = root.count(os.sep) - base_depth
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")] if depth < MAX_DEPTH else []
        for f in files:
            low = f.lower()
            names.add(low)
            ext = os.path.splitext(low)[1]
            if ext:
                exts.add(ext)
            paths.setdefault(low, []).append(os.path.join(root, f))
            count += 1
            if count >= MAX_FILES:
                return names, exts, paths
    return names, exts, paths


def _contains(paths: list[str], needles: list[str]) -> bool:
    for path in paths[:5]:
        try:
            with open(path, encoding="utf-8", errors="ignore") as fh:
                text = fh.read(MAX_READ).lower()
        except OSError:
            continue
        if any(n.lower() in text for n in needles):
            return True
    return False


def detect_needed(folder: str, manifests: list[dict]) -> list[str]:
    """Extension ids the project at `folder` appears to use (plus its recommendations)."""
    if not folder or not os.path.isdir(folder):
        return []
    names, exts, paths = _scan(folder)
    found = []
    for m in manifests:
        rules = m.get("detect") or {}
        hit = any(f.lower() in names for f in rules.get("files", []))
        hit = hit or any(t.lower() in exts for t in rules.get("file_types", []))
        if not hit:
            for file_name, needles in (rules.get("contains") or {}).items():
                if file_name.lower() in paths and _contains(paths[file_name.lower()], needles):
                    hit = True
                    break
        if hit:
            found.append(m["id"])
    for rec in read_recommendations(folder):
        if rec not in found:
            found.append(rec)
    return found


def for_file(path: str, manifests: list[dict]) -> str | None:
    """The language extension that handles this file type, if any."""
    ext = os.path.splitext(path)[1].lower()
    if not ext:
        return None
    for m in manifests:
        if m.get("category") == "Languages" and ext in (m.get("language") or {}).get("file_types", []):
            return m["id"]
    return None


def read_recommendations(folder: str) -> list[str]:
    try:
        with open(projectdir.path(folder, RECOMMENDATIONS), encoding="utf-8") as fh:
            data = json.load(fh)
        return [r for r in data.get("recommendations", []) if isinstance(r, str)]
    except (OSError, ValueError, AttributeError):
        return []


def write_recommendations(folder: str, ids: list[str]) -> str:
    path = projectdir.path(folder, RECOMMENDATIONS)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    existing = read_recommendations(folder)
    merged = existing + [i for i in ids if i not in existing]
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"recommendations": merged}, fh, indent=2)
        fh.write("\n")
    return path
