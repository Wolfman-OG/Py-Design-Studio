"""AI providers: Ollama (local), Anthropic (Claude) and any OpenAI-compatible API (OpenAI, LM Studio,
OpenRouter, Groq…). Streaming chat with tool calling, model lists and short code completions.

Conversation history uses one neutral format and is converted per provider:
    {"role": "user", "content": str}
    {"role": "assistant", "content": str, "tool_calls": [{"id", "name", "args": dict}]}
    {"role": "tool", "id": str, "name": str, "content": str, "is_error": bool}
"""
import json
import uuid

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from pycode.git import credentials

KINDS = {"ollama": "Ollama (local)", "anthropic": "Anthropic (Claude)", "openai": "OpenAI-compatible"}
DEFAULT_URLS = {"ollama": "http://localhost:11434", "anthropic": "https://api.anthropic.com",
                "openai": "https://api.openai.com/v1"}
SUGGESTED = {
    "ollama": {"chat": ["qwen2.5-coder:7b", "llama3.1:8b"], "completion": ["qwen2.5-coder:1.5b", "qwen2.5-coder:7b"]},
    "anthropic": {"chat": ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"],
                  "completion": ["claude-haiku-5-5", "claude-sonnet-5-5"]},
    "openai": {"chat": [], "completion": []},
}
ANTHROPIC_VERSION = "2023-06-01"


def api_key(kind: str) -> str:
    return credentials.load_secret(f"ai-{kind}-key") if kind != "ollama" else ""


class ProviderConfig:
    def __init__(self, settings, kind: str, purpose: str):
        self.kind = kind
        self.url = (settings.get(f"ai.{kind}.url") or DEFAULT_URLS[kind]).rstrip("/")
        self.model = settings.get(f"ai.{kind}.{purpose}_model") or ""
        self.key = api_key(kind)

    @classmethod
    def for_purpose(cls, settings, purpose: str) -> "ProviderConfig":
        kind = settings.get(f"ai.{purpose}_provider") or "ollama"
        return cls(settings, kind if kind in KINDS else "ollama", purpose)

    def problem(self) -> str:
        if not self.model:
            return f"Choose a model for {KINDS[self.kind]} in Preferences → AI Models."
        if self.kind == "anthropic" and not self.key:
            return "Add your Anthropic API key in Preferences → AI Models."
        if self.kind == "openai" and not self.key and "localhost" not in self.url and "127.0.0.1" not in self.url:
            return "Add your API key in Preferences → AI Models."
        return ""


def _error_text(status: int, body: bytes, kind: str) -> str:
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
        err = data.get("error")
        msg = err.get("message") if isinstance(err, dict) else (err or data.get("message"))
    except (ValueError, AttributeError):
        msg = body.decode("utf-8", errors="replace")[:300]
    hint = ""
    if status == 401:
        hint = " Check the API key in Preferences → AI Models."
    elif status == 404 and kind == "ollama":
        hint = " Is the model downloaded? (ollama pull <model>)"
    return f"{KINDS.get(kind, kind)} error {status}: {msg or 'no details'}{hint}"


class _Http(QObject):
    """Shared network access."""
    _nam: QNetworkAccessManager | None = None

    @classmethod
    def nam(cls) -> QNetworkAccessManager:
        if cls._nam is None:
            cls._nam = QNetworkAccessManager()
        return cls._nam


def _request(cfg: ProviderConfig, path: str, timeout_ms: int) -> QNetworkRequest:
    req = QNetworkRequest(QUrl(cfg.url + path))
    req.setHeader(QNetworkRequest.ContentTypeHeader, "application/json")
    req.setTransferTimeout(timeout_ms)
    if cfg.kind == "anthropic":
        req.setRawHeader(b"x-api-key", cfg.key.encode())
        req.setRawHeader(b"anthropic-version", ANTHROPIC_VERSION.encode())
    elif cfg.kind == "openai" and cfg.key:
        req.setRawHeader(b"Authorization", f"Bearer {cfg.key}".encode())
    return req


def list_models(cfg: ProviderConfig, callback):
    """callback(models: list[str], error: str)"""
    path = {"ollama": "/api/tags", "anthropic": "/v1/models?limit=100", "openai": "/models"}[cfg.kind]
    reply = _Http.nam().get(_request(cfg, path, 15000))

    def done():
        status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) or 0
        body = bytes(reply.readAll())
        reply.deleteLater()
        if reply.error() != QNetworkReply.NoError and not status:
            callback([], f"Couldn't reach {cfg.url}: {reply.errorString()}")
            return
        if status >= 400:
            callback([], _error_text(status, body, cfg.kind))
            return
        try:
            data = json.loads(body)
            names = [m["name"] for m in data.get("models", [])] if cfg.kind == "ollama" else \
                [m["id"] for m in data.get("data", [])]
            callback(sorted(names), "")
        except (ValueError, KeyError, TypeError) as exc:
            callback([], f"Unexpected answer: {exc}")
    reply.finished.connect(done)


# ---- conversions -----------------------------------------------------------------------------------
def _anthropic_messages(history: list[dict]) -> list[dict]:
    out = []
    for m in history:
        if m["role"] == "user":
            out.append({"role": "user", "content": m["content"]})
        elif m["role"] == "assistant":
            blocks = [{"type": "text", "text": m["content"]}] if m.get("content") else []
            blocks += [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": c.get("args") or {}}
                       for c in m.get("tool_calls", [])]
            out.append({"role": "assistant", "content": blocks or [{"type": "text", "text": "…"}]})
        elif m["role"] == "tool":
            block = {"type": "tool_result", "tool_use_id": m["id"], "content": m["content"] or "(empty)",
                     "is_error": bool(m.get("is_error"))}
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
    return out


def _openai_messages(history: list[dict], system: str) -> list[dict]:
    out = [{"role": "system", "content": system}] if system else []
    for m in history:
        if m["role"] == "user":
            out.append({"role": "user", "content": m["content"]})
        elif m["role"] == "assistant":
            msg = {"role": "assistant", "content": m.get("content") or None}
            if m.get("tool_calls"):
                msg["tool_calls"] = [{"id": c["id"], "type": "function",
                                      "function": {"name": c["name"], "arguments": json.dumps(c.get("args") or {})}}
                                     for c in m["tool_calls"]]
            out.append(msg)
        elif m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": m["id"], "content": m["content"]})
    return out


def _ollama_messages(history: list[dict], system: str) -> list[dict]:
    out = [{"role": "system", "content": system}] if system else []
    for m in history:
        if m["role"] == "user":
            out.append({"role": "user", "content": m["content"]})
        elif m["role"] == "assistant":
            msg = {"role": "assistant", "content": m.get("content") or ""}
            if m.get("tool_calls"):
                msg["tool_calls"] = [{"function": {"name": c["name"], "arguments": c.get("args") or {}}}
                                     for c in m["tool_calls"]]
            out.append(msg)
        elif m["role"] == "tool":
            out.append({"role": "tool", "content": m["content"], "tool_name": m.get("name", "")})
    return out


def _tool_specs(kind: str, tools: list[dict]) -> list[dict]:
    if kind == "anthropic":
        return [{"name": t["name"], "description": t["description"], "input_schema": t["inputSchema"]} for t in tools]
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["inputSchema"]}} for t in tools]


# ---- streaming chat ----------------------------------------------------------------------------------
class ChatStream(QObject):
    """One model turn. Emits text deltas, then finished(message) with the assistant message
    in the neutral format (content + tool_calls), or failed(error)."""
    delta = Signal(str)
    finished = Signal(dict)
    failed = Signal(str)

    def __init__(self, cfg: ProviderConfig, system: str, history: list[dict], tools: list[dict],
                 max_tokens: int = 4096, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.text = ""
        self.calls: dict = {}          # index/id -> {"id", "name", "json"/"args"}
        self.buf = b""
        self.stop_reason = ""
        self.aborted = False
        self.done = False
        kind = cfg.kind
        if kind == "anthropic":
            body = {"model": cfg.model, "max_tokens": max_tokens, "system": system,
                    "messages": _anthropic_messages(history), "stream": True}
            path = "/v1/messages"
        elif kind == "openai":
            body = {"model": cfg.model, "messages": _openai_messages(history, system), "stream": True}
            path = "/chat/completions"
        else:
            body = {"model": cfg.model, "messages": _ollama_messages(history, system), "stream": True}
            path = "/api/chat"
        if tools:
            body["tools"] = _tool_specs(kind, tools)
        self.reply = _Http.nam().post(_request(cfg, path, 180000), json.dumps(body).encode("utf-8"))
        self.reply.readyRead.connect(self._read)
        self.reply.finished.connect(self._finished)

    def abort(self):
        self.aborted = True
        if self.reply and self.reply.isRunning():
            self.reply.abort()

    def _status(self) -> int:
        return self.reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) or 0

    def _read(self):
        if self._status() >= 400:
            return                                   # read the error body when finished
        self.buf += bytes(self.reply.readAll())
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            self._line(line.decode("utf-8", errors="replace").strip())

    def _line(self, line: str):
        if not line:
            return
        kind = self.cfg.kind
        if kind in ("anthropic", "openai"):
            if not line.startswith("data:"):
                return
            line = line[5:].strip()
            if line == "[DONE]":
                return
        try:
            data = json.loads(line)
        except ValueError:
            return
        getattr(self, f"_{kind}")(data)

    def _emit(self, text: str):
        if text:
            self.text += text
            self.delta.emit(text)

    def _anthropic(self, d: dict):
        t = d.get("type")
        if t == "content_block_start":
            block = d.get("content_block", {})
            if block.get("type") == "tool_use":
                self.calls[d["index"]] = {"id": block["id"], "name": block["name"], "json": ""}
        elif t == "content_block_delta":
            delta = d.get("delta", {})
            if delta.get("type") == "text_delta":
                self._emit(delta.get("text", ""))
            elif delta.get("type") == "input_json_delta" and d.get("index") in self.calls:
                self.calls[d["index"]]["json"] += delta.get("partial_json", "")
        elif t == "message_delta":
            self.stop_reason = d.get("delta", {}).get("stop_reason") or self.stop_reason
        elif t == "error":
            self._fail(f"Anthropic error: {d.get('error', {}).get('message', d)}")

    def _openai(self, d: dict):
        for choice in d.get("choices", []):
            delta = choice.get("delta") or {}
            self._emit(delta.get("content") or "")
            for tc in delta.get("tool_calls") or []:
                slot = self.calls.setdefault(tc.get("index", 0), {"id": "", "name": "", "json": ""})
                slot["id"] = tc.get("id") or slot["id"]
                fn = tc.get("function") or {}
                slot["name"] = fn.get("name") or slot["name"]
                slot["json"] += fn.get("arguments") or ""
            if choice.get("finish_reason"):
                self.stop_reason = choice["finish_reason"]

    def _ollama(self, d: dict):
        if d.get("error"):
            self._fail(f"Ollama error: {d['error']}")
            return
        msg = d.get("message") or {}
        self._emit(msg.get("content") or "")
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            self.calls[len(self.calls)] = {"id": tc.get("id") or uuid.uuid4().hex[:12], "name": fn.get("name", ""),
                                           "args": fn.get("arguments") or {}}
        if d.get("done"):
            self.stop_reason = d.get("done_reason") or "stop"

    def _fail(self, message: str):
        if not self.done:
            self.done = True
            self.failed.emit(message)

    def _finished(self):
        if self.done:
            return
        status = self._status()
        if self.aborted:
            self.done = True
            self.finished.emit({"role": "assistant", "content": self.text, "tool_calls": [], "stopped": True})
            return
        if status >= 400:
            self._fail(_error_text(status, bytes(self.reply.readAll()), self.cfg.kind))
            return
        if self.reply.error() != QNetworkReply.NoError:
            what = "Ollama isn't running (start it, or check the address)" if self.cfg.kind == "ollama" else \
                f"Couldn't reach {self.cfg.url}"
            self._fail(f"{what}: {self.reply.errorString()}")
            return
        self.buf += bytes(self.reply.readAll())
        for line in self.buf.split(b"\n"):
            self._line(line.decode("utf-8", errors="replace").strip())
        calls = []
        for _, c in sorted(self.calls.items(), key=lambda kv: str(kv[0])):
            args = c.get("args")
            if args is None:
                try:
                    args = json.loads(c.get("json") or "{}")
                except ValueError:
                    args = {"_unparsed": c.get("json")}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {}
            calls.append({"id": c.get("id") or uuid.uuid4().hex[:12], "name": c.get("name", ""), "args": args})
        self.done = True
        self.reply.deleteLater()
        self.finished.emit({"role": "assistant", "content": self.text, "tool_calls": calls,
                            "stop_reason": self.stop_reason})


# ---- short completions (AI line completion) -------------------------------------------------------------
COMPLETION_SYSTEM = ("You are a code completion engine inside an IDE. Reply with ONLY the code to insert at "
                     "<CURSOR>: no explanations, no markdown fences, no repetition of the code before or after the "
                     "cursor. Finish the current line or statement; at most a few lines. If nothing fits, reply "
                     "with nothing.")


class Completion(QObject):
    finished = Signal(str, str)        # text, error

    def __init__(self, cfg: ProviderConfig, prefix: str, suffix: str, language: str, path: str,
                 fim: bool = True, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.fim = fim and cfg.kind == "ollama"
        user = f"File: {path or 'untitled'} ({language})\n<code>\n{prefix}<CURSOR>{suffix}\n</code>"
        if self.fim:
            body = {"model": cfg.model, "prompt": prefix, "suffix": suffix, "stream": False,
                    "options": {"temperature": 0.2, "num_predict": 128}}
            path_ = "/api/generate"
        elif cfg.kind == "anthropic":
            body = {"model": cfg.model, "max_tokens": 160, "temperature": 0.2, "system": COMPLETION_SYSTEM,
                    "messages": [{"role": "user", "content": user}]}
            path_ = "/v1/messages"
        elif cfg.kind == "openai":
            body = {"model": cfg.model, "max_tokens": 160, "temperature": 0.2,
                    "messages": [{"role": "system", "content": COMPLETION_SYSTEM}, {"role": "user", "content": user}]}
            path_ = "/chat/completions"
        else:
            body = {"model": cfg.model, "stream": False, "options": {"temperature": 0.2, "num_predict": 160},
                    "messages": [{"role": "system", "content": COMPLETION_SYSTEM}, {"role": "user", "content": user}]}
            path_ = "/api/chat"
        self.reply = _Http.nam().post(_request(cfg, path_, 30000), json.dumps(body).encode("utf-8"))
        self.reply.finished.connect(self._done)

    def abort(self):
        if self.reply.isRunning():
            self.reply.abort()

    def _done(self):
        status = self.reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) or 0
        body = bytes(self.reply.readAll())
        err = self.reply.error()
        self.reply.deleteLater()
        if err == QNetworkReply.OperationCanceledError:
            self.finished.emit("", "cancelled")
            return
        if status >= 400 or (err != QNetworkReply.NoError and not status):
            self.finished.emit("", _error_text(status, body, self.cfg.kind) if status else
                               f"Couldn't reach {self.cfg.url}: {self.reply.errorString()}")
            return
        try:
            data = json.loads(body)
            if self.fim:
                text = data.get("response", "")
            elif self.cfg.kind == "anthropic":
                text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
            elif self.cfg.kind == "openai":
                text = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
            else:
                text = (data.get("message") or {}).get("content", "")
        except (ValueError, AttributeError) as exc:
            self.finished.emit("", f"Unexpected answer: {exc}")
            return
        self.finished.emit(text, "")
