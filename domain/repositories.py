from __future__ import annotations

import os
from typing import Optional, List, Dict, Any, Iterable, Tuple
from datetime import datetime

from persistence.pg import db
from domain.models import (
    AppUser, Chat, MessageKey, Message, Attachment, Persona, Memory, Job, Summary,
    EmbeddingDoc, SearchHit, make_snippet, make_message_id,
)

# --- Qdrant: опционально ---------------------------------------------------

_QDRANT_ENABLED = os.getenv("USE_QDRANT", "0") == "1"
_QDRANT_URL     = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
_QDRANT_API_KEY = os.getenv("QDRANT_API_KEY", "")
_QDRANT_COLL    = os.getenv("QDRANT_COLLECTION", "iioksana_msg_emb")
_QDRANT_DIM     = int(os.getenv("QDRANT_DIM", "1024"))     # под твой эмбеддер
_QDRANT_DIST    = os.getenv("QDRANT_DISTANCE", "Cosine")   # Cosine | Dot | Euclid

try:
    if _QDRANT_ENABLED:
        from qdrant_client import QdrantClient
        from qdrant_client.http import models as qmodels
    else:
        QdrantClient = None  # type: ignore
        qmodels = None       # type: ignore
except Exception:
    QdrantClient = None  # type: ignore
    qmodels = None       # type: ignore
    _QDRANT_ENABLED = False


# === Postgres Repository (async) ===========================================

class PgRepository:
    """
    Лёгкий слой над asyncpg-пулом из persistence.pg.db
    Работает с уже созданной схемой (см. data/schema.sql).
    """

    # ---- users / chats ----

    async def upsert_user(self, u: AppUser) -> None:
        await db.upsert_user(
            user_id=u.user_id,
            is_bot=u.is_bot,
            username=u.username,
            first_name=u.first_name,
            last_name=u.last_name,
            lang_code=u.lang_code,
        )

    async def upsert_chat(self, c: Chat) -> None:
        await db.upsert_chat(chat_id=c.chat_id, kind=c.kind, title=c.title)

    async def get_persona(self, chat_id: int) -> Optional[Persona]:
        await db.ensure_pool()
        q = "SELECT chat_id, tone, style, updated_at FROM persona WHERE chat_id=$1"
        async with db._pool.acquire() as con:
            row = await con.fetchrow(q, chat_id)
        if not row:
            return None
        return Persona(chat_id=row["chat_id"], tone=row["tone"], style=row["style"], updated_at=row["updated_at"])

    async def upsert_persona(self, p: Persona) -> None:
        await db.upsert_persona(chat_id=p.chat_id, tone=p.tone, style=p.style)

    # ---- messages ----

    async def save_message_skeleton(
        self, key: MessageKey,
        sender_id: Optional[int],
        text: Optional[str],
        caption: Optional[str],
        media_type: Optional[str],
    ) -> None:
        await db.save_incoming_message(
            chat_id=key.chat_id, msg_id=key.msg_id, sender_id=sender_id,
            text=text, caption=caption, media_type=media_type
        )

    async def update_message_media(self, key: MessageKey, media_type: str, media_path: str) -> None:
        await db.update_message_media(chat_id=key.chat_id, msg_id=key.msg_id, media_type=media_type, media_path=media_path)

    async def update_message_text(
        self, key: MessageKey,
        *, text: Optional[str] = None, ocr_text: Optional[str] = None,
        stt_text: Optional[str] = None, caption: Optional[str] = None
    ) -> None:
        await db.update_message_text(
            chat_id=key.chat_id, msg_id=key.msg_id,
            text=text, ocr_text=ocr_text, stt_text=stt_text, caption=caption
        )

    async def fetch_recent_messages(self, chat_id: int, limit: int = 200) -> List[Message]:
        await db.ensure_pool()
        q = """
        SELECT chat_id, msg_id, date, sender_id, reply_to, text, ocr_text, stt_text, caption,
               media_type, media_path, meta, created_at
          FROM message
         WHERE chat_id=$1
         ORDER BY date DESC
         LIMIT $2
        """
        async with db._pool.acquire() as con:
            rows = await con.fetch(q, chat_id, limit)
        out: List[Message] = []
        for r in rows:
            key = MessageKey(chat_id=r["chat_id"], msg_id=r["msg_id"], msg_date=r["date"])
            out.append(Message(
                key=key, sender_id=r["sender_id"], reply_to=r["reply_to"],
                text=r["text"], ocr_text=r["ocr_text"], stt_text=r["stt_text"], caption=r["caption"],
                media_type=r["media_type"], media_path=r["media_path"], meta=r["meta"], created_at=r["created_at"]
            ))
        return out

    # ---- attachments ----

    async def insert_attachment(self, a: Attachment) -> int:
        await db.ensure_pool()
        q = """
        INSERT INTO attachment (chat_id, msg_id, msg_date, file_path, file_sha256, mime_type, size_bytes)
        VALUES ($1,$2,$3,$4,$5,$6,$7)
        RETURNING id
        """
        async with db._pool.acquire() as con:
            rid = await con.fetchval(q, a.key.chat_id, a.key.msg_id, a.key.msg_date,
                                     a.file_path, a.file_sha256, a.mime_type, a.size_bytes)
        return int(rid)

    # ---- memory / summary ----

    async def add_memory(self, m: Memory) -> int:
        await db.ensure_pool()
        q = """
        INSERT INTO memory (chat_id, user_id, kind, content, importance, meta)
        VALUES ($1,$2,$3,$4,$5,$6)
        RETURNING id
        """
        async with db._pool.acquire() as con:
            rid = await con.fetchval(q, m.chat_id, m.user_id, m.kind, m.content, m.importance, m.meta)
        return int(rid)

    async def add_summary(self, s: Summary) -> int:
        await db.ensure_pool()
        q = """
        INSERT INTO summary (chat_id, period_start, period_end, text, meta)
        VALUES ($1,$2,$3,$4,$5)
        RETURNING id
        """
        async with db._pool.acquire() as con:
            rid = await con.fetchval(q, s.chat_id, s.period_start, s.period_end, s.text, s.meta)
        return int(rid)

    # ---- jobs ----

    async def add_job(self, j: Job) -> int:
        await db.ensure_pool()
        q = """
        INSERT INTO job (rq_job_id, kind, status, payload)
        VALUES ($1,$2,$3,$4)
        RETURNING id
        """
        async with db._pool.acquire() as con:
            rid = await con.fetchval(q, j.rq_job_id, j.kind, j.status, j.payload)
        return int(rid)

    async def update_job_status(self, job_id: int, status: str, finished: bool = False) -> None:
        await db.ensure_pool()
        if finished:
            q = "UPDATE job SET status=$2, finished_at=NOW() WHERE id=$1"
            args = (job_id, status)
        else:
            q = "UPDATE job SET status=$2 WHERE id=$1"
            args = (job_id, status)
        async with db._pool.acquire() as con:
            await con.execute(q, *args)

    # ---- поиск (PG trigram) ----

    async def search_text_trgm(self, chat_id: int, query: str, limit: int = 20) -> List[SearchHit]:
        """
        Поиск по text/ocr/stt/caption с GIN pg_trgm.
        """
        await db.ensure_pool()
        q = """
        SELECT chat_id, msg_id, date,
               COALESCE(text,'')   AS t,
               COALESCE(stt_text,'') AS s,
               COALESCE(ocr_text,'') AS o,
               COALESCE(caption,'')  AS c,
               GREATEST(
                  similarity(COALESCE(text,''), $2),
                  similarity(COALESCE(stt_text,''), $2),
                  similarity(COALESCE(ocr_text,''), $2),
                  similarity(COALESCE(caption,''), $2)
               ) AS score
          FROM message
         WHERE chat_id=$1
           AND (
                text ILIKE '%'||$2||'%' OR
                stt_text ILIKE '%'||$2||'%' OR
                ocr_text ILIKE '%'||$2||'%' OR
                caption  ILIKE '%'||$2||'%'
           )
         ORDER BY score DESC, date DESC
         LIMIT $3
        """
        async with db._pool.acquire() as con:
            rows = await con.fetch(q, chat_id, query, limit)
        hits: List[SearchHit] = []
        for r in rows:
            key = MessageKey(chat_id=r["chat_id"], msg_id=r["msg_id"], msg_date=r["date"])
            snippet = make_snippet(" ".join([r["t"], r["s"], r["o"], r["c"]]).strip(), query)
            hits.append(SearchHit(key=key, score=float(r["score"]), snippet=snippet, source="trgm"))
        return hits


# === Qdrant Repository (optional) ==========================================

class QdrantRepository:
    """
    Обёртка над Qdrant. Если USE_QDRANT=0 или клиент недоступен — методы выбросят RuntimeError.
    """
    def __init__(self):
        if not _QDRANT_ENABLED or QdrantClient is None or qmodels is None:
            raise RuntimeError("Qdrant is disabled or qdrant-client is not installed")
        self.client = QdrantClient(
            url=_QDRANT_URL,
            api_key=_QDRANT_API_KEY or None,
            prefer_grpc=False,
            timeout=30,
        )
        self._ensure_collection()

    def _ensure_collection(self):
        from qdrant_client.http.exceptions import UnexpectedResponse
        try:
            self.client.get_collection(_QDRANT_COLL)
        except Exception:
            # создаём
            self.client.recreate_collection(
                collection_name=_QDRANT_COLL,
                vectors_config=qmodels.VectorParams(
                    size=_QDRANT_DIM,
                    distance=getattr(qmodels.Distance, _QDRANT_DIST),
                ),
                optimizers_config=qmodels.OptimizersConfigDiff(indexing_threshold=20000),
            )

    # -- upsert/search --

    def upsert(self, docs: List[EmbeddingDoc]) -> int:
        from qdrant_client.http import models as q
        points = []
        for d in docs:
            points.append(q.PointStruct(id=d.id, vector=d.vector, payload=d.payload))
        r = self.client.upsert(collection_name=_QDRANT_COLL, wait=True, points=points)
        return r.upserted or 0

    def search(
        self,
        vector: List[float],
        top_k: int = 20,
        chat_id: Optional[int] = None,
        score_threshold: Optional[float] = None
    ) -> List[SearchHit]:
        from qdrant_client.http import models as q
        flt = None
        if chat_id is not None:
            flt = q.Filter(must=[q.FieldCondition(key="chat_id", match=q.MatchValue(value=chat_id))])
        res = self.client.search(
            collection_name=_QDRANT_COLL,
            query_vector=vector,
            query_filter=flt,
            limit=top_k,
            score_threshold=score_threshold,
        )
        hits: List[SearchHit] = []
        for p in res:
            pl = p.payload or {}
            dt = pl.get("msg_date")
            if isinstance(dt, str):
                try:
                    msg_date = datetime.fromisoformat(dt)
                except Exception:
                    msg_date = datetime.utcfromtimestamp(pl.get("msg_ts", 0))
            else:
                msg_date = datetime.utcfromtimestamp(pl.get("msg_ts", 0))
            key = MessageKey(chat_id=int(pl["chat_id"]), msg_id=int(pl["msg_id"]), msg_date=msg_date)
            snippet = pl.get("text") or ""
            hits.append(SearchHit(key=key, score=float(p.score or 0.0), snippet=snippet, source="qdrant"))
        return hits


# === Гибридный поиск (вектор + триграммы) ==================================

class RetrievalRepository:
    """
    Гибридный поиск.
    - Если включён Qdrant и есть эмбеддер → делаем векторный search и объединяем с trgm из PG.
    - Если Qdrant выключен → только trgm.
    """
    def __init__(self):
        self.pg = PgRepository()
        self.qdrant: Optional[QdrantRepository] = None
        if _QDRANT_ENABLED and QdrantClient is not None:
            try:
                self.qdrant = QdrantRepository()
            except Exception:
                self.qdrant = None

    async def search(
        self,
        chat_id: int,
        query_text: str,
        *,
        embedder: Optional[callable] = None,
        top_k: int = 20
    ) -> List[SearchHit]:
        results: List[SearchHit] = []

        # 1) PG trigram
        trgm_hits = await self.pg.search_text_trgm(chat_id, query_text, limit=top_k)
        results.extend(trgm_hits)

        # 2) Qdrant (если доступен и есть embedder)
        if self.qdrant and embedder:
            try:
                vec = embedder(query_text)  # -> List[float]
                if vec:
                    q_hits = self.qdrant.search(vector=vec, top_k=top_k, chat_id=chat_id)
                    results.extend(q_hits)
            except Exception:
                pass

        # 3) merge by (chat_id,msg_id,ts) — оставим лучший score
        merged: Dict[str, SearchHit] = {}
        for h in results:
            key = make_message_id(h.key.chat_id, h.key.msg_id, h.key.msg_date)
            if key not in merged or h.score > merged[key].score:
                merged[key] = h

        # 4) сортируем по score
        final = sorted(merged.values(), key=lambda x: x.score, reverse=True)[:top_k]
        return final


# === Помощники для индексации в Qdrant =====================================

def build_embedding_docs(messages: Iterable[Message], *, embedder: callable) -> List[EmbeddingDoc]:
    """
    Превращает сообщения в EmbeddingDoc: эмбеддинг + payload.
    embedder(text)->List[float]
    """
    docs: List[EmbeddingDoc] = []
    for m in messages:
        text = m.combined_text()
        if not text:
            continue
        vec = embedder(text)
        if not vec:
            continue
        mid = make_message_id(m.key.chat_id, m.key.msg_id, m.key.msg_date)
        docs.append(EmbeddingDoc(
            id=mid,
            vector=vec,
            payload=dict(
                chat_id=m.key.chat_id,
                msg_id=m.key.msg_id,
                msg_date=m.key.msg_date.isoformat(),
                msg_ts=int(m.key.msg_date.timestamp()),
                text=text[:2000],  # ограничим для payload
                media_type=m.media_type,
            )
        ))
    return docs
