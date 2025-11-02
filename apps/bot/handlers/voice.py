from __future__ import annotations
import os, uuid, subprocess, time
from pathlib import Path
from telethon import events
from telethon.tl.types import Message
from apps.bot.middlewares.rate_limit import should_process
from core.telemetry import messages_total, media_saved_total, stt_latency
from core.events import publish, Event
from persistence.pg import db

USE_WORKERS = os.getenv("USE_WORKERS","1") == "1"
REDIS_URL = os.getenv("REDIS_URL","redis://127.0.0.1:6379/0")

_whisper_model = None
def _get_transcriber():
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        model_size = os.getenv("WHISPER_MODEL","medium")
        device = os.getenv("WHISPER_DEVICE","auto")
        _whisper_model = WhisperModel(model_size, device=device, compute_type="float16" if device!="cpu" else "int8")
    return _whisper_model

def _ffmpeg_convert_to_wav16k(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg","-y","-i",str(src),"-ac","1","-ar","16000","-f","wav",str(dst)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def _target_path(blob_dir: Path, chat_id: int, msg_id: int, ext: str) -> Path:
    return blob_dir / f"voice_chat{chat_id}_msg{msg_id}{ext}"

async def _transcribe(wav_path: Path) -> str:
    model = _get_transcriber()
    start = time.perf_counter()
    segments, _ = model.transcribe(str(wav_path), language="ru", vad_filter=True)
    stt_latency.observe(time.perf_counter()-start)
    return " ".join(s.text.strip() for s in segments).strip()

def register(client, blob_dir: Path, data_root: Path):
    temp_dir = data_root / "tmp"; temp_dir.mkdir(parents=True, exist_ok=True)

    @client.on(events.NewMessage(incoming=True))
    async def on_voice(event: events.NewMessage.Event):
        if not await should_process(event): return
        m: Message = event.message
        if not m: return
        is_voice = bool(getattr(m,"voice",None))
        is_audio = bool(getattr(m,"audio",None))
        is_doc_audio = bool(getattr(m,"document",None) and str(getattr(m.document,"mime_type","")).startswith("audio/"))
        if not (is_voice or is_audio or is_doc_audio): return

        messages_total.labels("voice").inc()
        ext = ".ogg" if is_voice else ".mp3"
        raw_path = _target_path(blob_dir, event.chat_id, m.id, ext)
        await m.download_media(file=raw_path)
        await db.update_message_media(chat_id=event.chat_id, msg_id=m.id, media_type="voice", media_path=str(raw_path))
        media_saved_total.labels("voice").inc()
        await publish("iioksana:media", Event(type="voice_saved", chat_id=event.chat_id, msg_id=m.id))

        if USE_WORKERS:
            from redis import Redis
            from rq import Queue
            q = Queue("iioksana", connection=Redis.from_url(REDIS_URL))
            job = q.enqueue("apps.workers.tasks.stt_transcribe", str(raw_path), job_timeout=900)
            await event.reply(f"🗣️ голос принято, задача в очереди:\n{job.id}")
            return

        # локальная обработка
        wav_path = temp_dir / f"{uuid.uuid4().hex}.wav"
        try:
            _ffmpeg_convert_to_wav16k(raw_path, wav_path)
            text = await _transcribe(wav_path)
        except Exception as e:
            await event.reply(f"⚠️ ошибка STT: {e}")
            return
        finally:
            try: wav_path.unlink(missing_ok=True)
            except Exception: pass

        (raw_path.with_suffix(raw_path.suffix + ".txt")).write_text(text or "", encoding="utf-8")
        await db.update_message_text(chat_id=event.chat_id, msg_id=m.id, stt_text=text)
        await event.reply(f"🗣️ распознал: {text[:3500]}" if text else "🗣️ не удалось распознать речь.")
