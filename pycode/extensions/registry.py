"""Loads the extension list (index.json).

Order: online registry → last downloaded copy (cache) → copy bundled with Py Design Studio.
The local copy loads instantly at start-up; the online refresh happens in the background.
"""
import json
import os
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from pycode.extensions.manifest import validate

BUNDLED = Path(__file__).resolve().parent / "builtin_index.json"


class Registry(QObject):
    loaded = Signal(str)        # "online" | "cached" | "built-in"
    failed = Signal(str)        # error message from an online refresh

    def __init__(self, settings, cache_path: str, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.cache_path = cache_path
        self.source = ""
        self.name = ""
        self.updated = ""
        self.quick_picks: dict[str, list[str]] = {}
        self._by_id: dict[str, dict] = {}
        self._net = QNetworkAccessManager(self)
        self._reply = None
        self._load_local()

    # ---- loading --------------------------------------------------------
    def _apply(self, data: dict, source: str) -> bool:
        if not isinstance(data, dict) or not isinstance(data.get("extensions"), list):
            return False
        by_id = {}
        for m in data["extensions"]:
            if not validate(m):
                by_id[m["id"]] = m
        if not by_id:
            return False
        self._by_id = by_id
        self.quick_picks = {k: [i for i in v if i in by_id] for k, v in (data.get("quick_picks") or {}).items()}
        self.name = data.get("name", "")
        self.updated = data.get("updated", "")
        self.source = source
        return True

    def _load_local(self):
        for path, source in ((self.cache_path, "cached"), (str(BUNDLED), "built-in")):
            try:
                with open(path, encoding="utf-8") as fh:
                    if self._apply(json.load(fh), source):
                        self.loaded.emit(source)
                        return
            except (OSError, ValueError):
                continue

    def refresh(self):
        """Download the latest index.json from the registry URL."""
        url = self.settings.get("extensions.registry_url")
        if not url or (self._reply and self._reply.isRunning()):
            return
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(15000)
        request.setAttribute(QNetworkRequest.CacheLoadControlAttribute, QNetworkRequest.AlwaysNetwork)
        self._reply = self._net.get(request)
        self._reply.finished.connect(self._on_reply)

    def _on_reply(self):
        reply, self._reply = self._reply, None
        reply.deleteLater()
        if reply.error() != QNetworkReply.NoError:
            status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
            msg = "index.json not found in the registry yet (HTTP 404)" if status == 404 else reply.errorString()
            self.failed.emit(msg)
            return
        raw = bytes(reply.readAll())
        try:
            data = json.loads(raw.decode("utf-8"))
        except ValueError:
            self.failed.emit("the registry's index.json is not valid JSON")
            return
        if not self._apply(data, "online"):
            self.failed.emit("the registry's index.json has no valid extensions")
            return
        self._merge_bundled()
        try:
            os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
            with open(self.cache_path, "wb") as fh:
                fh.write(raw)
        except OSError:
            pass
        self.loaded.emit("online")

    def _merge_bundled(self):
        """Keep extensions that ship with this Py Design Studio version but aren't online yet
        (or are newer here), so uploading the registry late never hides anything."""
        from pycode.extensions.manifest import is_newer
        try:
            with open(BUNDLED, encoding="utf-8") as fh:
                bundled = json.load(fh)
        except (OSError, ValueError):
            return
        for m in bundled.get("extensions", []):
            if validate(m):
                continue
            online = self._by_id.get(m["id"])
            if online is None or is_newer(m["version"], online["version"]):
                self._by_id[m["id"]] = m
        for pick, ids in (bundled.get("quick_picks") or {}).items():
            merged = self.quick_picks.setdefault(pick, [])
            merged.extend(i for i in ids if i in self._by_id and i not in merged)

    # ---- queries --------------------------------------------------------
    def get(self, ext_id: str) -> dict | None:
        return self._by_id.get(ext_id)

    def all(self) -> list[dict]:
        return list(self._by_id.values())

    def ids(self) -> set[str]:
        return set(self._by_id)
