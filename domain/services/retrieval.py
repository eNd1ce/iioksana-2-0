from __future__ import annotations
"""
RAG / Retrieval сервис:
- локальный эмбеддер (SentenceTransformers) с инструкциями для E5/BGE
- индексация сообщений в Qdrant
- гибридный поиск (Qdrant + PG триграммы)
- CLI: python -m domain.services.retrieval --help
"""
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional, Iterable, Tuple

# опциональные зависимости

from domain.models import Message, MessageKey
from domain.repositories import (
    PgRepository, QdrantRepository, RetrievalRepository,
    build_embedding_docs
)

# -------------------- Embedder --------------------

_MODEL_NAME = os.getenv("EMBED_MODEL", "intfloat/e5-large-v2")  # или "BAAI/bge-m3"
_DEVICE     = os.getenv("EMBED_DEVICE", "cpu")                  # cuda / cpu
_BATCH      = int(os.getenv("EMBED_BATCH", "32"))

# инструкции зависят от семейства модели
def _infer_instructions(model_name: str) -> tuple[str, str]:
    nm = model_name.lower()
    # E5/BGE одинаково любят "query:" / "passage:"
    if "e5" in nm or "bge" in nm:
        return "query: ", "passage: "
    # по умолчанию без инструкций
    return "", ""


# -------------------- Indexing --------------------

async def fetch_messages_for_index(pg: PgRepository, chat_id: int, limit: int = 2000) -> List[Message]:
    """
    Проста: берём последние N сообщений чата. Можно расширить до 'since' и инкрементальной индексации.
    """
    return await pg.fetch_recent_messages(chat_id=chat_id, limit=limit)

def _to_docs(messages: Iterable[Message], embedder: _Embedder) -> List:
    """
    Преобразует сообщения → EmbeddingDoc с эмбеддингами через build_embedding_docs.
    """
    def _embed(text: str) -> List[float]:
        return embedder.encode_passages([text])[0] if text else []
    return build_embedding_docs(messages, embedder=_embed)

def index_docs_qdrant(qdr: QdrantRepository, docs: List) -> int:
    if not docs:
        return 0
    return qdr.upsert(docs)

async def index_chat(chat_id: int, limit: int = 2000) -> int:
    """
    Индексирует последние N сообщений одного чата в Qdrant.
    Возвращает число заиндексированных документов.
    """
    pg = PgRepository()
    msgs = await fetch_messages_for_index(pg, chat_id, limit=limit)
    if not msgs:
        return 0
    emb = get_embedder()
    docs = _to_docs(msgs, emb)
    qdr = QdrantRepository()  # бросит, если Qdrant выключен/не установлен
    return index_docs_qdrant(qdr, docs)

async def index_all_chats(limit_per_chat: int = 2000) -> int:
    """
    Индексирует все чаты (последние N сообщений на чат).
    Возвращает суммарное количество заиндексированных документов.
    """
    from persistence.pg import db
    await db.ensure_pool()
    chat_ids = await PgRepository().pg.all_chat_ids() if hasattr(PgRepository(), "pg") else await db.all_chat_ids()
    total = 0
    emb = get_embedder()
    qdr = QdrantRepository()
    for cid in chat_ids:
        msgs = await fetch_messages_for_index(PgRepository(), cid, limit=limit_per_chat)
        docs = _to_docs(msgs, emb)
        total += index_docs_qdrant(qdr, docs)
    return total

# -------------------- Search --------------------

async def search(chat_id: int, query: str, top_k: int = 20) -> List[dict]:
    """
    Гибридный поиск: PG триграммы + Qdrant (если включён).
    Возвращает список словарей {key:{chat_id,msg_id,msg_date}, score, snippet, source}
    """
    rr = RetrievalRepository()
    # если есть Qdrant и эмбеддер — используем векторный слой
    embedder_fn = None
    try:
        emb = get_embedder()
        embedder_fn = lambda s: emb.encode_query(s)
    except Exception:
        embedder_fn = None

    hits = await rr.search(chat_id=chat_id, query_text=query, embedder=embedder_fn, top_k=top_k)
    return [h.to_dict() for h in hits]

# -------------------- CLI --------------------

def _cli():
    import argparse, asyncio, json
    ap = argparse.ArgumentParser(description="iioksana retrieval tools")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_idx = sub.add_parser("index", help="index chat or all chats into Qdrant")
    p_idx.add_argument("--chat", type=int, help="chat_id (omit for all chats)")
    p_idx.add_argument("--limit", type=int, default=2000, help="messages per chat")

    p_s = sub.add_parser("search", help="hybrid search")
    p_s.add_argument("--chat", type=int, required=True, help="chat_id")
    p_s.add_argument("--q", type=str, required=True, help="query text")
    p_s.add_argument("--topk", type=int, default=20)

    args = ap.parse_args()
    if args.cmd == "index":
        if args.chat:
            n = asyncio.run(index_chat(args.chat, limit=args.limit))
            print(f"indexed docs: {n}")
        else:
            n = asyncio.run(index_all_chats(limit_per_chat=args.limit))
            print(f"indexed total docs: {n}")
    elif args.cmd == "search":
        res = asyncio.run(search(args.chat, args.q, top_k=args.topk))
        print(json.dumps(res, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    _cli()
