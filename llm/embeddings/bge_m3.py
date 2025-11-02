from __future__ import annotations
import os
from typing import List
from . import Encoder
from .cache import get as cache_get, put as cache_put

try:
    from FlagEmbedding import BGEM3FlagModel  # pip install FlagEmbedding
    _HAS_FLAG = True
except Exception:
    _HAS_FLAG = False
    try:
        from sentence_transformers import SentenceTransformer
    except Exception:
        SentenceTransformer = None  # type: ignore

def _prefixes(): return "query: ", "passage: "

class BGE_M3_Encoder(Encoder):
    def __init__(self, model_name: str = "BAAI/bge-m3", device: str = "cpu", batch_size: int = 32):
        self.model_name = model_name
        self.device = device
        self.batch = batch_size
        self.qp, self.pp = _prefixes()
        if _HAS_FLAG:
            self.model = BGEM3FlagModel(model_name, use_fp16=(device!="cpu"), device=device)
            self.kind = "flag"
        else:
            if SentenceTransformer is None:
                raise RuntimeError("Нужно установить FlagEmbedding или sentence-transformers")
            self.model = SentenceTransformer(model_name, device=device)
            self.kind = "st"

    def encode_passages(self, texts: List[str]) -> List[List[float]]:
        if not texts: return []
        out: List[List[float]] = []
        miss_idx, miss_txt = [], []
        for i, t in enumerate(texts):
            c = cache_get(self.model_name, "passage", t or "")
            if c is None:
                miss_idx.append(i); miss_txt.append(self.pp + (t or ""))
            else:
                out.append(c)
        if miss_txt:
            if self.kind == "flag":
                vecs = self.model.encode(miss_txt, batch_size=self.batch, normalize_embeddings=True)["dense_vecs"]
            else:
                vecs = self.model.encode(miss_txt, batch_size=self.batch, normalize_embeddings=True, convert_to_numpy=True)  # type: ignore
            vecs = [v.astype("float32").tolist() for v in vecs]
            # сохранение и склейка по местам
            j = 0
            merged = []
            for i in range(len(texts)):
                if i in miss_idx:
                    v = vecs[j]; j += 1
                    cache_put(self.model_name, "passage", texts[i] or "", v)
                    merged.append(v)
                else:
                    merged.append(out.pop(0))
            return merged
        return out

    def encode_query(self, q: str) -> List[float]:
        c = cache_get(self.model_name, "query", q or "")
        if c is not None: return c
        s = self.qp + (q or "")
        if self.kind == "flag":
            v = self.model.encode_queries([s], normalize_embeddings=True)["dense_vecs"][0]
        else:
            v = self.model.encode([s], normalize_embeddings=True, convert_to_numpy=True)[0]  # type: ignore
        vec = v.astype("float32").tolist()
        cache_put(self.model_name, "query", q or "", vec)
        return vec
