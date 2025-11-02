from __future__ import annotations
import json, asyncio
from dataclasses import dataclass, asdict
from typing import AsyncIterator, Optional
from redis.asyncio import Redis
from .config import settings
from .logging import get_logger

log = get_logger("events")

@dataclass
class Event:
    type: str
    chat_id: Optional[int] = None
    msg_id: Optional[int] = None
    payload: Optional[dict] = None

    def to_bytes(self) -> bytes:
        return json.dumps(asdict(self), ensure_ascii=False).encode("utf-8")

    @staticmethod
    def from_bytes(b: bytes) -> "Event":
        d = json.loads(b.decode("utf-8"))
        return Event(**d)

def _redis() -> Redis:
    return Redis.from_url(settings.REDIS_URL, decode_responses=False)

async def publish(channel: str, event: Event) -> None:
    r = _redis()
    try:
        await r.publish(channel, event.to_bytes())
        log.info("event_publish", channel=channel, type=event.type, chat_id=event.chat_id, msg_id=event.msg_id)
    finally:
        await r.aclose()

async def subscribe(pattern: str) -> AsyncIterator[Event]:
    """
    Асинхронный итератор по событиям (поддерживает pattern '*').
    Пример:
        async for ev in subscribe("iioksana:*"):
            ...
    """
    r = _redis()
    p = r.pubsub()
    await p.psubscribe(pattern)
    log.info("event_subscribed", pattern=pattern)
    try:
        while True:
            msg = await p.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if msg and msg.get("type") in ("message","pmessage"):
                data = msg.get("data")
                try:
                    ev = Event.from_bytes(data if isinstance(data, (bytes,bytearray)) else data.encode())
                    yield ev
                except Exception:
                    log.warning("event_bad_message")
            await asyncio.sleep(0)
    finally:
        await p.close()
        await r.aclose()
