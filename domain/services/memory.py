from __future__ import annotations
import os, re, json
from typing import List, Optional
from datetime import datetime, timedelta

from domain.repositories import PgRepository
from domain.models import Memory, Message
from llm.adapters import get_text_adapter

DATE_PAT = re.compile(r"\b(\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?)\b")
TASK_PAT = re.compile(r"\b(нужно|надо|сделать|todo|task|дедлайн|deadline)\b", re.I)

async def _extract_with_llm(messages: List[Message]) -> List[Memory]:
    if not (os.getenv("USE_OPENAI","1") == "1" and os.getenv("OPENAI_API_KEY","")):
        return []
    sample = []
    for m in messages[:80]:
        t = m.combined_text()
        if not t: continue
        sample.append(f"- {t[:400]}")
    if not sample:
        return []
    adapter = get_text_adapter("openai")
    prompt = (
        "Извлеки факты/события/соглашения из диалога. Отвечай JSON Lines, по строке на факт:\n"
        '{"kind":"fact|event|task","content":"кратко","importance":1..5}\n\n'
        "ДИАЛОГ:\n" + "\n".join(sample)
    )
    txt = await adapter.generate([{"role":"user","content": prompt}],
                                 system="Ты извлекаешь факты из чата и отвечаешь строго JSON Lines.")
    out: List[Memory] = []
    for line in txt.splitlines():
        line = line.strip().strip("`")
        if not line: continue
        try:
            obj = json.loads(line)
            k = obj.get("kind","fact")
            c = obj.get("content","").strip()
            imp = int(obj.get("importance", 1))
            if c:
                out.append(Memory(id=None, chat_id=None, user_id=None, kind=k, content=c, importance=max(1,min(5,imp))))
        except Exception:
            continue
    return out

def _extract_heuristic(messages: List[Message]) -> List[Memory]:
    out: List[Memory] = []
    for m in messages:
        t = m.combined_text() or ""
        if not t: continue
        imp = 3 if DATE_PAT.search(t) or TASK_PAT.search(t) else 1
        if imp > 1:
            out.append(Memory(id=None, chat_id=None, user_id=m.sender_id, kind="task" if TASK_PAT.search(t) else "event",
                              content=t[:300], importance=imp))
    return out[:30]

async def harvest_memories(chat_id: int, *, window: int = 400) -> int:
    """
    Сканирует последние сообщения чата и записывает извлечённые Memory.
    """
    repo = PgRepository()
    msgs = await repo.fetch_recent_messages(chat_id, limit=window)
    llm = await _extract_with_llm(msgs)
    if not llm:
        llm = _extract_heuristic(msgs)
    n = 0
    for m in llm:
        m.chat_id = chat_id
        _ = await repo.add_memory(m)
        n += 1
    return n

async def recent_memories(chat_id: int, kind: Optional[str] = None, limit: int = 20) -> List[Memory]:
    from persistence.pg import db
    await db.ensure_pool()
    q = "SELECT id, chat_id, user_id, kind, content, importance, meta, created_at FROM memory WHERE chat_id=$1"
    args = [chat_id]
    if kind:
        q += " AND kind=$2 ORDER BY created_at DESC LIMIT $3"
        args += [kind, limit]
    else:
        q += " ORDER BY created_at DESC LIMIT $2"
        args += [limit]
    async with db._pool.acquire() as con:
        rows = await con.fetch(q, *args)
    out: List[Memory] = []
    for r in rows:
        out.append(Memory(id=r["id"], chat_id=r["chat_id"], user_id=r["user_id"], kind=r["kind"],
                          content=r["content"], importance=r["importance"], meta=r["meta"], created_at=r["created_at"]))
    return out
