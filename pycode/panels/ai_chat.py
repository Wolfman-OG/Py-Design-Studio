"""AI CHAT sidebar (Ctrl+Alt+I): ask about your code with the current file and selection as context.
With "Py Design Studio tools" on, the AI can read files, make changes, build and run, using the same tools,
approval prompts and AI ACTIVITY log as the MCP server (Phase 9)."""
import hashlib
import os
import re
import sys

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QTextBrowser,
                               QToolButton, QVBoxLayout, QWidget)

from pycode.ai.providers import KINDS, ChatStream, ProviderConfig

MAX_ROUNDS = 25
MAX_FILE_CHARS = 60_000
STARTERS = ["Explain the current file", "Find bugs in the current file", "Add comments to the selected code",
            "Write tests for the current file", "Build and run the project, then fix any errors"]


class _Input(QPlainTextEdit):
    send = Signal()

    def keyPressEvent(self, e: QKeyEvent):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
            self.send.emit()
            return
        super().keyPressEvent(e)


class AiChatPanel(QWidget):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.w = window
        self.history: list[dict] = []          # neutral provider format
        self.items: list[dict] = []            # what's shown
        self.code_blocks: list[str] = []
        self.stream: ChatStream | None = None
        self.running = False
        self.stopped = False
        self.rounds = 0
        self.last_file_hash = ""

        title = QLabel("AI CHAT")
        title.setObjectName("SidebarTitle")
        self.model_btn = QToolButton()
        self.model_btn.setToolTip("Choose the AI provider and model")
        self.model_btn.clicked.connect(lambda: window.open_preferences("AI Models"))
        new = QToolButton(text="New Chat")
        new.clicked.connect(self.new_chat)
        top = QHBoxLayout()
        top.addWidget(title)
        top.addStretch()
        top.addWidget(self.model_btn)
        top.addWidget(new)
        from pycode.help.viewer import help_button
        top.addWidget(help_button(self, "10-ai-chat-and-completion.md", anchor="ai-chat"))

        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.anchorClicked.connect(self._link)
        self.ctx_file = QCheckBox("Current file")
        self.ctx_file.setChecked(True)
        self.ctx_file.setToolTip("Send the open file (and selected lines) with your message")
        self.ctx_tools = QCheckBox("Py Design Studio tools")
        self.ctx_tools.setChecked(bool(window.settings.get("ai.chat_tools", True)))
        self.ctx_tools.setToolTip("Let the AI read files, make changes, build and run (changes ask you first)")
        self.ctx_tools.toggled.connect(lambda v: window.settings.set("ai.chat_tools", v))
        ctx = QHBoxLayout()
        ctx.addWidget(self.ctx_file)
        ctx.addWidget(self.ctx_tools)
        ctx.addStretch()
        self.input = _Input()
        self.input.setPlaceholderText("Ask about your code… (Enter to send, Shift+Enter for a new line)")
        self.input.setMaximumHeight(90)
        self.input.send.connect(self.send_clicked)
        self.send_btn = QPushButton("Send")
        self.send_btn.clicked.connect(self.send_clicked)
        row = QHBoxLayout()
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn, 0, Qt.AlignBottom)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 4)
        layout.addLayout(top)
        layout.addWidget(self.view, 1)
        layout.addLayout(ctx)
        layout.addLayout(row)

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.timeout.connect(self.render)
        window.settings.changed.connect(lambda k: k.startswith("ai.") and self.update_model_label())
        self.update_model_label()
        self.render()

    # ---- display ---------------------------------------------------------------------------
    def update_model_label(self):
        cfg = ProviderConfig.for_purpose(self.w.settings, "chat")
        self.model_btn.setText(f"{KINDS[cfg.kind].split(' ')[0]} · {cfg.model or 'choose a model'}")

    def _assistant_md(self, text: str) -> str:
        """Add Insert/Copy links after each complete code block."""
        out, pos = [], 0
        for m in re.finditer(r"```[^\n]*\n(.*?)```", text, re.S):
            self.code_blocks.append(m.group(1).rstrip("\n"))
            n = len(self.code_blocks) - 1
            out.append(text[pos:m.end()])
            out.append(f"\n\n[⤵ Insert at cursor](pycode:insert/{n}) · [⧉ Copy](pycode:copy/{n})\n")
            pos = m.end()
        out.append(text[pos:])
        return "".join(out)

    def render(self):
        self.code_blocks = []
        parts = []
        if not self.items:
            cfg = ProviderConfig.for_purpose(self.w.settings, "chat")
            parts.append("### Ask Py Design Studio's AI\n\nIt sees the current file (and selected lines) when "
                         "**Current file** is ticked. With **Py Design Studio tools** it can open files, make changes, build "
                         "and run. You approve each change.\n\nTry:\n")
            parts += [f"- [{s}](pycode:ask/{i})" for i, s in enumerate(STARTERS)]
            problem = cfg.problem()
            if problem:
                parts.append(f"\n\n**⚠ {problem}** [Open AI settings](pycode:settings)")
        for it in self.items:
            kind = it["type"]
            if kind == "user":
                if parts and self.items[0] is not it:
                    parts.append("---")
                quoted = "\n".join("> " + (line or " ") for line in it["text"].splitlines())
                parts.append(f"**You**{' · ' + it['ctx'] if it.get('ctx') else ''}\n\n{quoted}")
            elif kind == "assistant":
                body = self._assistant_md(it["text"]) if it["text"] else ("…" if it.get("live") else "")
                if body:
                    parts.append(f"**{it['who']}**\n\n{body}")
            elif kind == "tool":
                icon = {"running": "⏳", "ok": "✔", "error": "✖", "denied": "🚫"}.get(it["status"], "•")
                summary = f" `{it['summary']}`" if it.get("summary") else ""
                parts.append(f"{icon} **{it['name']}**{summary}" + (f" — {it['note']}" if it.get("note") else ""))
            elif kind == "error":
                parts.append(f"**⚠ {it['text']}**")
            elif kind == "note":
                parts.append(f"*{it['text']}*")
        bar = self.view.verticalScrollBar()
        at_bottom = bar.value() >= bar.maximum() - 30
        self.view.setMarkdown("\n\n".join(parts))
        if at_bottom or self.running:
            bar.setValue(bar.maximum())

    def schedule_render(self):
        if not self._render_timer.isActive():
            self._render_timer.start(80)

    def _link(self, url: QUrl):
        text = url.toString()
        if text.startswith("pycode:insert/") or text.startswith("pycode:copy/"):
            n = int(text.rsplit("/", 1)[1])
            if n < len(self.code_blocks):
                if "insert" in text:
                    self.w.editor.engine.insert_text(self.code_blocks[n])
                    self.w.statusBar().showMessage("Inserted the code at the cursor.", 3000)
                else:
                    QGuiApplication.clipboard().setText(self.code_blocks[n])
                    self.w.statusBar().showMessage("Copied.", 2000)
        elif text.startswith("pycode:ask/"):
            self.ask(STARTERS[int(text.rsplit("/", 1)[1])])
        elif text == "pycode:settings":
            self.w.open_preferences("AI Models")

    # ---- conversation ---------------------------------------------------------------------------
    def new_chat(self):
        self.stop()
        self.history.clear()
        self.items.clear()
        self.last_file_hash = ""
        self.render()

    def ask(self, text: str):
        """Fill in and send a question (used by the AI menu and the starter links)."""
        self.w.show_sidebar(4)
        if self.running:
            self.input.setPlainText(text)
            return
        self.input.setPlainText(text)
        self.send_clicked()

    def send_clicked(self):
        if self.running:
            self.stop()
            return
        text = self.input.toPlainText().strip()
        if not text:
            return
        cfg = ProviderConfig.for_purpose(self.w.settings, "chat")
        problem = cfg.problem()
        if problem:
            self.items.append({"type": "error", "text": problem})
            self.render()
            return
        self.input.clear()
        if self.ctx_file.isChecked():
            self._with_context(text, cfg)
        else:
            self._start(text, text, "", cfg)

    def _with_context(self, text: str, cfg):
        doc = self.w.editor.current_doc()
        if not doc:
            self._start(text, text, "", cfg)
            return
        engine = self.w.editor.engine

        def got_selection(sel):
            def got_text(content):
                content = content or ""
                rel = self._rel(doc.path) if doc.path else doc.title
                parts, shown = [text], [rel]
                digest = hashlib.sha1(content.encode("utf-8", "replace")).hexdigest()
                line = (sel or {}).get("line", 1)
                if digest != self.last_file_hash:
                    body = content if len(content) <= MAX_FILE_CHARS else \
                        content[:MAX_FILE_CHARS] + "\n… (file cut here)"
                    parts.append(f"<current_file path=\"{rel}\" language=\"{doc.language}\" cursor_line=\"{line}\">\n"
                                 f"{body}\n</current_file>")
                    self.last_file_hash = digest
                else:
                    parts.append(f"(The current file {rel} is unchanged since I last sent it; cursor at line {line}.)")
                if sel and sel.get("text", "").strip():
                    parts.append(f"<selection lines=\"{sel['startLine']}-{sel['endLine']}\">\n{sel['text']}\n</selection>")
                    shown.append(f"lines {sel['startLine']}-{sel['endLine']}")
                self._start(text, "\n\n".join(parts), ", ".join(shown), cfg)
            engine.get_value(doc.id, got_text)
        engine.get_selection(got_selection)

    def _rel(self, path: str) -> str:
        if self.w.folder and path.startswith(self.w.folder + os.sep):
            return os.path.relpath(path, self.w.folder)
        return path

    def _system(self, tools: bool) -> str:
        osname = {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Linux")
        lines = [f"You are the AI assistant inside Py Design Studio, a desktop IDE, running on {osname}.",
                 f"The open project folder is {self.w.folder}." if self.w.folder else "No project folder is open.",
                 "Answer concisely. Use Markdown, and put code in fenced blocks labelled with the language."]
        if tools:
            lines.append("You can use Py Design Studio's tools: read and search files, edit files (prefer edit_file with exact "
                         "text), build, run, debug, Git and more. Paths are relative to the project folder. Check your "
                         "changes by building or running when it makes sense. Changes and runs may need the user's "
                         "approval; if one is denied, don't retry it — ask the user instead.")
        else:
            lines.append("You can't change files yourself; show the code and the user will insert it.")
        return "\n".join(lines)

    def _start(self, shown: str, content: str, ctx: str, cfg):
        self.items.append({"type": "user", "text": shown, "ctx": ctx})
        self.history.append({"role": "user", "content": content})
        self.running, self.stopped, self.rounds = True, False, 0
        self.send_btn.setText("Stop")
        self._turn(cfg)

    def _turn(self, cfg):
        tools = self.w.mcp.tools.definitions() if self.ctx_tools.isChecked() else []
        who = f"{KINDS[cfg.kind].split(' ')[0]} ({cfg.model})"
        item = {"type": "assistant", "who": who, "text": "", "live": True}
        self.items.append(item)
        self.render()
        stream = ChatStream(cfg, self._system(bool(tools)), self.history, tools, parent=self)
        self.stream = stream

        def delta(text):
            item["text"] += text
            self.schedule_render()

        def finished(msg):
            item["live"] = False
            self.stream = None
            stream.deleteLater()
            self.history.append({"role": "assistant", "content": msg.get("content", ""),
                                 "tool_calls": msg.get("tool_calls", [])})
            if msg.get("stopped") or self.stopped:
                self._done("Stopped.")
            elif msg.get("tool_calls"):
                self._run_tools(list(msg["tool_calls"]), cfg)
            else:
                self._done()

        def failed(error):
            item["live"] = False
            self.stream = None
            if not item["text"]:
                self.items.remove(item)
            if self.history and self.history[-1]["role"] == "user" and self.rounds == 0:
                self.history.pop()               # let the user simply try again
            self.items.append({"type": "error", "text": error})
            self._done()
        stream.delta.connect(delta)
        stream.finished.connect(finished)
        stream.failed.connect(failed)

    def _run_tools(self, calls: list[dict], cfg):
        if self.stopped:
            for c in calls:
                self.history.append({"role": "tool", "id": c["id"], "name": c["name"],
                                     "content": "Stopped by the user.", "is_error": True})
            self._done("Stopped.")
            return
        if not calls:
            self.rounds += 1
            if self.rounds >= MAX_ROUNDS:
                self._done(f"Stopped after {MAX_ROUNDS} tool rounds. Send a message to continue.")
                return
            self._turn(cfg)
            return
        call = calls.pop(0)
        item = {"type": "tool", "name": call["name"], "summary": self.w.mcp.tools.summarize(call["name"],
                                                                                         call.get("args") or {}),
                "status": "running"}
        self.items.append(item)
        self.render()

        def finish(text, is_error):
            denied = is_error and ("denied" in text or "read-only" in text)
            item["status"] = "denied" if denied else ("error" if is_error else "ok")
            if is_error:
                item["note"] = text.splitlines()[0][:140] if text else ""
            self.history.append({"role": "tool", "id": call["id"], "name": call["name"], "content": text,
                                 "is_error": bool(is_error)})
            self.render()
            QTimer.singleShot(0, lambda: self._run_tools(calls, cfg))
        self.w.mcp.invoke("AI Chat", call["name"], call.get("args") or {}, finish)

    def _done(self, note: str = ""):
        self.running = False
        self.send_btn.setText("Send")
        if note:
            self.items.append({"type": "note", "text": note})
        self.render()

    def stop(self):
        if not self.running:
            return
        self.stopped = True
        if self.stream:
            self.stream.abort()
