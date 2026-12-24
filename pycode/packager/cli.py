#!/usr/bin/env python3
"""Py Design Studio command-line packager.

Py Design Studio copies this file (as .py-design-studio/ci/package.py) and the packager modules it
needs into your project, so GitHub Actions builds installers with exactly the
same rules Py Design Studio uses on your computer.

    python .py-design-studio/ci/package.py --target linux   --formats deb,appimage
    python .py-design-studio/ci/package.py --target windows --formats nsis
    python .py-design-studio/ci/package.py --target macos   --formats dmg

App details come from .py-design-studio/package.json (.pycode/ in projects made with PyCode 1.0.0). When run for a git tag like v1.2.0,
the version is taken from the tag.
"""
import argparse
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.isdir(os.path.join(HERE, "pycode")):
    sys.path.insert(0, HERE)                        # running from .py-design-studio/ci (or .pycode/ci) inside a project

from pycode.packager import installers as inst      # noqa: E402
from pycode.packager import projectdir              # noqa: E402
from pycode.packager.payload import Unavailable, make_payload  # noqa: E402
from pycode.packager.tasks import PackagingError, Task, run_tasks_blocking  # noqa: E402


def find_project(start: str) -> str:
    path = os.path.abspath(start)
    while True:
        if any(os.path.isdir(os.path.join(path, n)) for n in projectdir.NAMES) or os.path.isdir(os.path.join(path, ".git")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return os.path.abspath(start)
        path = parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build installers for a Py Design Studio project.")
    ap.add_argument("--target", required=True, choices=["linux", "windows", "macos"])
    ap.add_argument("--formats", required=True, help="comma list: deb,appimage | nsis | dmg")
    ap.add_argument("--project", default="", help="project folder (default: found from the current folder)")
    ap.add_argument("--version", default="", help="override the version")
    args = ap.parse_args(argv)

    project = os.path.abspath(args.project) if args.project else find_project(os.getcwd())
    spec_file = projectdir.path(project, "package.json")
    name = os.path.basename(project)
    spec = {"name": name, "version": "1.0.0", "publisher": "", "email": "", "description": name,
            "icon": "", "gui": False}
    if os.path.isfile(spec_file):
        with open(spec_file, encoding="utf-8") as fh:
            spec.update(json.load(fh))
    version = args.version
    ref = os.environ.get("GITHUB_REF_NAME", "")
    if not version and os.environ.get("GITHUB_REF_TYPE") == "tag" and ref[:1] in ("v", "V") and ref[1:2].isdigit():
        version = ref[1:]
    if version:
        spec["version"] = version
    icon = spec.get("icon") or ""
    if icon and not os.path.isabs(icon):
        icon = os.path.join(project, icon)
    if icon and not os.path.isfile(icon):
        icon = ""          # a path from another computer: fall back to the default icon

    info = inst.AppInfo(spec["name"], inst.make_slug(spec["name"]), spec["version"], spec.get("publisher", ""),
                        spec.get("description", ""), bool(spec.get("gui")), icon, spec.get("email", ""))
    formats = [f.strip() for f in args.formats.split(",") if f.strip()]
    dist = os.path.join(project, "dist")
    work = os.path.join(project, "build", "package")
    print(f"Py Design Studio packager: {info.name} {info.version} → {args.target} ({', '.join(formats)})")

    try:
        payload = make_payload(project, args.target, info.slug, info.gui, [], icon)
    except Unavailable as exc:
        print(f"Can't package for {args.target}: {exc.reason}")
        return 2

    tasks: list[Task] = list(payload.tasks)
    outputs: list[str] = []
    if not payload.exe and not payload.mac_app:          # Electron: electron-builder made the installers
        def copy_built():
            os.makedirs(dist, exist_ok=True)
            for f in payload.finished_installers:
                shutil.copy2(f, dist)
                outputs.append(os.path.join(dist, os.path.basename(f)))
        tasks.append(Task("Copying installers to dist/", func=copy_built))
    else:
        builders = {"deb": inst.deb_tasks, "appimage": inst.appimage_tasks, "dmg": inst.dmg_tasks}
        for fmt in formats:
            if fmt == "nsis":
                t, out = inst.nsis_tasks(info, payload, os.path.join(work, "nsis"), dist,
                                         inst.find_tool("makensis") or "makensis")
            elif fmt in builders:
                if fmt == "appimage" and not payload.appimage_ok:
                    print("Skipping AppImage: this app needs system packages (use the .deb).")
                    continue
                t, out = builders[fmt](info, payload, os.path.join(work, fmt), dist)
            else:
                print(f"Unknown format: {fmt}")
                return 2
            tasks += t
            outputs.append(out)

    try:
        run_tasks_blocking(tasks)
    except PackagingError as exc:
        print(f"\nPackaging failed: {exc}")
        return 1
    print("\nCreated:")
    for path, size in inst.summarize(outputs):
        print(f"  {os.path.relpath(path, project)}  ({size})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
