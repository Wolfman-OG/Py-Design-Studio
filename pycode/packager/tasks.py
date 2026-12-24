"""Packaging task definitions (no Qt), shared by Py Design Studio and the command-line packager
that runs on GitHub's machines (Cloud Build)."""
import os
import subprocess
import sys
from dataclasses import dataclass, field


@dataclass
class Task:
    title: str
    argv: list[str] | None = None
    cwd: str = ""
    env: dict = field(default_factory=dict)
    func: object = None                 # callable() -> None; raise PackagingError to stop


class PackagingError(Exception):
    pass


def run_tasks_blocking(tasks: list[Task], extra_paths: list[str] | None = None) -> None:
    """Run tasks one after another in the terminal (used by the project's ci/package.py).
    Raises PackagingError on the first failure."""
    for task in tasks:
        print(f"\n::group::{task.title}" if os.environ.get("GITHUB_ACTIONS") else f"\n• {task.title}", flush=True)
        try:
            if task.func:
                task.func()
            else:
                env = dict(os.environ)
                env.update(task.env)
                if extra_paths:
                    env["PATH"] = os.pathsep.join(extra_paths + [env.get("PATH", "")])
                print("  $ " + " ".join(task.argv), flush=True)
                code = subprocess.run(task.argv, cwd=task.cwd or None, env=env).returncode
                if code != 0:
                    raise PackagingError(f"'{task.title}' failed (exit code {code}).")
        finally:
            if os.environ.get("GITHUB_ACTIONS"):
                print("::endgroup::", flush=True)
    sys.stdout.flush()
