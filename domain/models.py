from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional, Any, Dict, List, Tuple


# === Базовые сущности (DTO / domain models) ================================

@dataclass(slots=True)
class AppUser:
    user_id: int
    is_bot: bool = False
    username: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    lang_code: Optional[str] = None
    created_at: Optional[datetime] = None


@dataclass(slots=True)
class Chat:
    chat_id: int
    kind: str                   # private|group|supergroup|channel|unknown
    title: Optional[str] = None
    created_at: Optional[datetime] = None


@dataclass(slots=True, frozen=True)
class MessageKey:
    chat_id: int
    msg_id: int
    msg_date: datetime          # важно: ключ включает дату (партиционирование по date)


@dataclass(slots=True)
class Message:
    key: MessageKey
    sender_id: Optional[int] = None
    reply_to: Optional[int] = None
    text: Optional[str] = None
    ocr_text: Optional[str] = None
    stt_text: Optional[str] = None
    caption: Optional[str] = None
    media_type: Optional[str] = None  # photo|voice|video|gif|document|...
    media_path: Optional[str] = None
    meta: Dict[str, Any] = field(default_factory=dict)
    created_at: Optional[datetime] = None

    def combined_text(self) -> str:
        """Склеивает все текстовые поля для эмбеддингов/поиска/сниппета."""
        parts = [self.text, self.caption, self.stt_text, self.ocr_text]
        return "\n\n".join([p.strip() for p in parts if p and p.strip()])


@dataclass(slots=True)
class Attachment:
    id: Optional[int]
    key: MessageKey
    file_path: str
    file_sha256: Optional[str] = None
    mime_type: Optional[str] = None
    size_bytes: Optional[int] = None
    created_at: Optional[datetime] = None


@dataclass(slots=True)
class Persona:
    chat_id: int
    tone: Optional[str] = None
    style: Dict[str, Any] = field(default_factory=dict)
    updated_at: Optional[datetime] = None


@dataclass(slots=True)
class Memory:
    id: Optional[int]
    chat_id: Optional[int]
    user_id: Optional[int]
    kind: str
    content: str
    importance: int = 1
    meta: Dict[str, Any] = field(default_factory=dict)
    created_at: Optional[datetime] = None


@dataclass(slots=True)
class Job:
    id: Optional[int]
    rq_job_id: Optional[str]
    kind: str
    status: str
    payload: Dict[str, Any] = field(default_factory=dict)
    created_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


@dataclass(slots=True)
class Summary:
    id: Optional[int]
    chat_id: int
    period_start: Optional[datetime]
    period_end: Optional[datetime]
    text: str
    meta: Dict[str, Any] = field(default_factory=dict)
    created_at: Optional[datetime] = None


# === Поиск / RAG ===========================================================

@dataclass(slots=True)
class EmbeddingDoc:
    """
    Документ для векторной БД.
    id — любой уникальный строковый id (например, f"{chat_id}:{msg_id}:{int(msg_date.timestamp())}")
    vector — эмбеддинг (list[float])
    payload — metadata для фильтрации/сниппетов (chat_id, msg_id, msg_date, text, etc.)
    """
    id: str
    vector: List[float]
    payload: Dict[str, Any]


@dataclass(slots=True)
class SearchHit:
    key: MessageKey
    score: float
    snippet: str
    source: str      # "qdrant" | "trgm"

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["key"] = {
            "chat_id": self.key.chat_id,
            "msg_id": self.key.msg_id,
            "msg_date": self.key.msg_date.isoformat(),
        }
        return d


# === Помощники =============================================================

def make_message_id(chat_id: int, msg_id: int, msg_date: datetime) -> str:
    return f"{chat_id}:{msg_id}:{int(msg_date.timestamp())}"


def make_snippet(text: str, q: Optional[str] = None, max_len: int = 240) -> str:
    if not text:
        return ""
    t = " ".join(text.split())
    if len(t) <= max_len:
        return t
    if not q:
        return t[: max_len - 1] + "…"
    # наивный подсвет вокруг первого вхождения
    i = t.lower().find(q.lower())
    if i < 0:
        return t[: max_len - 1] + "…"
    left = max(0, i - max_len // 4)
    right = min(len(t), i + len(q) + max_len // 2)
    frag = t[left:right]
    if left > 0:
        frag = "… " + frag
    if right < len(t):
        frag = frag + " …"
    return frag
