# apps/bot/middlewares/rate_limit.py
from __future__ import annotations
import os, time, asyncio
from dataclasses import dataclass
from typing import Dict, Tuple, Optional
from telethon import events

# Конфиг через ENV (задай в .env при желании)
CHAT_QPS  = float(os.getenv("II_RL_CHAT_QPS",  "1.5"))  # сообщений в секунду на чат
CHAT_BURST= float(os.getenv("II_RL_CHAT_BRST", "6"))    # всплеск на чат
USER_QPS  = float(os.getenv("II_RL_USER_QPS",  "1.0"))  # сообщений в секунду на юзера
USER_BURST= float(os.getenv("II_RL_USER_BRST", "3"))
REPLY_ON_DROP = os.getenv("II_RL_REPLY", "0") == "1"    # отвечать ли «слишком часто»

@dataclass
class Bucket:
    rate: float     # токенов в сек
    burst: float    # максимум токенов
    tokens: float
    ts: float

    def take(self, cost: float = 1.0) -> bool:
        now = time.monotonic()
        elapsed = now - self.ts
        self.tokens = min(self.burst, self.tokens + elapsed * self.rate)
        self.ts = now
        if self.tokens >= cost:
            self.tokens -= cost
            return True
        return False

# пер-чат и пер-пользователь бакеты
_chat_buckets: Dict[int, Bucket] = {}
_user_buckets: Dict[Tuple[int, int], Bucket] = {}  # (chat_id, user_id) → Bucket

def _get_chat_bucket(chat_id: int) -> Bucket:
    b = _chat_buckets.get(chat_id)
    if not b:
        b = Bucket(CHAT_QPS, CHAT_BURST, CHAT_BURST, time.monotonic())
        _chat_buckets[chat_id] = b
    return b

def _get_user_bucket(chat_id: int, user_id: int) -> Bucket:
    key = (chat_id, user_id)
    b = _user_buckets.get(key)
    if not b:
        b = Bucket(USER_QPS, USER_BURST, USER_BURST, time.monotonic())
        _user_buckets[key] = b
    return b

async def should_process(event: events.common.EventCommon, *, cost: float = 1.0) -> bool:
    """
    ВСТАВЬ в начале каждого хэндлера:
        from apps.bot.middlewares.rate_limit import should_process
        if not await should_process(event): return
    """
    chat_id = getattr(event, "chat_id", None)
    user_id = getattr(getattr(event, "sender", None), "id", None) or getattr(event, "sender_id", None)
    if chat_id is None:
        return True  # вне чата — пропускаем
    if not _get_chat_bucket(chat_id).take(cost):
        return False
    if user_id is None:
        return True
    return _get_user_bucket(chat_id, int(user_id)).take(cost)

def attach(client):
    """
    Мягкая защита: если слишком часто — отправим предупреждение.
    ВНИМАНИЕ: это не останавливает другие хэндлеры автоматически!
    Чтобы отсеивать на 100%, добавьте проверку should_process(...) в них (см. выше).
    """
    @client.on(events.NewMessage(incoming=True))
    async def _gate(event: events.NewMessage.Event):
        # дешёвый быстрый фильтр, чтобы не спамить
        ok = await should_process(event)
        if ok:
            return
        if REPLY_ON_DROP:
            try:
                await event.reply("⏳ Слишком часто. Попробуй через пару секунд.")
            except Exception:
                pass
