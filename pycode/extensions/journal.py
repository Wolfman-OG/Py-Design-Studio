"""Installation record ("journal"): what each extension install did, step by step, and how to undo it.

Before a step runs it is written down as "running"; when it finishes, the changes it made are added
(packages that weren't on the computer before, folders it created). The file is rewritten after every
change, so if Py Design Studio is closed, crashes or the computer loses power in the middle of an install, the
next start knows exactly which steps ran.

    <app data>/extensions/install-history.json
    {"records": [ {id, extension, name, version, started, ended, state, steps: [...], rolled_back}, ... ]}

Record states: running · interrupted (still "running" when the app started again) · finished · failed ·
cancelled · rolled_back.  Step states: pending · running · done · failed.

Each done step may carry "undo": a list of undo steps for InstallJob (kinds apt_remove, dnf_remove,
winget_uninstall, brew_uninstall, brew_cask_uninstall, remove_paths) and "changes": plain-English lines.
"""
import datetime
import json
import os
import uuid

KEEP = 50          # records kept


def now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


class Journal:
    def __init__(self, path: str):
        self.path = path
        self.records: list[dict] = []
        self._load()

    # ---- file ---------------------------------------------------------------------------------
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data.get("records"), list):
                self.records = data["records"]
        except (OSError, ValueError):
            pass

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"records": self.records[-KEEP:]}, fh, indent=2)
            fh.flush()
            try:
                os.fsync(fh.fileno())        # the point of the record is surviving a crash
            except OSError:
                pass
        os.replace(tmp, self.path)

    # ---- writing -------------------------------------------------------------------------------
    def begin(self, ext_id: str, name: str, version: str, descriptions: list[str]) -> dict:
        rec = {"id": uuid.uuid4().hex[:12], "extension": ext_id, "name": name, "version": version,
               "started": now(), "ended": "", "state": "running", "message": "", "rolled_back": "",
               "steps": [{"description": d, "state": "pending", "changes": [], "undo": [], "message": ""}
                         for d in descriptions]}
        self.records.append(rec)
        self.save()
        return rec

    def step_running(self, rec: dict, index: int):
        if 0 <= index < len(rec["steps"]):
            rec["steps"][index]["state"] = "running"
            rec["steps"][index]["started"] = now()
            self.save()

    def step_before(self, rec: dict, index: int, step: dict, packages: set[str], dirs: dict[str, set[str]]):
        """What was there before the step ran: lets a later start work out what an interrupted step changed."""
        if 0 <= index < len(rec["steps"]):
            clean = {k: v for k, v in step.items() if not k.startswith("_")}
            rec["steps"][index]["before"] = {"step": clean, "packages": sorted(packages),
                                             "dirs": {d: sorted(n) for d, n in dirs.items()}}
            self.save()

    def step_done(self, rec: dict, index: int, changes: list[str], undo: list[dict]):
        if 0 <= index < len(rec["steps"]):
            step = rec["steps"][index]
            step.update(state="done", changes=changes, undo=undo, ended=now())
            self.save()

    def step_failed(self, rec: dict, index: int, message: str, changes: list[str] = (), undo: list[dict] = (),
                    state: str = "failed"):
        if 0 <= index < len(rec["steps"]):
            step = rec["steps"][index]
            step.update(state=state, message=message, changes=list(changes), undo=list(undo), ended=now())
            self.save()

    def end(self, rec: dict, state: str, message: str = ""):
        rec.update(state=state, message=message, ended=now())
        self.save()

    def mark_rolled_back(self, rec: dict, message: str = ""):
        rec.update(state="rolled_back", rolled_back=now(), message=message or rec.get("message", ""))
        self.save()

    # ---- reading -------------------------------------------------------------------------------
    def find(self, rec_id: str) -> dict | None:
        return next((r for r in self.records if r["id"] == rec_id), None)

    def mark_interrupted(self) -> list[dict]:
        """At start-up: records still "running" were cut off when the app stopped. Returns them."""
        found = [r for r in self.records if r["state"] == "running"]
        for r in found:
            r.update(state="interrupted", ended=r.get("ended") or "", message="The app closed during this installation.")
        if found:
            self.save()
        return found

    def dismiss(self, rec: dict):
        rec["dismissed"] = now()
        self.save()

    def needs_attention(self) -> list[dict]:
        """Interrupted, failed or cancelled installs that left changes behind (and weren't dismissed)."""
        return [r for r in self.records if r["state"] in ("interrupted", "failed", "cancelled") and has_changes(r)
                and not r.get("dismissed")]


def has_changes(rec: dict) -> bool:
    return any(s.get("changes") or s.get("undo") for s in rec["steps"])


def undo_steps(rec: dict) -> list[dict]:
    """Undo steps for everything the record changed, newest first."""
    out = []
    for step in reversed(rec["steps"]):
        out.extend(step.get("undo") or [])
    return out


STATE_LABEL = {"running": "In progress", "interrupted": "Interrupted", "finished": "Finished", "failed": "Failed", "cancelled": "Cancelled",
               "rolled_back": "Undone"}
STEP_ICON = {"done": "✓", "failed": "✗", "stopped": "⚠", "running": "⚠", "pending": "○"}
STEP_LABEL = {"done": "done", "failed": "failed", "stopped": "stopped part-way", "running": "stopped part-way",
              "pending": "not started"}
