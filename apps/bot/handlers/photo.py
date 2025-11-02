from __future__ import annotations
import os
from pathlib import Path
from telethon import events
from telethon.tl.types import Message

from media.image.ocr import ocr_any
from media.image.caption_llava import caption_image
from media.image.utils import ensure_jpeg

BLOBS_DIR = Path(os.getenv("BLOBS_DIR", "/mnt/d/iioksana/blobs"))
IMG_DIR   = BLOBS_DIR / "images"

PHOTO_OCR     = os.getenv("PHOTO_OCR","1") == "1"
PHOTO_CAPTION = os.getenv("PHOTO_CAPTION","1") == "1"

def _is_image_doc(msg: Message) -> bool:
    d = msg.document
    if not d: return False
    mt = (d.mime_type or "").lower()
    return mt.startswith("image/")

async def _download_image(event) -> Path | None:
    msg: Message = event.message
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    # Telethon: photo -> .photo; image doc -> .document with image/*
    if msg.photo or _is_image_doc(msg):
        # имя файла: images/<chatid>_<msgid>.jpg (конверт в JPEG)
        tmp_path = await event.client.download_media(msg, file=IMG_DIR / f"{event.chat_id}_{msg.id}")
        try:
            jpeg = ensure_jpeg(tmp_path, max_side=1600, quality=85)
        except Exception:
            jpeg = Path(tmp_path)
        # если Telethon сохранил .jpg сразу — jpeg уже указывает на файл в /tmp; перенесём в каталог
        final = IMG_DIR / f"{event.chat_id}_{msg.id}.jpg"
        try:
            Path(jpeg).replace(final)
            # удалим исходник если остался
            if tmp_path and Path(tmp_path) != final:
                Path(tmp_path).unlink(missing_ok=True)
        except Exception:
            final = Path(jpeg)
        return final
    return None

def setup(client):
    @client.on(events.NewMessage(func=lambda e: bool(e.photo or (e.message and e.message.document and (e.message.document.mime_type or '').startswith('image/')))))
    async def handle_photo(event):
        try:
            path = await _download_image(event)
            if not path:
                return
            parts = []
            if PHOTO_CAPTION:
                try:
                    cap = caption_image(path)
                    if cap.get("text"):
                        parts.append("🖼️ " + cap["text"])
                except Exception as e:
                    parts.append(f"⚠️ Caption error: {e}")
            if PHOTO_OCR:
                try:
                    oc = ocr_any(path)
                    text = (oc.get("text") or "").strip()
                    if text:
                        # укоротим до 600 символов
                        cut = (text[:600] + "…") if len(text) > 600 else text
                        parts.append("📝 OCR:\n" + cut)
                except Exception as e:
                    parts.append(f"⚠️ OCR error: {e}")
            if parts:
                await event.reply("\n\n".join(parts))
        except Exception as e:
            await event.reply(f"⚠️ photo handler error: {e}")
