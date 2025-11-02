# apps/bot/middlewares/logging.py
from __future__ import annotations
import json, logging, time, os
from logging.handlers import RotatingFileHandler
from pathlib import Path
from datetime import datetime, timezone

from telethon import events

_LOGGER = None

def _ts_iso():
    return datetime.now(timezone.utc).isoformat()

def _ensure_logger() -> logging.Logger:
    global _LOGGER
    if _LOGGER is not None:
        return _LOGGER

    data_root = Path(os.getenv("DATA_ROOT", "/mnt/d/iioksana-data"))
    log_dir = data_root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "bot.log"

    logger = logging.getLogger("iioksana")
    logger.setLevel(logging.INFO)

    fh = RotatingFileHandler(str(log_path), maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8")
    ch = logging.StreamHandler()

    class JsonFormatter(logging.Formatter):
        def format(self, record: logging.LogRecord) -> str:
            base = {
                "ts": _ts_iso(),
                "level": record.levelname,
                "msg": record.getMessage(),
            }
            if isinstance(getattr(record, "extra", None), dict):
                base.update(record.extra)
            return json.dumps(base, ensure_ascii=False)

    fmt = JsonFormatter()
    fh.setFormatter(fmt)
    ch.setFormatter(fmt)

    # избегаем дублирования, если attach() вызывается повторно
    logger.handlers.clear()
    logger.addHandler(fh)
    logger.addHandler(ch)

    _LOGGER = logger
    return logger

def _log(kind: str, **extra):
    logger = _ensure_logger()
    rec = logging.LogRecord("iioksana", logging.INFO, fn="", lno=0, msg=kind, args=(), exc_info=None)
    rec.extra = extra
    logger.handle(rec)

def attach(client):
    """
    Подключаем минимальную телеметрию:
    - входящие сообщения (тип, длина текста, флаги медиа, chat_id/sender_id)
    - callback query
    - исключения asyncio в event loop
    Логи в JSON: /mnt/d/.../logs/bot.log
    """
    _ensure_logger()
    _log("startup", version="1.0")

    # Входящие сообщения
    @client.on(events.NewMessage(incoming=True))
    async def _in(event: events.NewMessage.Event):
        m = event.message
        if not m:
            return
        meta = {
            "chat_id": event.chat_id,
            "sender_id": getattr(m, "sender_id", None),
            "has_media": bool(m.media),
            "has_photo": bool(getattr(m, "photo", None)),
            "has_video": bool(getattr(m, "video", None)),
            "has_voice": bool(getattr(m, "voice", None) or getattr(m, "audio", None)),
            "len_text": len((m.raw_text or "")),
            "msg_id": m.id,
            "type": "message",
        }
        _log("incoming", **meta)

    # CallbackQuery (inline кнопки)
    @client.on(events.CallbackQuery)
    async def _cbq(event: events.CallbackQuery.Event):
        try:
            data = event.data.decode(errors="ignore") if event.data else ""
        except Exception:
            data = ""
        _log("callback", chat_id=event.chat_id, sender_id=getattr(event, "sender_id", None),
             data=data, type="callback")

    # Исключения asyncio → лог
    loop = client.loop
    old_handler = loop.get_exception_handler()

    def _exc_handler(loop, context):
        _log("asyncio_error", where=str(context.get("future") or context.get("handle")),
             error=str(context.get("exception") or context.get("message")))
        if old_handler:
            old_handler(loop, context)

    loop.set_exception_handler(_exc_handler)

    _log("logging_attached")
