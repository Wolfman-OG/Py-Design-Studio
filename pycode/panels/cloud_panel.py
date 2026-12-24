"""CLOUD BUILD tab in the bottom panel: live progress of the latest Cloud Build."""
import datetime

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

STATUS = {"queued": ("⏳", "Waiting for a machine", "#cca700"), "in_progress": ("⟳", "Building", "#3794ff"),
          "waiting": ("⏳", "Waiting", "#cca700"), "pending": ("⏳", "Waiting", "#cca700"),
          "success": ("✔", "Done", "#23d18b"), "failure": ("✖", "Failed", "#f14c4c"),
          "cancelled": ("■", "Cancelled", "#9d9d9d"), "skipped": ("–", "Skipped", "#9d9d9d")}


def _elapsed(start: str, end: str = "") -> str:
    try:
        a = datetime.datetime.fromisoformat(start.replace("Z", "+00:00"))
        b = datetime.datetime.fromisoformat(end.replace("Z", "+00:00")) if end else datetime.datetime.now(datetime.timezone.utc)
    except (ValueError, AttributeError):
        return ""
    secs = max(0, int((b - a).total_seconds()))
    return f"{secs // 60}m {secs % 60:02d}s"


class CloudPanel(QWidget):
    def __init__(self, cloud, parent=None):
        super().__init__(parent)
        self.cloud = cloud
        self.header = QLabel("No Cloud Build yet.")
        self.header.setWordWrap(True)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["System", "Status", "Current step", "Time"])
        self.tree.setRootIsDecorated(False)
        self.tree.setColumnWidth(0, 260)
        self.tree.setColumnWidth(1, 170)
        self.tree.setColumnWidth(2, 330)

        self.btn_start = QPushButton("☁ Start Cloud Build…")
        self.btn_github = QPushButton("Open on GitHub")
        self.btn_cancel = QPushButton("Cancel Run")
        self.btn_download = QPushButton("Download Installers")
        self.btn_refresh = QPushButton("Refresh")
        self.btn_start.clicked.connect(cloud.open_dialog)
        self.btn_github.clicked.connect(cloud.open_on_github)
        self.btn_cancel.clicked.connect(cloud.cancel)
        self.btn_download.clicked.connect(cloud.download)
        self.btn_refresh.clicked.connect(cloud.refresh)
        row = QHBoxLayout()
        for b in (self.btn_start, self.btn_github, self.btn_cancel, self.btn_download, self.btn_refresh):
            row.addWidget(b)
        row.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.addWidget(self.header)
        layout.addWidget(self.tree, 1)
        layout.addLayout(row)

        cloud.run_changed.connect(self.show_run)
        cloud.message.connect(self.header.setText)
        self.show_run(None, [])

    def show_run(self, run, jobs):
        self.tree.clear()
        running = bool(run and run.get("status") != "completed")
        self.btn_cancel.setEnabled(running)
        self.btn_download.setEnabled(bool(run and run.get("conclusion") == "success"))
        self.btn_github.setEnabled(bool(run) or bool(self.cloud.owner))
        if not run:
            return
        key = run.get("conclusion") or run.get("status", "queued")
        icon, text, _ = STATUS.get(key, ("•", key, "#cccccc"))
        number = run.get("run_number", run.get("id"))
        self.header.setText(f"{icon} Cloud Build #{number} — {text}   ·   {self.cloud.owner}/{self.cloud.repo}  "
                            f"({run.get('head_branch', '')})   ·   {_elapsed(run.get('run_started_at') or run.get('created_at', ''), run.get('updated_at', '') if not running else '')}")
        for job in jobs:
            jkey = job.get("conclusion") or job.get("status", "queued")
            jicon, jtext, color = STATUS.get(jkey, ("•", jkey, "#cccccc"))
            steps = job.get("steps") or []
            current = next((s["name"] for s in steps if s.get("status") == "in_progress"), "")
            if not current and jkey == "failure":
                current = next((f"failed at: {s['name']}" for s in steps if s.get("conclusion") == "failure"), "")
            done = sum(1 for s in steps if s.get("status") == "completed")
            if steps and job.get("status") != "completed":
                current = f"{current}  ({done}/{len(steps)} steps)" if current else f"{done}/{len(steps)} steps"
            item = QTreeWidgetItem([job.get("name", ""), f"{jicon} {jtext}", current,
                                    _elapsed(job.get("started_at") or "", job.get("completed_at") or "")
                                    if job.get("started_at") else ""])
            item.setForeground(1, QColor(color))
            self.tree.addTopLevelItem(item)
