"""The User Guide's pages (docs/user-guide/*.md): titles, text and search. No Qt here."""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # also right when frozen
GUIDE_DIR = os.path.join(ROOT, "docs", "user-guide")


def pages() -> list[dict]:
    """[{"file": "01-getting-started.md", "title": "Getting started", "path": …}] in reading order."""
    out = []
    for path in sorted(glob.glob(os.path.join(GUIDE_DIR, "*.md"))):
        title = os.path.splitext(os.path.basename(path))[0].split("-", 1)[-1].replace("-", " ").capitalize()
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("# "):
                        title = line[2:].strip()
                        break
        except OSError:
            continue
        out.append({"file": os.path.basename(path), "title": title, "path": path})
    return out


def read(file: str) -> str:
    with open(os.path.join(GUIDE_DIR, os.path.basename(file)), encoding="utf-8") as fh:
        return fh.read()


def _plain(md: str) -> str:
    md = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", md)        # images → their caption
    md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)          # links → their text
    return re.sub(r"[*`#|>]", "", md)


def search(query: str, limit: int = 40) -> list[dict]:
    """Pages containing every word of the query. [{"file", "title", "snippet", "hits", "heading"}], best first."""
    words = [w.lower() for w in query.split() if w.strip()]
    if not words:
        return []
    results = []
    for page in pages():
        text = read(page["file"])
        plain = _plain(text)
        low = plain.lower()
        if not all(w in low for w in words):
            continue
        hits = sum(low.count(w) for w in words) + (5 if all(w in page["title"].lower() for w in words) else 0)
        i = low.find(words[0])
        start = max(0, i - 60)
        snippet = " ".join(plain[start:i + 120].split())
        heading = ""
        for line in text[: text.lower().find(words[0]) if words[0] in text.lower() else 0].splitlines():
            if line.startswith("## "):
                heading = line[3:].strip()
        results.append({"file": page["file"], "title": page["title"], "snippet": ("…" if start else "") + snippet + "…",
                        "hits": hits, "heading": heading})
    results.sort(key=lambda r: -r["hits"])
    return results[:limit]


def anchor_for(heading: str) -> str:
    """GitHub-style anchor for a heading ("Run configuration" → "run-configuration")."""
    return re.sub(r"[^a-z0-9 -]", "", heading.lower()).strip().replace(" ", "-")
