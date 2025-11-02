from __future__ import annotations
from typing import List
from . import Encoder
from .cache import get as cache_get, put as cache_put

try:
    from sentence_transformers import SentenceTransformer
except Exception:
    SentenceTransformer = None  # type: ignore

def _prefixes(): return "query: ", "passage: "

class E5MultiEncoder(Encoder):
    def __init__(self, model_name: str = "intfloat/multilingual-e5-large", device: str = "cpu", batch_size: int = 32):
        if SentenceTransformer is None:
            raise RuntimeError("Нужно установить sentence-transformers")
        self.m = SentenceTransformer(model_name, device=device)
        self.bs = batch_size
        self.model_name = model_name
        self.qp, self.pp = _prefixes()

    def encode_passages(self, texts: List[str]) -> List[List[float]]:
        if not texts: return []
        out, miss_idx, miss_txt = [], [], []
        for i, t in enumerate(texts):
            c = cache_get(self.model_name, "passage", t or "")
            if c is None:
                miss_idx.append(i); miss_txt.append(self.pp + (t or ""))
            else:
                out.append(c)
        if miss_txt:
            vecs = self.m.encode(miss_txt, batch_size=self.bs, normalize_embeddings=True, convert_to_numpy=True)
            vecs = [v.astype("float32").tolist() for v in vecs]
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
        v = self.m.encode([s], normalize_embeddings=True, convert_to_numpy=True)[0]
        vec = v.astype("float32").tolist()
        cache_put(self.model_name, "query", q or "", vec)
        return vec
