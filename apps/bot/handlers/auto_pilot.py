import logging
import os
from telethon import events
from telethon.tl.types import Message

from domain.services.conversation import free_reply

AUTOPILOT_ON = os.getenv("AUTOPILOT", "0") == "1"
log = logging.getLogger("autopilot")

def _render_transcript(msgs):
    lines = []
    for m in msgs:
        if not isinstance(m, Message):
            continue
        author = "me" if m.out else (getattr(m.sender, "username", None) or str(m.sender_id))
        text = (m.message or "").replace("\\n", " ").strip()
        if not text:
            text = "[media]"
        lines.append(f"{author}: {text}")
    return "\\n".join(lines[-80:])

async def _on_message(event: events.NewMessage.Event):
    # логируем любое новое сообщение
    try:
        who = "me" if event.out else (getattr(getattr(event, "sender", None), "username", None) or str(event.sender_id))
    except Exception:
        who = "?"
    txt = (event.raw_text or "").replace("\r\n", " ").replace("\n", " ").replace("\t", " ").strip()
    # (autofix) удалён обломок предыдущей строки
    # (autofix) удалён обломок предыдущей строки
    log.info("msg chat=%s id=%s out=%s from=%s text=%r", event.chat_id, getattr(event.message, "id", None), event.out, who, txt)
    if event.out:
        log.debug("skip own message")
        return
    # используем client из самого события, без глобальных импортов
    client = event.client
    msgs = [m async for m in client.iter_messages(event.chat_id, limit=60)]
    transcript = _render_transcript(reversed(msgs))
    reply = await free_reply(chat_id=event.chat_id, user_id=(event.sender_id or 0), transcript_text=transcript)
    reply = (reply or "").strip()
    if reply:
        await client.send_message(event.chat_id, reply, reply_to=event.message.id)

def register(client):
    log.info('autopilot: registering handler (AUTOPILOT_ON=%s)', AUTOPILOT_ON)
    if not AUTOPILOT_ON:
        return
    # регистрируем обработчик после инициализации клиента
    client.add_event_handler(_on_message, events.NewMessage)


