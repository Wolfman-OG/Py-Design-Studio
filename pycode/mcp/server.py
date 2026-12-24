"""Py Design Studio's MCP server: Streamable HTTP on 127.0.0.1 (JSON responses), protected by a bearer token.

Connection details are written to <config>/mcp.json (readable by this user only) so the stdio
bridge (pycode --mcp-bridge) and the Connect AI Tools dialog can find the server.
"""
import json
import os
import secrets
import stat
import time
import uuid

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QHostAddress, QTcpServer

from pycode import __version__

PROTOCOL_VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]
MAX_BODY = 32 * 1024 * 1024
MAX_TEXT = 200_000                     # characters returned per tool result

KNOWN_CLIENTS = {"claude-ai": "Claude Desktop", "claude-code": "Claude Code", "mcp": "MCP client"}

INSTRUCTIONS = """You are connected to Py Design Studio, a desktop IDE, and work inside the project the user has open.
Paths are relative to the project folder. Start with get_project_info. Prefer edit_file (exact text replacement)
for changes to existing files and write_file for new files. Use build / run_program to check your work and
get_problems for errors. Changes and commands may need the user's approval in Py Design Studio; if one is denied,
don't retry it — ask the user instead."""


def info_path(config_dir: str) -> str:
    return os.path.join(config_dir, "mcp.json")


class _Connection(QObject):
    """One HTTP request/response on a socket (Connection: close)."""

    def __init__(self, sock, server):
        super().__init__(server)
        self.sock = sock
        self.server = server
        self.buf = b""
        self.done = False
        sock.readyRead.connect(self._read)
        sock.disconnected.connect(self._gone)
        QTimer.singleShot(30_000, self._timeout_headers)

    def _gone(self):
        self.done = True
        self.sock.deleteLater()
        self.deleteLater()

    def _timeout_headers(self):
        if not self.done and b"\r\n\r\n" not in self.buf:
            self.reply(408, b"")

    def _read(self):
        self.buf += bytes(self.sock.readAll())
        if len(self.buf) > MAX_BODY + 65536:
            self.reply(413, b"")
            return
        head, sep, body = self.buf.partition(b"\r\n\r\n")
        if not sep:
            return
        lines = head.decode("latin-1").split("\r\n")
        try:
            method, path, _ = lines[0].split(" ", 2)
        except ValueError:
            self.reply(400, b"")
            return
        headers = {}
        for line in lines[1:]:
            k, _, v = line.partition(":")
            headers[k.strip().lower()] = v.strip()
        length = int(headers.get("content-length", "0") or 0)
        if len(body) < length:
            return
        self.sock.readyRead.disconnect(self._read)
        self.server._handle_http(self, method, path, headers, body[:length])

    def reply(self, code: int, body: bytes, content_type: str = "application/json", extra: dict | None = None):
        if self.done:
            return
        self.done = True
        reason = {200: "OK", 202: "Accepted", 400: "Bad Request", 401: "Unauthorized", 403: "Forbidden",
                  404: "Not Found", 405: "Method Not Allowed", 408: "Request Timeout", 413: "Payload Too Large",
                  503: "Service Unavailable"}.get(code, "OK")
        head = [f"HTTP/1.1 {code} {reason}", f"Content-Length: {len(body)}", "Connection: close",
                "Cache-Control: no-store"]
        if body:
            head.append(f"Content-Type: {content_type}")
        for k, v in (extra or {}).items():
            head.append(f"{k}: {v}")
        self.sock.write(("\r\n".join(head) + "\r\n\r\n").encode("latin-1") + body)
        self.sock.flush()
        self.sock.disconnectFromHost()


class McpServer(QObject):
    activity = Signal(dict)             # one entry for the AI ACTIVITY log
    clients_changed = Signal()
    state_changed = Signal(bool)        # running?

    def __init__(self, window, config_dir: str):
        super().__init__(window)
        self.w = window
        self.config_dir = config_dir
        self.tcp: QTcpServer | None = None
        self.token = ""
        self.port = 0
        self.sessions: dict[str, dict] = {}     # session id -> {"client": name, "version": …, "seen": t}
        from pycode.mcp.approvals import Approvals
        from pycode.mcp.tools import ToolBox
        self.approvals = Approvals(window)
        self.tools = ToolBox(window)

    # ---- start / stop -------------------------------------------------------------
    @property
    def running(self) -> bool:
        return self.tcp is not None and self.tcp.isListening()

    def _load_info(self) -> dict:
        try:
            with open(info_path(self.config_dir), encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    def start(self) -> bool:
        if self.running:
            return True
        info = self._load_info()
        self.token = info.get("token") or secrets.token_urlsafe(32)
        wanted = int(self.w.settings.get("mcp.port", 0) or info.get("port") or 0)
        self.tcp = QTcpServer(self)
        self.tcp.newConnection.connect(self._accept)
        if not (wanted and self.tcp.listen(QHostAddress.LocalHost, wanted)):
            if not self.tcp.listen(QHostAddress.LocalHost, 0):
                self.w.output.log(f"MCP server couldn't start: {self.tcp.errorString()}")
                self.tcp = None
                return False
        self.port = self.tcp.serverPort()
        self._write_info()
        self.state_changed.emit(True)
        return True

    def stop(self):
        if self.tcp:
            self.tcp.close()
            self.tcp = None
        self.sessions.clear()
        info = self._load_info()
        if info.get("pid") == os.getpid():
            info["pid"] = 0
            self._write_json(info)
        self.state_changed.emit(False)
        self.clients_changed.emit()

    def regenerate_token(self):
        self.token = secrets.token_urlsafe(32)
        self.sessions.clear()
        self._write_info()
        self.clients_changed.emit()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/mcp" if self.running else ""

    def _write_info(self):
        self._write_json({"port": self.port, "token": self.token, "pid": os.getpid(), "url": self.url,
                          "version": __version__})

    def _write_json(self, data: dict):
        os.makedirs(self.config_dir, exist_ok=True)
        path = info_path(self.config_dir)
        tmp = path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp, path)

    def connected_clients(self) -> list[dict]:
        cutoff = time.time() - 15 * 60
        return [s for s in self.sessions.values() if s["seen"] > cutoff]

    # ---- HTTP -----------------------------------------------------------------------
    def _accept(self):
        while self.tcp and self.tcp.hasPendingConnections():
            _Connection(self.tcp.nextPendingConnection(), self)

    def _handle_http(self, conn: _Connection, method: str, path: str, headers: dict, body: bytes):
        origin = headers.get("origin", "")
        if origin and not any(origin.startswith(p) for p in ("http://127.0.0.1", "http://localhost", "null")):
            conn.reply(403, b'{"error":"origin not allowed"}')       # DNS-rebinding protection
            return
        if path.split("?")[0] != "/mcp":
            conn.reply(404, b"")
            return
        if not secrets.compare_digest(headers.get("authorization", ""), f"Bearer {self.token}"):
            conn.reply(401, b'{"error":"missing or wrong token"}', extra={"WWW-Authenticate": "Bearer"})
            return
        session_id = headers.get("mcp-session-id", "")
        if method == "DELETE":
            self.sessions.pop(session_id, None)
            self.clients_changed.emit()
            conn.reply(200, b"")
            return
        if method != "POST":
            conn.reply(405, b"", extra={"Allow": "POST, DELETE"})
            return
        try:
            message = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            conn.reply(400, json.dumps(_error(None, -32700, "Parse error")).encode())
            return
        batch = isinstance(message, list)
        messages = message if batch else [message]
        sessionless = ("initialize", "server/discover", "ping")       # discover: 2026-07-28 probe → we answer
        is_init = all(isinstance(m, dict) and m.get("method") in sessionless for m in messages)  # "not found"
        if not is_init:
            if session_id not in self.sessions:
                conn.reply(404 if session_id else 400,
                           json.dumps(_error(None, -32000, "Unknown or missing session; initialize again")).encode())
                return
            self.sessions[session_id]["seen"] = time.time()
        responses: list = []
        pending = [m for m in messages if isinstance(m, dict) and "id" in m and "method" in m]
        extra = {}

        def finish():
            if not pending and not responses:
                conn.reply(202, b"", extra=extra)
            elif len(responses) == len(pending):
                out = responses if batch else responses[0]
                conn.reply(200, json.dumps(out, ensure_ascii=False).encode("utf-8"), extra=extra)

        for m in messages:
            if not isinstance(m, dict) or m.get("jsonrpc") != "2.0":
                continue
            if "method" not in m:            # a response from the client (we never ask) — ignore
                continue
            if m.get("method") == "initialize":
                session_id = uuid.uuid4().hex
                extra["Mcp-Session-Id"] = session_id
            if "id" not in m:                # notification
                continue

            def respond(result=None, error=None, rid=m["id"]):
                responses.append(_error(rid, *error) if error else {"jsonrpc": "2.0", "id": rid, "result": result})
                finish()
            self._dispatch(m, session_id, respond)
        finish()

    # ---- MCP methods ------------------------------------------------------------------
    def _dispatch(self, m: dict, session_id: str, respond):
        method, params = m.get("method"), m.get("params") or {}
        if method == "initialize":
            requested = params.get("protocolVersion", "")
            version = requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
            client = params.get("clientInfo") or {}
            name = client.get("title") or KNOWN_CLIENTS.get(client.get("name", ""), client.get("name") or "AI tool")
            self.sessions[session_id] = {"id": session_id, "client": name,
                                         "client_version": client.get("version", ""), "version": version,
                                         "seen": time.time(), "since": time.time()}
            self.clients_changed.emit()
            self.activity.emit({"time": time.time(), "client": self.sessions[session_id]["client"],
                                "tool": "connected", "summary": f"protocol {version}", "result": "ok", "ms": 0})
            respond({"protocolVersion": version,
                     "capabilities": {"tools": {"listChanged": False}},
                     "serverInfo": {"name": "py-design-studio", "title": "Py Design Studio", "version": __version__},
                     "instructions": INSTRUCTIONS})
        elif method == "ping":
            respond({})
        elif method == "tools/list":
            respond({"tools": self.tools.definitions()})
        elif method == "tools/call":
            self._call_tool(session_id, params, respond)
        elif method in ("resources/list", "prompts/list"):
            respond({method.split("/")[0]: []})
        else:
            respond(error=(-32601, f"Method not found: {method}"))

    def _call_tool(self, session_id: str, params: dict, respond):
        name = params.get("name", "")
        if not self.tools.get(name):
            respond(error=(-32602, f"Unknown tool: {name}"))
            return
        client = self.sessions.get(session_id, {}).get("client", "AI tool")
        self.invoke(client, name, params.get("arguments") or {},
                    lambda text, is_error: respond({"content": [{"type": "text", "text": text}],
                                                    "isError": bool(is_error)}))

    def invoke(self, client: str, name: str, args: dict, finish):
        """Run a tool with the user's approval rules and log it. finish(text, is_error). Used by MCP clients
        and by Py Design Studio's own AI chat."""
        tool = self.tools.get(name)
        if not tool:
            finish(f"Unknown tool: {name}", True)
            return
        started = time.time()
        summary = self.tools.summarize(name, args)

        def log(result: str, detail: str = ""):
            self.activity.emit({"time": started, "client": client, "tool": name, "summary": summary,
                                "result": result, "ms": int((time.time() - started) * 1000),
                                "args": args, "detail": detail})

        def done(text, is_error=False):
            if not isinstance(text, str):
                text = json.dumps(text, indent=2, ensure_ascii=False)
            if len(text) > MAX_TEXT:
                text = text[:MAX_TEXT] + f"\n… (cut: {len(text) - MAX_TEXT} more characters)"
            log("error" if is_error else "ok", text)
            finish(text, bool(is_error))

        def run():
            try:
                tool.handler(args, done)
            except Exception as exc:             # a tool bug must never take the server down
                done(f"Py Design Studio error in {name}: {type(exc).__name__}: {exc}", True)

        if tool.risk == "read":
            run()
            return

        def decided(allowed: bool, reason: str = ""):
            if allowed:
                run()
            else:
                text = reason or "The user denied this in Py Design Studio. Don't try again; ask the user what they'd like instead."
                log("denied", text)
                finish(text, True)

        def got_details(details: dict):
            if details.get("error"):
                done(details["error"], True)
                return
            self.approvals.request(client, tool, args, details, decided)
        try:
            self.tools.approval_details(name, args, got_details)
        except Exception as exc:
            done(f"{type(exc).__name__}: {exc}", True)


def _error(rid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}
