from __future__ import annotations
import os, shutil, hashlib, mimetypes
from pathlib import Path
from typing import Optional, Tuple
from datetime import datetime

from domain.models import Attachment, MessageKey
from domain.repositories import PgRepository

BLOB_ROOT = Path(os.getenv("BLOB_ROOT", "/mnt/d/iioksana/blobs")).resolve()

def _ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)

def _hash_file(path: Path, algo="sha256") -> str:
    h = hashlib.new(algo)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()

def build_media_path(chat_id: int, msg_id: int, msg_date: datetime, filename: str) -> Path:
    y = msg_date.strftime("%Y")
    m = msg_date.strftime("%m")
    base = BLOB_ROOT / y / m / str(chat_id)
    _ensure_dir(base)
    return base / filename

async def save_and_register(
    chat_id: int, msg_id: int, msg_date: datetime,
    tmp_file: Path, original_name: Optional[str] = None, mime: Optional[str] = None
) -> Tuple[int, Path]:
    """
    Сохраняет файл в BLOB_ROOT/YYYY/MM/<chat_id>/, считает sha256 и регистрирует в БД (attachment).
    Возвращает (attachment_id, final_path).
    """
    original_name = original_name or tmp_file.name
    mime = mime or (mimetypes.guess_type(original_name)[0] or "application/octet-stream")
    target = build_media_path(chat_id, msg_id, msg_date, original_name)
    _ensure_dir(target.parent)
    shutil.move(str(tmp_file), target)
    sha = _hash_file(target)
    size = target.stat().st_size

    repo = PgRepository()
    key = MessageKey(chat_id=chat_id, msg_id=msg_id, msg_date=msg_date)
    att = Attachment(id=None, key=key, file_path=str(target), file_sha256=sha, mime_type=mime, size_bytes=size)
    att_id = await repo.insert_attachment(att)
    return att_id, target
