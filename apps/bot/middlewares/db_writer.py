from __future__ import annotations
from telethon import events
from telethon.tl.types import Message, User
from persistence.pg import db

def _kind_from_event(e: events.NewMessage.Event) -> str:
    try:
        if e.is_private: return "private"
        if e.is_group: return "group"
        if e.is_channel: return "channel"
    except Exception:
        pass
    return "unknown"

def attach(client):
    @client.on(events.NewMessage(incoming=True))
    async def _db_log(event: events.NewMessage.Event):
        m: Message = event.message
        if not m: return
        # upsert user
        try:
            sender: User = await m.get_sender()
            await db.upsert_user(
                user_id=sender.id,
                is_bot=bool(getattr(sender,"bot",False)),
                username=getattr(sender,"username",None),
                first_name=getattr(sender,"first_name",None),
                last_name=getattr(sender,"last_name",None),
                lang_code=getattr(sender,"lang_code",None),
            )
        except Exception:
            pass

        # upsert chat
        try:
            kind = _kind_from_event(event)
            title = None
            if event.is_group or event.is_channel:
                ent = await event.get_chat()
                title = getattr(ent, "title", None)
            await db.upsert_chat(chat_id=event.chat_id, kind=kind, title=title)
        except Exception:
            pass

        # save message skeleton (текст/кэпшен/тип медиа — без пути)
        media_type = None
        if m.photo: media_type = "photo"
        elif m.video: media_type = "video"
        elif getattr(m,"voice",None) or getattr(m,"audio",None): media_type = "voice"
        elif m.document: media_type = "document"
        elif getattr(m,"gif",False): media_type = "gif"

        try:
            await db.save_incoming_message(
                chat_id=event.chat_id, msg_id=m.id,
                sender_id=getattr(m,"sender_id", None),
                text=(m.raw_text if not m.media else None),
                caption=getattr(m,"message",None) if m.media else None,
                media_type=media_type
            )
        except Exception:
            pass
