"""Build → Cloud Build…: write the workflow, push it, start it on GitHub, follow the
run live, then download the installers into dist/cloud/."""
import datetime
import io
import os
import zipfile

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from pycode.cloud import workflow
from pycode.git import github_api as gh_api
from pycode.git.gitcli import parse_github


def _parse_time(text: str):
    if not text:
        return None
    try:
        return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


class CloudBuild(QObject):
    run_changed = Signal(object, list)     # run dict (or None), jobs
    message = Signal(str)                  # status line for the panel
    active_changed = Signal(bool, str)     # watching a run?, status-bar text

    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self.poll_ms = 5000
        self.owner = self.repo = ""
        self.run = None
        self.jobs: list = []
        self._dispatched_at = None
        self._find_attempts = 0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._tick)
        self._mode = ""              # "" | "find" | "watch"
        self._downloaded_run = None

    @property
    def gh(self):
        return self.w.account.api

    # ---- checks -------------------------------------------------------------------
    def _repo_ready(self) -> bool:
        w = self.w
        if not w.folder:
            QMessageBox.information(w, "Cloud Build", "Open the project folder first.")
            return False
        if not w.scm.available:
            QMessageBox.information(w, "Cloud Build", "Git is needed for Cloud Build. Install it first (Git menu).")
            return False
        st = w.scm.status
        if not st.is_repo or not parse_github(st.remote_url):
            answer = QMessageBox.question(w, "Cloud Build", "Cloud Build runs on GitHub, so this project needs to be "
                                          "on GitHub first.\n\nPublish it to GitHub now?")
            if answer == QMessageBox.Yes:
                w.publish_to_github()
            return False
        if not w.account.signed_in:
            if QMessageBox.question(w, "Cloud Build", "Sign in to GitHub first?") == QMessageBox.Yes:
                w.sign_in()
            if not w.account.signed_in:
                return False
        self.owner, self.repo = parse_github(st.remote_url)
        return True

    # ---- starting a build ----------------------------------------------------------------
    def open_dialog(self):
        if self._mode:
            QMessageBox.information(self.w, "Cloud Build", "A Cloud Build is already running. See the Cloud Build tab.")
            self.w.show_panel_tab("cloud")
            return
        if not self._repo_ready():
            return
        from pycode.dialogs.cloud_dialog import CloudDialog
        dlg = CloudDialog(self.w, self.w.folder, f"{self.owner}/{self.repo}", self.w.scm.status.branch)
        if dlg.exec():
            self.start(dlg.chosen_oses())

    def start(self, oses: list[str]):
        w = self.w
        if self.w.editor.dirty_docs():
            QMessageBox.information(w, "Cloud Build", "Save your files first. Cloud Build uses what's committed.")
            return
        paths = workflow.write_files(w.folder, oses)
        root = w.scm.root
        git = w.scm.git
        w.show_panel_tab("cloud")
        self.message.emit("Writing and pushing the workflow…")
        w.output.header(f"▶ Cloud Build: {', '.join(workflow.OS_LABEL[o] for o in oses)} on github.com/{self.owner}/{self.repo}")

        def added(code, out, err):
            if code != 0:
                self._fail(f"git add failed: {err}")
                return
            git.run(["diff", "--cached", "--quiet"], root, staged_checked)

        def staged_checked(code, out, err):
            if code == 0:          # nothing new to commit
                push()
                return
            w.scm.ensure_identity(lambda: git.run(
                ["commit", "-m", "Py Design Studio Cloud Build: update workflow and packager"], root,
                lambda c, o, e: push() if c == 0 else self._fail(f"Commit failed: {e or o}"), log=True))

        def push():
            args = ["push", "--progress"] if w.scm.status.upstream else ["push", "--progress", "-u", "origin", "HEAD"]
            git.run(args, root, lambda c, o, e: check_branch() if c == 0 else self._fail(f"Push failed: {e}"), log=True)

        def check_branch():
            w.scm.refresh()
            gh_api.get_repo(self.gh, self.owner, self.repo, got_repo)

        def got_repo(repo, error):
            if not repo:
                self._fail(f"Couldn't read the repository from GitHub: {error}")
                return
            branch = w.scm.status.branch
            default = repo.get("default_branch", "main")
            if branch != default:
                self._fail(f"Cloud Build starts from the default branch ({default}), but you're on '{branch}'.\n"
                           f"Switch to {default} (status bar ⎇), or merge your branch into it, then try again.")
                return
            self._dispatched_at = datetime.datetime.now(datetime.timezone.utc)
            gh_api.dispatch_workflow(self.gh, self.owner, self.repo, workflow.WORKFLOW_FILE, branch, dispatched)

        def dispatched(ok, error):
            if not ok:
                hint = ""
                if "404" in error or "Not Found" in error:
                    hint = "\n\nGitHub may need a few seconds to notice the new workflow. Try again shortly."
                elif "403" in error or "Resource not accessible" in error:
                    hint = "\n\nYour GitHub sign-in may lack the 'workflow' permission. Sign out and in again."
                self._fail(f"GitHub didn't start the build: {error}{hint}")
                return
            w.output.log("Cloud Build started on GitHub. Waiting for the run to appear…")
            self.message.emit("Started. Waiting for GitHub to pick it up…")
            self._mode = "find"
            self._find_attempts = 0
            self.active_changed.emit(True, "☁ Cloud Build: starting…")
            self._timer.start(min(self.poll_ms, 3000))

        # stage the removal of an older workflow name (pycode-build.yml), if git knows it, then add the new files
        git.run(["rm", "--cached", "--ignore-unmatch", "-q", "--", *[p.replace(os.sep, "/") for p in workflow.LEGACY_PATHS]],
                root, lambda c, o, e: git.run(["add", "--", *paths], root, added))

    def _fail(self, message: str):
        self._mode = ""
        self.active_changed.emit(False, "")
        self.message.emit("⚠ " + message.splitlines()[0])
        self.w.output.result(f"✖ Cloud Build: {message}", False)
        QMessageBox.warning(self.w, "Cloud Build", message)

    # ---- following the run ----------------------------------------------------------------
    def _tick(self):
        if self._mode == "find":
            gh_api.list_runs(self.gh, self.owner, self.repo, workflow.WORKFLOW_FILE, self._got_runs,
                             branch=self.w.scm.status.branch)
        elif self._mode == "watch" and self.run:
            gh_api.get_run(self.gh, self.owner, self.repo, self.run["id"], self._got_run)

    def _got_runs(self, runs, error):
        if self._mode != "find":
            return
        cutoff = self._dispatched_at - datetime.timedelta(seconds=60) if self._dispatched_at else None
        for run in runs:
            created = _parse_time(run.get("created_at", ""))
            if run.get("event") == "workflow_dispatch" and (cutoff is None or (created and created >= cutoff)):
                self.run = run
                self._mode = "watch"
                self.w.output.log(f"Cloud Build run #{run.get('run_number', run['id'])}: {run.get('html_url', '')}")
                self._got_run(run, "")
                return
        self._find_attempts += 1
        if self._find_attempts > 40:
            self._fail("GitHub didn't show the run. Open the repository's Actions tab on GitHub to check.")
            return
        self._timer.start(min(self.poll_ms, 3000))

    def _got_run(self, run, error):
        if run is None:
            self.message.emit(f"⚠ Couldn't refresh: {error}. Retrying…")
            self._timer.start(self.poll_ms * 2)
            return
        self.run = run
        gh_api.list_jobs(self.gh, self.owner, self.repo, run["id"], self._got_jobs)

    def _got_jobs(self, jobs, error):
        self.jobs = [j for j in jobs if not j.get("name", "").startswith("GitHub Release") or self._is_tag_run()]
        self.run_changed.emit(self.run, self.jobs)
        status = self.run.get("status")
        done = sum(1 for j in self.jobs if j.get("status") == "completed")
        if status != "completed":
            if self._mode == "watch":
                self.active_changed.emit(True, f"☁ Cloud Build: {done}/{len(self.jobs) or '…'} done")
                self._timer.start(self.poll_ms)
            return
        self._mode = ""
        self.active_changed.emit(False, "")
        conclusion = self.run.get("conclusion")
        if conclusion == "success":
            self.w.output.result("✔ Cloud Build finished. Downloading the installers…", True)
            self.download()
        else:
            self.w.output.result(f"✖ Cloud Build {conclusion or 'stopped'}", False)
            self._show_failure_logs()

    def _is_tag_run(self) -> bool:
        return bool(self.run and self.run.get("event") == "push")

    def _show_failure_logs(self):
        failed = [j for j in self.jobs if j.get("conclusion") == "failure"]
        if not failed:
            self.message.emit(f"Run {self.run.get('conclusion')}.")
            return
        self.message.emit("✖ Failed: " + ", ".join(j["name"] for j in failed) + ". The end of the log is in the Output tab.")
        for job in failed:
            def show(text, err, name=job["name"]):
                lines = [l.split(" ", 1)[1] if l[:4].isdigit() and " " in l else l for l in text.splitlines()]
                self.w.output.header(f"── Last lines of the log: {name} ──")
                for line in (lines[-60:] if lines else [f"(couldn't load the log: {err})"]):
                    self.w.output.build_line(line, severity="error" if "error" in line.lower() else None)
            gh_api.job_logs(self.gh, self.owner, self.repo, job["id"], show)
        self.w.show_panel_tab("output")

    # ---- results ------------------------------------------------------------------------------
    def download(self):
        if not self.run:
            return
        target = os.path.join(self.w.folder, "dist", "cloud")
        self.message.emit("Downloading the installers…")

        def got_list(artifacts, error):
            items = [a for a in artifacts if not a.get("expired")]
            if not items:
                self.message.emit(f"No installers to download ({error or 'the run produced none'}).")
                return
            saved: list[str] = []
            pending = list(items)

            def next_one():
                if not pending:
                    finished(saved)
                    return
                art = pending.pop(0)
                self.message.emit(f"Downloading {art['name']} ({art.get('size_in_bytes', 0) / 1048576:.1f} MB)…")

                def got(data, err, name=art["name"]):
                    if data is None:
                        self.w.output.result(f"✖ Couldn't download {name}: {err}", False)
                    else:
                        out_dir = os.path.join(target, name.replace("-packages", ""))
                        os.makedirs(out_dir, exist_ok=True)
                        try:
                            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                                for member in zf.infolist():
                                    dest = os.path.realpath(os.path.join(out_dir, member.filename))
                                    if not dest.startswith(os.path.realpath(out_dir) + os.sep):
                                        continue         # ignore unsafe paths
                                    zf.extract(member, out_dir)
                                    if not member.is_dir():
                                        saved.append(dest)
                        except zipfile.BadZipFile:
                            self.w.output.result(f"✖ {name} wasn't a valid zip", False)
                    next_one()

                gh_api.download(self.gh, art["archive_download_url"], got)

            next_one()

        def finished(saved):
            self._downloaded_run = self.run.get("id")
            if not saved:
                self.message.emit("Nothing was downloaded.")
                return
            for path in saved:
                size = os.path.getsize(path)
                self.w.output.result(f"✔ {os.path.relpath(path, self.w.folder)}  "
                                     f"({size / 1048576:.1f} MB)" if size > 1048576 else
                                     f"✔ {os.path.relpath(path, self.w.folder)}  ({size // 1024} KB)", True)
            self.message.emit(f"✔ Downloaded {len(saved)} file{'s' if len(saved) != 1 else ''} to dist/cloud/")
            box = QMessageBox(self.w)
            box.setWindowTitle("Cloud Build finished")
            box.setText("Downloaded to dist/cloud/:\n\n" + "\n".join(f"• {os.path.relpath(p, target)}" for p in saved))
            open_btn = box.addButton("Open Folder", QMessageBox.AcceptRole)
            box.addButton(QMessageBox.Close)
            box.exec()
            if box.clickedButton() is open_btn:
                QDesktopServices.openUrl(QUrl.fromLocalFile(target))

        gh_api.list_artifacts(self.gh, self.owner, self.repo, self.run["id"], got_list)

    def cancel(self):
        if not self.run or self.run.get("status") == "completed":
            return
        if QMessageBox.question(self.w, "Cancel Cloud Build", "Stop this Cloud Build on GitHub?") != QMessageBox.Yes:
            return
        gh_api.cancel_run(self.gh, self.owner, self.repo, self.run["id"],
                          lambda ok, err: self.message.emit("Cancelling…" if ok else f"⚠ Couldn't cancel: {err}"))

    def open_on_github(self):
        url = (self.run or {}).get("html_url") or (f"https://github.com/{self.owner}/{self.repo}/actions" if self.owner else "")
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def refresh(self):
        """Show the latest Cloud Build of this project (also after restarting Py Design Studio)."""
        if not self.w.folder or not self.w.account.signed_in:
            self.message.emit("Open a GitHub project and sign in to see Cloud Builds.")
            return
        parsed = parse_github(self.w.scm.status.remote_url)
        if not parsed:
            self.message.emit("This project isn't on GitHub yet (Git → Publish to GitHub…).")
            return
        self.owner, self.repo = parsed

        def got(runs, error):
            if error:
                self.message.emit(f"⚠ {error}")
                return
            if not runs:
                self.run, self.jobs = None, []
                self.run_changed.emit(None, [])
                self.message.emit("No Cloud Builds yet. Click Start Cloud Build…")
                return
            self.run = runs[0]
            if self.run.get("status") != "completed" and not self._mode:
                self._mode = "watch"
            self._got_run(self.run, "")

        gh_api.list_runs(self.gh, self.owner, self.repo, workflow.WORKFLOW_FILE, got)
