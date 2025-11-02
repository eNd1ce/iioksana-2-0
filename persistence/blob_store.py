from __future__ import annotations
import os, hashlib
from pathlib import Path
from typing import Optional, Union

# ENV:
# BLOBS_DIR=/mnt/d/iioksana/blobs

ROOT = Path(os.getenv("BLOBS_DIR", "/mnt/d/iioksana/blobs")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)

def _hash_path(name: str) -> Path:
    """
    Раскладываем файлы по подпапкам по хешу, чтобы не было десятков тысяч в одной директории.
    """
    h = hashlib.sha1(name.encode("utf-8")).hexdigest()
    return Path(h[:2]) / h[2:4]

def ensure_dir(p: Union[str, Path]) -> Path:
    p = Path(p)
    p.mkdir(parents=True, exist_ok=True)
    return p

def path_for(category: str, *, name: str, suffix: Optional[str] = None) -> Path:
    """
    Возвращает путь вида: ROOT/category/<h1>/<h2>/<name>[.suffix]
    """
    sub = _hash_path(name)
    d = ensure_dir(ROOT / category / sub)
    if suffix and not name.endswith(f".{suffix}"):
        return d / f"{name}.{suffix}"
    return d / name

def save_bytes(category: str, *, name: str, data: bytes, suffix: Optional[str] = None) -> Path:
    p = path_for(category, name=name, suffix=suffix)
    p.write_bytes(data)
    return p

def exists(category: str, *, name: str, suffix: Optional[str] = None) -> bool:
    return path_for(category, name=name, suffix=suffix).exists()

def as_posix(p: Union[str, Path]) -> str:
    return str(Path(p).resolve().as_posix())
