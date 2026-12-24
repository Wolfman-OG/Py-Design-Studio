"""AI line completion: answers the editor's ghost-text requests with the chosen provider."""
import re

from PySide6.QtCore import QObject, Signal

from pycode.ai.providers import Completion, ProviderConfig

MAX_LINES = 8


def clean(text: str, prefix: str, suffix: str) -> str:
    """Make a model's answer safe to show as ghost text."""
    if not text:
        return ""
    text = text.replace("\r\n", "\n")
    fence = re.match(r"^\s*```[\w+-]*\n(.*?)(\n```\s*)?$", text, re.S)
    if fence:
        text = fence.group(1)
    text = text.replace("<CURSOR>", "")
    line_start = prefix.rsplit("\n", 1)[-1]
    # models sometimes repeat the current line from its start
    if line_start.strip() and text.startswith(line_start):
        text = text[len(line_start):]
    elif line_start.strip() and text.lstrip().startswith(line_start.strip()) and len(line_start.strip()) > 3:
        text = text.lstrip()[len(line_start.strip()):]
    # stop where the answer starts repeating the code after the cursor
    nxt = next((l.strip() for l in suffix.split("\n") if l.strip()), "")
    if nxt and len(nxt) > 3:
        lines = text.split("\n")
        for i, l in enumerate(lines[1:], 1):
            if l.strip() == nxt:
                text = "\n".join(lines[:i])
                break
    lines = text.split("\n")[:MAX_LINES]
    text = "\n".join(lines).rstrip()
    rest_of_line = suffix.split("\n", 1)[0]
    if rest_of_line.strip() and text.endswith(rest_of_line.strip()):      # e.g. model added the closing ")"
        text = text[: -len(rest_of_line.strip())]
    return text if text.strip() else ""


class AiCompleter(QObject):
    busy_changed = Signal(bool)
    error = Signal(str)

    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self.current = None
        self.current_id = 0
        self.no_fim: set[str] = set()       # Ollama models that don't support fill-in-the-middle
        self.last_error = ""
        engine = window.editor.engine
        if hasattr(engine, "ai_complete_request"):
            engine.ai_complete_request.connect(self.request)
            engine.ai_cancel_request.connect(self.cancel)
        window.settings.changed.connect(lambda key: key.startswith("ai.") and self.apply_settings())
        self.apply_settings()

    def apply_settings(self):
        st = self.w.settings
        self.w.editor.engine.set_ai_completion(bool(st.get("ai.line_completion")),
                                              int(st.get("ai.completion_delay_ms", 400) or 400))

    def cancel(self, req_id: int):
        if self.current and req_id == self.current_id:
            self.current.abort()

    def request(self, req_id: int, doc_id: str, prefix: str, suffix: str):
        engine = self.w.editor.engine
        if self.current:
            self.current.abort()
        cfg = ProviderConfig.for_purpose(self.w.settings, "completion")
        problem = cfg.problem()
        if problem:
            self._report(problem)
            engine.ai_reply(req_id, "")
            return
        doc = self.w.editor.docs.get(doc_id)
        language = doc.language if doc else "plaintext"
        path = doc.path if doc and doc.path else ""
        fim = cfg.model not in self.no_fim
        comp = Completion(cfg, prefix, suffix, language, path, fim, self)
        self.current, self.current_id = comp, req_id
        self.busy_changed.emit(True)

        def done(text, err):
            if self.current is comp:
                self.current = None
                self.busy_changed.emit(False)
            if err == "cancelled":
                engine.ai_reply(req_id, "")
                return
            if err and fim and cfg.kind == "ollama" and ("insert" in err.lower() or "suffix" in err.lower()):
                self.no_fim.add(cfg.model)                   # model can't fill in the middle: retry as chat
                self.request(req_id, doc_id, prefix, suffix)
                return
            if err:
                self._report(err)
                engine.ai_reply(req_id, "")
                return
            self.last_error = ""
            engine.ai_reply(req_id, clean(text, prefix, suffix))
        comp.finished.connect(done)

    def _report(self, message: str):
        if message != self.last_error:
            self.last_error = message
            self.error.emit(message)
