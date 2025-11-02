# apps/bot/middlewares/chat_context_bootstrap.py
from __future__ import annotations
import os, json, asyncio
from pathlib import Path
from typing import Dict, Any

_PERSONA_FILE = None
_persona_cache: Dict[str, Dict[str, Any]] = {}   # chat_id(str) -> persona dict
_chat_runtime: Dict[int, Dict[str, Any]] = {}    # runtime счётчики/кэш на процесс

def _data_root() -> Path:
    return Path(os.getenv("DATA_ROOT", "/mnt/d/iioksana-data"))

def _persona_path() -> Path:
    global _PERSONA_FILE
    if _PERSONA_FILE is None:
        _PERSONA_FILE = _data_root() / "persona.json"
        _PERSONA_FILE.parent.mkdir(parents=True, exist_ok=True)
    return _PERSONA_FILE

def _load_persona() -> Dict[str, Dict[str, Any]]:
    path = _persona_path()
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}

def _save_persona(store: Dict[str, Dict[str, Any]]) -> None:
    path = _persona_path()
    path.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")

# ----- публичные хелперы (используй в командах/хэндлерах при желании)
def get_persona(chat_id: int) -> Dict[str, Any]:
    """ Возвращает объект персоны чата (может быть пустым). """
    return _persona_cache.get(str(chat_id), {})

def set_persona(chat_id: int, **fields) -> Dict[str, Any]:
    """ Обновляет/создаёт персону для чата и сохраняет на диск. """
    cid = str(chat_id)
    cur = _persona_cache.get(cid, {})
    cur.update(fields)
    _persona_cache[cid] = cur
    _save_persona(_persona_cache)
    return cur

def get_runtime(chat_id: int) -> Dict[str, Any]:
    """ Временный кэш на процесс: счётчики сообщений, последние пути и т.п. """
    return _chat_runtime.setdefault(chat_id, {"msg_count": 0})

# ----- attach
def attach(client):
    """
    Загружает persona.json в память, размещает удобный доступ в client.
    Добавляет лёгкий счётчик сообщений на чат (runtime).
    """
    global _persona_cache
    _persona_cache = _load_persona()

    # доступ из других модулей через client
    client.ii_get_persona = get_persona
    client.ii_set_persona = set_persona
    client.ii_get_runtime = get_runtime

    # счётчик (можно использовать для лёгкой адаптации стиля)
    from telethon import events
    @client.on(events.NewMessage(incoming=True))
    async def _bump(event: events.NewMessage.Event):
        rt = get_runtime(event.chat_id)
        rt["msg_count"] = rt.get("msg_count", 0) + 1
