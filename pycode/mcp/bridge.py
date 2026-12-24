"""stdio ⇄ HTTP bridge: lets AI tools that start a command (Claude Desktop, Claude Code, most local AI apps)
talk to the MCP server inside a running Py Design Studio.

    python run.py --mcp-bridge [--info /path/to/mcp.json]      (installed app: pycode --mcp-bridge)

Reads newline-delimited JSON-RPC on stdin, forwards each message to Py Design Studio's endpoint with the token from
mcp.json, and writes the replies to stdout. If Py Design Studio isn't running it is started. If Py Design Studio restarts,
the bridge reconnects and repeats the handshake. No Qt here: it starts fast and uses the standard library only.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request


def default_info_path() -> str:
    """Same folder as the app's settings.json (Qt's AppConfigLocation for the app id py-design-studio).
    Before the app has started once after the rename from PyCode, the old folder is used."""
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Preferences")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    new = os.path.join(base, "py-design-studio", "mcp.json")
    old = os.path.join(base, "PyCode", "mcp.json")
    return old if not os.path.isdir(os.path.dirname(new)) and os.path.isfile(old) else new


def log(text: str):
    sys.stderr.write(f"[py-design-studio-bridge] {text}\n")
    sys.stderr.flush()


def _alive(pid: int) -> bool:
    if not pid:
        return False
    if sys.platform.startswith("win"):
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


class Bridge:
    def __init__(self, info_file: str, launch: list[str] | None):
        self.info_file = info_file
        self.launch = launch
        self.info: dict = {}
        self.session = ""
        self.init_message = None
        self.launched = False

    def read_info(self) -> dict:
        try:
            with open(self.info_file, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    def ensure_server(self) -> bool:
        info = self.read_info()
        if info.get("port") and _alive(info.get("pid", 0)) and self._reachable(info):
            self.info = info
            return True
        if self.launch and not self.launched:
            log("Py Design Studio isn't running; starting it…")
            kwargs = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
            if sys.platform.startswith("win"):
                kwargs["creationflags"] = 0x00000008 | 0x00000200        # DETACHED_PROCESS | NEW_PROCESS_GROUP
            else:
                kwargs["start_new_session"] = True
            subprocess.Popen(self.launch, **kwargs)
            self.launched = True
        deadline = time.time() + (40 if self.launch else 2)
        while time.time() < deadline:
            info = self.read_info()
            if info.get("port") and _alive(info.get("pid", 0)) and self._reachable(info):
                self.info = info
                return True
            time.sleep(0.5)
        return False

    def _reachable(self, info: dict) -> bool:
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/mcp", method="GET",
                                         headers={"Authorization": f"Bearer {info.get('token', '')}"})
            urllib.request.urlopen(req, timeout=2)
        except urllib.error.HTTPError as exc:
            return exc.code in (405, 400)
        except (OSError, ValueError):
            return False
        return True

    def post(self, message) -> tuple[int, str, dict]:
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   "Authorization": f"Bearer {self.info.get('token', '')}"}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        req = urllib.request.Request(f"http://127.0.0.1:{self.info['port']}/mcp",
                                     data=json.dumps(message).encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=3600) as resp:
                return resp.status, resp.read().decode("utf-8"), dict(resp.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", errors="replace"), dict(exc.headers or {})

    def forward(self, message) -> str | None:
        """Send one message (or batch); returns the reply text for stdout, or None."""
        is_init = isinstance(message, dict) and message.get("method") == "initialize"
        if is_init:
            self.init_message = message
            self.session = ""
        for attempt in range(2):
            if not self.info and not self.ensure_server():
                return self._fail(message, "Py Design Studio isn't running, or its MCP server is turned off "
                                           "(in Py Design Studio: AI → Connect AI Tools…).")
            try:
                status, body, headers = self.post(message)
            except OSError:
                self.info = {}
                if attempt == 0 and self.ensure_server() and self._rehandshake(is_init):
                    continue
                return self._fail(message, "Lost the connection to Py Design Studio.")
            if status in (401, 404) and attempt == 0:          # Py Design Studio restarted: new token / sessions
                self.info = {}
                if self.ensure_server() and self._rehandshake(is_init):
                    continue
            sid = {k.lower(): v for k, v in headers.items()}.get("mcp-session-id")
            if sid:
                self.session = sid
            if status == 202 or not body:
                return None
            if status >= 400:
                return self._fail(message, f"Py Design Studio answered HTTP {status}: {body[:200]}")
            return body.strip()
        return self._fail(message, "Couldn't reach Py Design Studio.")

    def _rehandshake(self, is_init: bool) -> bool:
        self.session = ""
        if is_init or not self.init_message:
            return True
        status, body, headers = self.post(self.init_message)
        sid = {k.lower(): v for k, v in headers.items()}.get("mcp-session-id")
        if status != 200 or not sid:
            return False
        self.session = sid
        self.post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        log("reconnected to Py Design Studio")
        return True

    @staticmethod
    def _fail(message, text: str) -> str | None:
        items = message if isinstance(message, list) else [message]
        errors = [{"jsonrpc": "2.0", "id": m.get("id"), "error": {"code": -32000, "message": text}}
                  for m in items if isinstance(m, dict) and "id" in m]
        if not errors:
            log(text)
            return None
        return json.dumps(errors if isinstance(message, list) else errors[0])

    def serve(self):
        for raw in sys.stdin:
            line = raw.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None,
                                             "error": {"code": -32700, "message": "Parse error"}}) + "\n")
                sys.stdout.flush()
                continue
            reply = self.forward(message)
            if reply:
                sys.stdout.write(reply.replace("\n", " ") + "\n")
                sys.stdout.flush()
        if self.session and self.info:
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{self.info['port']}/mcp", method="DELETE", headers={
                    "Authorization": f"Bearer {self.info.get('token', '')}", "Mcp-Session-Id": self.session})
                urllib.request.urlopen(req, timeout=2)
            except (OSError, ValueError):
                pass


def main(argv: list[str]) -> int:
    info = default_info_path()
    if "--info" in argv:
        i = argv.index("--info")
        if i + 1 < len(argv):
            info = argv[i + 1]
    no_launch = "--no-launch" in argv
    if getattr(sys, "frozen", False):
        launch = [sys.executable]
    else:
        launch = [sys.executable, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                               "run.py")]
    try:
        Bridge(info, None if no_launch else launch).serve()
    except KeyboardInterrupt:
        pass
    return 0
