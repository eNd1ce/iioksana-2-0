from __future__ import annotations
import os, re, html
from typing import Optional

_WS = re.compile(r"[ \t]+")
_LINES = re.compile(r"\n{3,}")
_MULTI_PUNCT = re.compile(r"([!?\.]){3,}")
_TRAIL = re.compile(r"[ \t]+(\n|$)")
_CODEBLOCK = re.compile(r"```[^\n]*\n.*?\n```", re.S)
_URL = re.compile(r"(?i)\b((?:https?://|www\.)[^\s<>)]+)")

def _ensure_period(s: str) -> str:
    if not s: return s
    if s[-1] in ".!?…»”\"'`": return s
    if s.rstrip().endswith(("\n","-","•",":")): return s
    return s + "."

def _maybe_trim(s: str, limit: int) -> str:
    if limit <= 0 or len(s) <= limit: return s
    return s[:max(0, limit-1)].rstrip() + "…"

def _linkify(s: str) -> str:
    def repl(m):
        u = m.group(1)
        if u.startswith("www."): u = "http://" + u
        return u
    return _URL.sub(repl, s)

def _bullets(s: str) -> str:
    # превращаем длинные предложения в маркеры (если просит режим)
    items = [p.strip() for p in re.split(r"[;\n]+", s) if p.strip()]
    if len(items) >= 3 and all(len(x) < 180 for x in items[:6]):
        return "\n".join("- " + x for x in items[:8])
    return s

def normalize_text(text: str, *, ensure_period: bool = True) -> str:
    if not text: return ""

    # не трогаем код-блоки
    blocks = []
    def _keep(m):
        blocks.append(m.group(0))
        return f"[[[CODEBLOCK:{len(blocks)-1}]]]"

    t = _CODEBLOCK.sub(_keep, text)

    t = html.unescape(t)
    t = _WS.sub(" ", t)
    t = _LINES.sub("\n\n", t)
    t = _MULTI_PUNCT.sub(lambda m: m.group(1)*2, t)
    t = _TRAIL.sub(r"\1", t)
    t = t.strip()

    if os.getenv("POSTPROCESS_LINKIFY","1") == "1":
        t = _linkify(t)

    mode = os.getenv("POSTPROCESS_MODE","chat")  # chat|summary|qa
    if mode in ("summary","qa"):
        t = _bullets(t)

    if ensure_period:
        t = _ensure_period(t)

    # вернуть код-блоки
    def _restore(m):
        idx = int(m.group(1)); return blocks[idx]
    t = re.sub(r"\[\[\[CODEBLOCK:(\d+)]]]", _restore, t)

    limit = int(os.getenv("POSTPROCESS_MAX_CHARS", "0") or "0")
    t = _maybe_trim(t, limit)

    return t
