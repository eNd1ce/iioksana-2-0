from __future__ import annotations
import os
from datetime import datetime, timedelta
from typing import Optional, List

from persistence.pg import db
from domain.repositories import PgRepository
from domain.models import Summary, Message
from llm.adapters import get_text_adapter

async def _fetch_messages_range(chat_id: int, start: datetime, end: datetime, limit: int = 2000) -> List[Message]:
    await db.ensure_pool()
    q = """
    SELECT chat_id, msg_id, date, sender_id, reply_to, text, ocr_text, stt_text, caption,
           media_type, media_path, meta, created_at
      FROM message
     WHERE chat_id=$1 AND date BETWEEN $2 AND $3
     ORDER BY date ASC
     LIMIT $4
    """
    out: List[Message] = []
    async with db._pool.acquire() as con:
        rows = await con.fetch(q, chat_id, start, end, limit)
    from domain.models import MessageKey, Message as M
    for r in rows:
        key = MessageKey(chat_id=r["chat_id"], msg_id=r["msg_id"], msg_date=r["date"])
        out.append(M(
            key=key, sender_id=r["sender_id"], reply_to=r["reply_to"],
            text=r["text"], ocr_text=r["ocr_text"], stt_text=r["stt_text"], caption=r["caption"],
            media_type=r["media_type"], media_path=r["media_path"], meta=r["meta"], created_at=r["created_at"]
        ))
    return out

def _join_texts(msgs: List[Message], budget: int = 6000) -> str:
    parts: List[str] = []
    used = 0
    for m in msgs:
        t = m.combined_text()
        if not t: continue
        t = t.replace("\n", " ")
        if used + len(t) + 3 > budget:
            parts.append(t[: max(0, budget - used)])
            break
        parts.append(t)
        used += len(t) + 3
    return " \n".join(parts)

async def summarize_period(chat_id: int, period_start: datetime, period_end: datetime) -> Optional[int]:
    msgs = await _fetch_messages_range(chat_id, period_start, period_end)
    if not msgs:
        return None
    corpus = _join_texts(msgs)
    if os.getenv("USE_OPENAI","1") == "1" and os.getenv("OPENAI_API_KEY",""):
        try:
            prompt = (
                "Суммируй переписку: выдели ключевые решения, вопросы и следующий шаг.\n"
                "Ответ краткий маркированными пунктами. Если важных фактов нет — так и скажи."
            )
            adapter = get_text_adapter("openai")
            text = await adapter.generate(
                [{"role":"user","content": corpus[:12000]}],
                system=prompt, temperature=0.2, max_tokens=600
            )
        except Exception as e:
            text = corpus[:1200]
    else:
        text = corpus[:1200]
    repo = PgRepository()
    sid = await repo.add_summary(Summary(
        id=None, chat_id=chat_id, period_start=period_start, period_end=period_end, text=text, meta={}
    ))
    return sid

async def summarize_daily(chat_id: int, days_back: int = 1) -> Optional[int]:
    end = datetime.utcnow().replace(microsecond=0)
    start = end - timedelta(days=days_back)
    return await summarize_period(chat_id, start, end)
