import os, asyncio, random
import os
from persistence.pg import db
from llm.adapters import get_text_adapter
import os
from llm.adapters import get_text_adapter
from __future__ import annotations
from pathlib import Path
from telethon import events
from telethon.tl.types import Message
from apps.bot.middlewares.rate_limit import should_process
from core.telemetry import messages_total
from core.events import publish, Event


async def generate_reply(chat_id: int, user_id: int | None, text: str) -> str:
    use_openai = os.getenv('USE_OPENAI','1')=='1' and os.getenv('OPENAI_API_KEY','')
    system = None
    if os.getenv('DB_ENABLED','0')=='1':
        try:
            import asyncio
            # получим персону текущего чата
            async def _gp():
                await db.ensure_pool()
                rows = await db._pool.fetch('SELECT tone, style FROM persona WHERE chat_id=$1', chat_id)
                return dict(rows[0]) if rows else None
            persona = asyncio.get_event_loop().run_until_complete(_gp())
            if persona:
                tone = persona.get('tone') or 'нейтральный'
                style = persona.get('style') or {}
                lang = style.get('language','ru')
                emoji = 'в меру' if style.get('emoji') else 'без'
                short = 'кратко' if style.get('short') else 'подробно'
                system = f"Ты отвечаешь в стиле: {tone}. Язык: {lang}. Используй эмодзи {emoji}. Пиши {short}."
        except Exception:
            pass
    if use_openai:
        try:
            adapter = get_text_adapter('openai')
            resp = await adapter.generate([{'role':'user','content': text}], system=system)
            return resp or '(пустой ответ)'
        except Exception as e:
            return f'⚠️ OpenAI error: {e}'
    return f'iioksana: {text}'
    if os.getenv('USE_OPENAI','1')=='1' and os.getenv('OPENAI_API_KEY',''):

        try:

            adapter = get_text_adapter('openai')

            # TODO: сюда позже подставим автоперсону из БД как system

            resp = await adapter.generate([{'role':'user','content': text}], system=None)

            return resp or '(пустой ответ)'

        except Exception as e:

            return f'⚠️ OpenAI error: {e}'

    # фолбэк — эхо

    return f'iioksana: {text}'



def register(client, blob_dir: Path, **_):

    @client.on(events.NewMessage(incoming=True))

    async def on_text(event: events.NewMessage.Event):

        if not await should_process(event): return

        m: Message = event.message

        if not m or m.media: return

        txt = (m.raw_text or "").strip()

        if not txt: return

        messages_total.labels("text").inc()

        await publish("iioksana:msg", Event(type="text_in", chat_id=event.chat_id, msg_id=m.id))

        reply = await generate_reply(event.chat_id, getattr(m, "sender_id", None), txt)

        await event.reply(reply[:4096])

    # --- persona incremental EMA (non-blocking) ---
    try:
        if float(os.getenv("PERSONA_INCREMENTAL","1")) == 1.0 and random.random() < float(os.getenv("PERSONA_INC_RATE","0.2")):
            asyncio.create_task(
                refresh_chat_persona(chat_id=event.chat_id, window=int(os.getenv("PERSONA_INC_WINDOW","200")), alpha=float(os.getenv("PERSONA_EMA_ALPHA","0.2")))
            )
    except Exception as _e:
        pass
    # ----------------------------------------------
