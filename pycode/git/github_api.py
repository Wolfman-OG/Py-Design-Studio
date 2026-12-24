"""Small asynchronous GitHub API client (Qt networking, no extra packages).

Sign-in uses GitHub's *device flow*: Py Design Studio shows a short code, you enter it on
github.com, and Py Design Studio receives a token. It needs the Client ID of an OAuth App
with "Enable Device Flow" ticked (see the build guide). A personal access token
can be pasted instead.

The API and sign-in addresses are settings (github.api_url / github.web_url) so
GitHub Enterprise can be used, and so Py Design Studio can be tested against a local server.
"""
import base64
import datetime
import json

from PySide6.QtCore import QByteArray, QObject, QTimer, QUrl, QUrlQuery
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

SCOPES = "repo workflow read:user"     # workflow: needed to push GitHub Actions files (Phase 7)


class GitHubError(Exception):
    pass


class GitHub(QObject):
    def __init__(self, settings, token_provider, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.token_provider = token_provider
        self.net = QNetworkAccessManager(self)

    # ---- plumbing -------------------------------------------------------------
    @property
    def api(self) -> str:
        return (self.settings.get("github.api_url") or "https://api.github.com").rstrip("/")

    @property
    def web(self) -> str:
        return (self.settings.get("github.web_url") or "https://github.com").rstrip("/")

    def _request(self, method: str, url: str, callback, body=None, token: str | None = None,
                 form: dict | None = None):
        """callback(status_code, data_or_None, error_message)"""
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(30000)
        request.setRawHeader(b"Accept", b"application/vnd.github+json" if form is None else b"application/json")
        request.setRawHeader(b"X-GitHub-Api-Version", b"2022-11-28")
        request.setRawHeader(b"User-Agent", b"Py Design Studio")
        tok = self.token_provider() if token is None else token
        if tok and form is None:
            request.setRawHeader(b"Authorization", f"Bearer {tok}".encode())
        data = QByteArray()
        if form is not None:
            query = QUrlQuery()
            for k, v in form.items():
                query.addQueryItem(k, v)
            data = QByteArray(query.toString(QUrl.FullyEncoded).encode())
            request.setHeader(QNetworkRequest.ContentTypeHeader, "application/x-www-form-urlencoded")
        elif body is not None:
            data = QByteArray(json.dumps(body).encode())
            request.setHeader(QNetworkRequest.ContentTypeHeader, "application/json")
        reply = self.net.sendCustomRequest(request, method.encode(), data)

        def done():
            status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) or 0
            raw = bytes(reply.readAll())
            payload = None
            if raw:
                try:
                    payload = json.loads(raw.decode("utf-8"))
                except ValueError:
                    payload = None
            error = ""
            if reply.error() != QNetworkReply.NoError and not status:
                error = reply.errorString()
            elif status >= 400:
                error = (payload or {}).get("message", f"HTTP {status}") if isinstance(payload, dict) else f"HTTP {status}"
                if status == 401:
                    error = "GitHub rejected the sign-in (token expired or revoked). Sign in again."
            reply.deleteLater()
            callback(status, payload, error)

        reply.finished.connect(done)
        return reply

    # ---- sign-in ----------------------------------------------------------------
    def start_device_flow(self, client_id: str, callback):
        """callback(info_or_None, error). info: device_code, user_code, verification_uri, interval, expires_in"""
        def done(status, data, error):
            if isinstance(data, dict) and "device_code" in data:
                callback(data, "")
            else:
                callback(None, error or (data or {}).get("error_description") or "GitHub didn't return a sign-in code.")
        self._request("POST", f"{self.web}/login/device/code", done, form={"client_id": client_id, "scope": SCOPES})

    def poll_device_token(self, client_id: str, device_code: str, interval: int, callback, cancelled=lambda: False):
        """Polls until GitHub returns a token. callback(token_or_empty, error)."""
        state = {"interval": max(interval, 5)}

        def ask():
            if cancelled():
                return
            self._request("POST", f"{self.web}/login/oauth/access_token", answer,
                          form={"client_id": client_id, "device_code": device_code,
                                "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})

        def answer(status, data, error):
            if cancelled():
                return
            data = data or {}
            if data.get("access_token"):
                callback(data["access_token"], "")
            elif data.get("error") == "authorization_pending":
                QTimer.singleShot(state["interval"] * 1000, ask)
            elif data.get("error") == "slow_down":
                state["interval"] = int(data.get("interval", state["interval"] + 5))
                QTimer.singleShot(state["interval"] * 1000, ask)
            else:
                messages = {"expired_token": "The code expired. Please start again.",
                            "access_denied": "Sign-in was cancelled on GitHub.",
                            "incorrect_client_credentials": "The OAuth App Client ID is not valid.",
                            "device_flow_disabled": "Device Flow isn't enabled for this OAuth App."}
                callback("", messages.get(data.get("error"), error or data.get("error_description") or "Sign-in failed."))

        QTimer.singleShot(state["interval"] * 1000, ask)

    def get_user(self, callback, token: str | None = None):
        """callback(user_dict_or_None, error)"""
        self._request("GET", f"{self.api}/user", lambda s, d, e: callback(d if not e else None, e), token=token)

    # ---- repositories ------------------------------------------------------------
    def list_repos(self, callback):
        """callback(list_of_repos, error) — your repos, most recently updated first (up to 100)."""
        self._request("GET", f"{self.api}/user/repos?per_page=100&sort=updated&affiliation=owner,collaborator,organization_member",
                      lambda s, d, e: callback(d if isinstance(d, list) else [], e))

    def create_repo(self, name: str, description: str, private: bool, callback):
        """callback(repo_dict_or_None, error)"""
        body = {"name": name, "description": description, "private": private, "auto_init": False}
        self._request("POST", f"{self.api}/user/repos", lambda s, d, e: callback(d if not e else None, e), body=body)

    # ---- file contents (used to publish extensions) ----------------------------------
    def get_file(self, owner: str, repo: str, path: str, callback, branch: str = "main"):
        """callback(text_or_None, sha_or_None, error). Missing file → (None, None, '')."""
        def done(status, data, error):
            if status == 404:
                callback(None, None, "")
            elif error:
                callback(None, None, error)
            else:
                text = base64.b64decode(data.get("content", "")).decode("utf-8")
                callback(text, data.get("sha"), "")
        self._request("GET", f"{self.api}/repos/{owner}/{repo}/contents/{path}?ref={branch}", done)

    def put_file(self, owner: str, repo: str, path: str, text: str, message: str, sha: str | None, callback,
                 branch: str = "main"):
        """Create or update a file with one commit. callback(ok, error)."""
        body = {"message": message, "content": base64.b64encode(text.encode("utf-8")).decode("ascii"), "branch": branch}
        if sha:
            body["sha"] = sha
        self._request("PUT", f"{self.api}/repos/{owner}/{repo}/contents/{path}",
                      lambda s, d, e: callback(not e, e), body=body)


# ---- GitHub Actions (Cloud Build) ----------------------------------------------------------
def get_repo(gh: GitHub, owner: str, repo: str, callback):
    """callback(repo_dict_or_None, error)"""
    gh._request("GET", f"{gh.api}/repos/{owner}/{repo}", lambda s, d, e: callback(d if not e else None, e))


def dispatch_workflow(gh: GitHub, owner: str, repo: str, workflow: str, ref: str, callback):
    """Start a workflow_dispatch run. callback(ok, error)"""
    gh._request("POST", f"{gh.api}/repos/{owner}/{repo}/actions/workflows/{workflow}/dispatches",
                lambda s, d, e: callback(s == 204 or (not e and s < 300), e or ("" if s < 300 else f"HTTP {s}")),
                body={"ref": ref})


def list_runs(gh: GitHub, owner: str, repo: str, workflow: str, callback, branch: str = ""):
    """callback(list_of_runs, error) — newest first."""
    query = "?per_page=10" + (f"&branch={branch}" if branch else "")
    gh._request("GET", f"{gh.api}/repos/{owner}/{repo}/actions/workflows/{workflow}/runs{query}",
                lambda s, d, e: callback((d or {}).get("workflow_runs", []) if not e else [], e))


def get_run(gh: GitHub, owner: str, repo: str, run_id: int, callback):
    gh._request("GET", f"{gh.api}/repos/{owner}/{repo}/actions/runs/{run_id}",
                lambda s, d, e: callback(d if not e else None, e))


def list_jobs(gh: GitHub, owner: str, repo: str, run_id: int, callback):
    """callback(list_of_jobs, error). Each job has name, status, conclusion, steps, started_at, completed_at."""
    gh._request("GET", f"{gh.api}/repos/{owner}/{repo}/actions/runs/{run_id}/jobs",
                lambda s, d, e: callback((d or {}).get("jobs", []) if not e else [], e))


def cancel_run(gh: GitHub, owner: str, repo: str, run_id: int, callback):
    gh._request("POST", f"{gh.api}/repos/{owner}/{repo}/actions/runs/{run_id}/cancel",
                lambda s, d, e: callback(s in (202, 204) or not e, e))


def list_artifacts(gh: GitHub, owner: str, repo: str, run_id: int, callback):
    gh._request("GET", f"{gh.api}/repos/{owner}/{repo}/actions/runs/{run_id}/artifacts",
                lambda s, d, e: callback((d or {}).get("artifacts", []) if not e else [], e))


def download(gh: GitHub, url: str, callback, progress=None):
    """Download a GitHub API file that redirects to storage (artifacts, logs).
    The token is only sent to GitHub, not to the storage server. callback(bytes_or_None, error)."""
    def fetch(target: str, with_token: bool):
        request = QNetworkRequest(QUrl(target))
        request.setTransferTimeout(300000)
        request.setRawHeader(b"User-Agent", b"Py Design Studio")
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        if with_token and gh.token_provider():
            request.setRawHeader(b"Authorization", f"Bearer {gh.token_provider()}".encode())
            request.setRawHeader(b"Accept", b"application/vnd.github+json")
        reply = gh.net.get(request)
        if progress:
            reply.downloadProgress.connect(progress)

        def done():
            status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) or 0
            if status in (301, 302, 303, 307, 308):
                location = reply.attribute(QNetworkRequest.RedirectionTargetAttribute)   # QUrl
                reply.deleteLater()
                fetch(QUrl(target).resolved(QUrl(location)).toString(), False)
                return
            data = bytes(reply.readAll())
            error = "" if 200 <= status < 300 else (reply.errorString() or f"HTTP {status}")
            reply.deleteLater()
            callback(data if not error else None, error)

        reply.finished.connect(done)

    fetch(url, True)


def job_logs(gh: GitHub, owner: str, repo: str, job_id: int, callback):
    """callback(text, error)"""
    download(gh, f"{gh.api}/repos/{owner}/{repo}/actions/jobs/{job_id}/logs",
             lambda data, err: callback(data.decode("utf-8", "replace") if data else "", err))


def publish_extension(gh: GitHub, owner: str, repo: str, manifest: dict, callback):
    """Upload extensions/<id>/manifest.json and an updated index.json to the registry repo.
    callback(ok, message)."""
    from pycode.extensions.manifest import CATEGORIES, validate

    problems = validate(manifest)
    if problems:
        callback(False, "; ".join(problems))
        return
    ext_id = manifest["id"]
    manifest_path = f"extensions/{ext_id}/manifest.json"
    manifest_text = json.dumps(manifest, indent=2) + "\n"

    def got_manifest(text, sha, error):
        if error:
            callback(False, f"Couldn't read {manifest_path}: {error}")
            return
        verb = "Update" if sha else "Add"
        gh.put_file(owner, repo, manifest_path, manifest_text, f"{verb} extension {ext_id} {manifest['version']}", sha,
                    lambda ok, err: put_index() if ok else callback(False, f"Couldn't upload the manifest: {err}"))

    def put_index():
        gh.get_file(owner, repo, "index.json", got_index)

    def got_index(text, sha, error):
        if error:
            callback(False, f"Couldn't read index.json: {error}")
            return
        try:
            index = json.loads(text) if text else {"schema": 1, "name": "Py Design Studio Extensions", "publisher": owner,
                                                   "quick_picks": {}, "extensions": []}
        except ValueError:
            callback(False, "The registry's index.json isn't valid JSON.")
            return
        exts = [m for m in index.get("extensions", []) if m.get("id") != ext_id] + [manifest]
        order = {c: i for i, c in enumerate(CATEGORIES)}
        exts.sort(key=lambda m: (order.get(m.get("category"), 99), m.get("name", "").lower()))
        index["extensions"] = exts
        index["updated"] = datetime.date.today().isoformat()
        gh.put_file(owner, repo, "index.json", json.dumps(index, indent=2) + "\n",
                    f"Rebuild index.json ({ext_id} {manifest['version']})", sha,
                    lambda ok, err: callback(ok, "Published" if ok else f"Couldn't update index.json: {err}"))

    gh.get_file(owner, repo, manifest_path, got_manifest)
