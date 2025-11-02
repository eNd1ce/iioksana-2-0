from __future__ import annotations
import os
from pathlib import Path
from telethon import events
from telethon.tl.types import Message, DocumentAttributeAnimated

from media.video.keyframes import extract_keyframes
from media.image.caption_llava import caption_image

BLOBS_DIR = Path(os.getenv("BLOBS_DIR", "/mnt/d/iioksana/blobs"))
GIF_DIR   = BLOBS_DIR / "gifs"
FR_DIR    = BLOBS_DIR / "frames"

GIF_CAPTION = os.getenv("GIF_CAPTION","1") == "1"

def _is_gif(msg: Message) -> bool:
    d = msg.document
    if not d: return False
    mt = (d.mime_type or "").lower()
    if mt != "video/mp4":
        return False
    # Telegram “GIF” = mp4 с атрибутом Animated
    return any(isinstance(a, DocumentAttributeAnimated) for a in (d.attributes or []))

async def _download_gif(event) -> Path | None:
    msg: Message = event.message
    GIF_DIR.mkdir(parents=True, exist_ok=True)
    if _is_gif(msg):
        path = await event.client.download_media(msg, file=GIF_DIR / f"{event.chat_id}_{msg.id}.mp4")
        return Path(path)
    return None

def setup(client):
    @client.on(events.NewMessage(func=lambda e: bool(e.message and _is_gif(e.message))))
    async def handle_gif(event):
        try:
            path = await _download_gif(event)
            if not path:
                return
            # возьмём 1-2 ключевых кадра (scene detect)
            out_dir = FR_DIR / f"{event.chat_id}_{event.id}_gif"
            frames = extract_keyframes(path, out_dir, mode="scene", scene_th=0.4, limit=2)
            parts = []
            if GIF_CAPTION and frames:
                try:
                    # подпишем первый кадр
                    cap = caption_image(frames[0])
                    if cap.get("text"):
                        parts.append("🎞️ " + cap["text"])
                except Exception as e:
                    parts.append(f"⚠️ GIF caption error: {e}")
            if parts:
                await event.reply("\n\n".join(parts))
        except Exception as e:
            await event.reply(f"⚠️ gif handler error: {e}")
