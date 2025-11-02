from __future__ import annotations
import os, sqlite3, json, hashlib, threading
from typing import Optional, List

_PATH = os.getenv("EMBED_CACHE_PATH", "/mnt/d/iioksana/.cache/embeddings/cache.sqlite")
_EN = threading.Lock()

def _ensure_db():
    os.makedirs(os.path.dirname(_PATH), exist_ok=True)
    with sqlite3.connect(_PATH) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS emb_cache(
            key   TEXT PRIMARY KEY,
            model TEXT NOT NULL,
            kind  TEXT NOT NULL,   -- query|passage
            dim   INTEGER NOT NULL,
            vec   BLOB NOT NULL
        )""")
        con.execute("CREATE INDEX IF NOT EXISTS idx_model_kind ON emb_cache(model, kind)")

def _h(model: str, kind: str, text: str) -> str:
    return hashlib.sha256((model + "|" + kind + "|" + text).encode("utf-8")).hexdigest()

def get(model: str, kind: str, text: str) -> Optional[List[float]]:
    if os.getenv("EMBED_CACHE","1") != "1": return None
    _ensure_db()
    key = _h(model, kind, text)
    with _EN, sqlite3.connect(_PATH) as con:
        cur = con.execute("SELECT vec FROM emb_cache WHERE key=?", (key,))
        row = cur.fetchone()
        if not row: return None
        return json.loads(row[0])

def put(model: str, kind: str, text: str, vec: List[float]):
    if os.getenv("EMBED_CACHE","1") != "1": return
    _ensure_db()
    key = _h(model, kind, text)
    payload = json.dumps([float(x) for x in vec], ensure_ascii=False)
    with _EN, sqlite3.connect(_PATH) as con:
        con.execute("INSERT OR REPLACE INTO emb_cache(key, model, kind, dim, vec) VALUES(?,?,?,?,?)",
                    (key, model, kind, len(vec), payload))
