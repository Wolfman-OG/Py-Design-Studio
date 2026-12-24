"""The project's own settings folder (build/package settings, run configurations, recommended extensions,
Cloud Build files).

New projects use .py-design-studio/. Projects made with PyCode 1.0.0 have .pycode/; they keep using it
(nothing is moved), so their Cloud Build workflow and settings go on working.
Kept free of Qt so the Cloud Build copy of the packager can use it on GitHub's machines.
"""
import os

NEW = ".py-design-studio"
OLD = ".pycode"
NAMES = (NEW, OLD)


def name(folder: str) -> str:
    """The settings folder name this project uses: the one that exists, else the new one."""
    if folder and os.path.isdir(os.path.join(folder, NEW)):
        return NEW
    if folder and os.path.isdir(os.path.join(folder, OLD)):
        return OLD
    return NEW


def path(folder: str, *parts: str) -> str:
    """Absolute path inside the project's settings folder."""
    return os.path.join(folder, name(folder), *parts)


def rel(folder: str, *parts: str) -> str:
    """Path relative to the project (for git and the workflow file)."""
    return os.path.join(name(folder), *parts)
