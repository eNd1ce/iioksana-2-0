from __future__ import annotations
import os
from pathlib import Path
from telethon import events
from telethon.tl.types import Message

from media.video.keyframes import extract_keyframes
from media.image.caption_llava import caption_image
from domain.pipelines.stt_pipeline import transcribe
from media.ffmpeg_utils import has_video

BLOBS_DIR = Path(os.getenv("BLOBS_DIR", "/mnt/d/iioksana/blobs"))
VID_DIR   = BLOBS_DIR / "videos"
FR_DIR    = BLOBS_DIR / "frames"

VIDEO_KEYFRAMES = os.getenv("VIDEO_KEYFRAMES","scene")  # scene|i
VIDEO_SCENE_TH  = float(os.getenv("VIDEO_SCENE_TH","0.3"))
VIDEO_FRAMES    = int(os.getenv("VIDEO_FRAMES","6"))
VIDEO_STT       = os.getenv("VIDEO_STT","0") == "1"

def _is_video(msg: Message) -> bool:
    if msg.video:
        return True
    d = msg.document
    if not d: return False
    mt = (d.mime_type or "").lower()
    return mt.startswith("video/")

async def _download_video(event) -> Path | None:
    msg: Message = event.message
    VID_DIR.mkdir(parents=True, exist_ok=True)
    if _is_video(msg):
        # расширение определит Telethon сам; зададим базовое имя
        base = VID_DIR / f"{event.chat_id}_{msg.id}"
        path = await event.client.download_media(msg, file=base)
        return Path(path)
    return None

def setup(client):
    @client.on(events.NewMessage(func=lambda e: bool(e.message and _is_video(e.message))))
    async def handle_video(event):
        try:
            path = await _download_video(event)
            if not path:
                return
            if not has_video(path):
                await event.reply("⚠️ Файл не распознан как видео.")
                return

            # 1) Keyframes -> подписи к нескольким кадрам
            out_dir = FR_DIR / f"{event.chat_id}_{event.id}_video"
            if VIDEO_KEYFRAMES == "i":
                frames = extract_keyframes(path, out_dir, mode="i", limit=VIDEO_FRAMES)
            else:
                frames = extract_keyframes(path, out_dir, mode="scene", scene_th=VIDEO_SCENE_TH, limit=VIDEO_FRAMES)

            caps = []
            for f in frames[:min(len(frames), VIDEO_FRAMES)]:
                try:
                    c = caption_image(f)
                    t = (c.get("text") or "").strip()
                    if t:
                        caps.append("• " + t)
                except Exception:
                    pass

            # 2) (опц.) STT по аудиодорожке
            stt_block = ""
            if VIDEO_STT:
                try:
                    stt = transcribe(path)
                    txt = (stt.get("text") or "").strip()
                    if txt:
                        # укоротим до 800 символов
                        cut = (txt[:800] + "…") if len(txt) > 800 else txt
                        stt_block = "🎙️ STT:\n" + cut
                except Exception as e:
                    stt_block = f"⚠️ STT error: {e}"

            # 3) Ответ
            parts = []
            if caps:
                parts.append("🎞️ Кадры:\n" + "\n".join(caps[:6]))
            if stt_block:
                parts.append(stt_block)
            if parts:
                await event.reply("\n\n".join(parts))
        except Exception as e:
            await event.reply(f"⚠️ video handler error: {e}")
