from __future__ import annotations
import os, asyncio, time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from qdrant_client import QdrantClient, models

# ENV:
# QDRANT_URL=http://127.0.0.1:6333
# QDRANT_API_KEY= (опц.)
# QDRANT_COLLECTION=iioksana_messages
# QDRANT_VECTOR_SIZE=1024
# QDRANT_DISTANCE=Cosine   # Cosine|Dot|Euclid
# QDRANT_AUTOFIX=1         # пересоздать коллекцию при несовпадении размерности

@dataclass
class ScoredHit:
    id: str
    score: float
    payload: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "score": float(self.score), "payload": self.payload}

class QdrantStore:
    def __init__(self):
        self.url = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
        self.api_key = os.getenv("QDRANT_API_KEY") or None
        self.collection = os.getenv("QDRANT_COLLECTION", "iioksana_messages")
        self.vector_size = int(os.getenv("QDRANT_VECTOR_SIZE", "1024"))
        dist_name = os.getenv("QDRANT_DISTANCE", "Cosine").lower()
        self.distance = {
            "cosine": models.Distance.COSINE,
            "dot": models.Distance.DOT,
            "euclid": models.Distance.EUCLID
        }.get(dist_name, models.Distance.COSINE)
        self._client = QdrantClient(url=self.url, api_key=self.api_key, timeout=60.0)

    # --- низкоуровневое ---
    def _has_collection(self) -> bool:
        names = [c.name for c in self._client.get_collections().collections]
        return self.collection in names

    def _get_collection_info(self) -> Optional[models.CollectionInfo]:
        try:
            return self._client.get_collection(self.collection)
        except Exception:
            return None

    def _recreate_collection(self):
        try:
            self._client.delete_collection(self.collection)
        except Exception:
            pass
        self._client.recreate_collection(
            collection_name=self.collection,
            vectors_config=models.VectorParams(size=self.vector_size, distance=self.distance)
        )

    async def ensure(self, vector_size: Optional[int] = None):
        vs = int(vector_size or self.vector_size)
        def _ensure():
            if not self._has_collection():
                self._client.recreate_collection(
                    collection_name=self.collection,
                    vectors_config=models.VectorParams(size=vs, distance=self.distance)
                )
                return
            info = self._get_collection_info()
            if not info:
                self._recreate_collection(); return
            actual = info.config.params.vectors.size  # type: ignore
            if actual != vs:
                if os.getenv("QDRANT_AUTOFIX","1") == "1":
                    self.vector_size = vs
                    self._recreate_collection()
                else:
                    raise RuntimeError(f"Qdrant collection dim mismatch: actual={actual} expected={vs}")
        await asyncio.to_thread(_ensure)

    # --- высокоуровневое API ---
    async def upsert_points(self, points: List[Dict[str, Any]]):
        """
        points: [{id, vector, payload:{chat_id, text, msg_id, date, ...}}, ...]
        """
        await self.ensure()
        def _upsert():
            self._client.upsert(
                collection_name=self.collection,
                points=models.Batch.construct(
                    ids=[p["id"] for p in points],
                    vectors=[p["vector"] for p in points],
                    payloads=[p.get("payload", {}) for p in points],
                )
            )
        await asyncio.to_thread(_upsert)

    async def search(self, query_vector: List[float], *, top_k: int = 8, chat_id: Optional[int] = None) -> List[ScoredHit]:
        await self.ensure(vector_size=len(query_vector))
        def _search() -> List[ScoredHit]:
            flt = None
            if chat_id is not None:
                flt = models.Filter(must=[models.FieldCondition(key="chat_id", match=models.MatchValue(value=int(chat_id)))])
            res = self._client.search(
                collection_name=self.collection,
                query_vector=query_vector,
                limit=top_k,
                with_payload=True,
                score_threshold=None,
                query_filter=flt
            )
            out: List[ScoredHit] = []
            for r in res:
                out.append(ScoredHit(id=str(r.id), score=float(r.score), payload=r.payload or {}))
            return out
        return await asyncio.to_thread(_search)

    async def delete_chat(self, chat_id: int) -> int:
        await self.ensure()
        def _del() -> int:
            cond = models.Filter(must=[models.FieldCondition(key="chat_id", match=models.MatchValue(value=int(chat_id)))])
            res = self._client.delete(self.collection, points_selector=models.PointIdsList(points=[]),  # placeholder
                                      wait=True,  # ensure consistency
                                      )
            # Qdrant 1.x не поддерживает delete by filter через client.delete в некоторых версиях.
            # Используем delete_by_filter (если доступно):
            try:
                r = self._client.delete_using_filter(collection_name=self.collection, collection_filter=cond, wait=True)
                return int(getattr(r, "status", 0) == "acknowledged")
            except Exception:
                return 0
        return await asyncio.to_thread(_del)

# singleton
store = QdrantStore()
