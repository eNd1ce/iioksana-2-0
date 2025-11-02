from __future__ import annotations
import os, subprocess, uuid, time
from pathlib import Path
from core.config import settings
from core.logging import get_logger
from core.telemetry import jobs_total, stt_latency, video_latency, ocr_latency
from persistence.pg import db
from domain.services.persona_auto import infer_persona_from_messages

log = get_logger("tasks")
DATA_ROOT = Path(settings.DATA_ROOT)
BLOB_DIR  = Path(settings.BLOB_DIR)
TMP_DIR   = DATA_ROOT / "tmp"; TMP_DIR.mkdir(parents=True, exist_ok=True)

def _ffmpeg(*args: str):
    subprocess.run(["ffmpeg","-y",*args], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def stt_transcribe(audio_path_str: str, lang: str = "ru") -> str:
    jobs_total.labels("stt_transcribe","started").inc()
    from faster_whisper import WhisperModel
    audio_path = Path(audio_path_str)
    wav_path = TMP_DIR / f"{uuid.uuid4().hex}.wav"
    _ffmpeg("-i", str(audio_path), "-ac", "1", "-ar", "16000", "-f", "wav", str(wav_path))
    model = WhisperModel(os.getenv("WHISPER_MODEL","medium"),
                         device=os.getenv("WHISPER_DEVICE","auto"),
                         compute_type="float16" if os.getenv("WHISPER_DEVICE","auto")!="cpu" else "int8")
    t0=time.perf_counter()
    segments, _ = model.transcribe(str(wav_path), language=lang, vad_filter=True)
    stt_latency.observe(time.perf_counter()-t0)
    text = " ".join(s.text.strip() for s in segments).strip()
    try: wav_path.unlink(missing_ok=True)
    except Exception: pass
    (audio_path.with_suffix(audio_path.suffix + ".txt")).write_text(text, encoding="utf-8")
    jobs_total.labels("stt_transcribe","done").inc()
    log.info("stt_done", path=str(audio_path), chars=len(text))
    return text

def ocr_image(image_path_str: str, lang: str = "eng") -> str:
    jobs_total.labels("ocr_image","started").inc()
    from PIL import Image; import pytesseract
    p = Path(image_path_str); img = Image.open(p)
    t0=time.perf_counter()
    txt = pytesseract.image_to_string(img, lang=os.getenv("TESS_LANG", lang)).strip()
    ocr_latency.observe(time.perf_counter()-t0)
    (p.with_suffix(p.suffix + ".txt")).write_text(txt, encoding="utf-8")
    jobs_total.labels("ocr_image","done").inc()
    log.info("ocr_done", path=str(p), chars=len(txt))
    return txt

def video_transcribe_and_frames(video_path_str: str, fps: float = 0.2, lang: str = "ru") -> dict:
    jobs_total.labels("video_process","started").inc()
    video_path = Path(video_path_str)
    wav_path = TMP_DIR / f"{uuid.uuid4().hex}.wav"
    _ffmpeg("-i", str(video_path), "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", str(wav_path))
    from faster_whisper import WhisperModel
    model = WhisperModel(os.getenv("WHISPER_MODEL","medium"),
                         device=os.getenv("WHISPER_DEVICE","auto"),
                         compute_type="float16" if os.getenv("WHISPER_DEVICE","auto")!="cpu" else "int8")
    t0=time.perf_counter()
    segments, _ = model.transcribe(str(wav_path), language=lang, vad_filter=True)
    video_latency.observe(time.perf_counter()-t0)
    text = " ".join(s.text.strip() for s in segments).strip()
    (video_path.with_suffix(video_path.suffix + ".txt")).write_text(text, encoding="utf-8")
    try: wav_path.unlink(missing_ok=True)
    except Exception: pass
    frames_dir = BLOB_DIR / f"video_frames_{video_path.stem}"
    frames_dir.mkdir(parents=True, exist_ok=True)
    _ffmpeg("-i", str(video_path), "-vf", f"fps={fps}", str(frames_dir/"frame_%05d.jpg"))
    n = len(list(frames_dir.glob("frame_*.jpg")))
    jobs_total.labels("video_process","done").inc()
    log.info("video_done", path=str(video_path), frames=n, chars=len(text))
    return {"transcript_len": len(text), "frames": n}

async def persona_refresh(chat_id: int | None = None, limit: int = 500) -> int:
    """
    Строит/обновляет персону чата(ов) из последних сообщений.
    Возвращает: число обработанных чатов.
    """
    await db.ensure_pool()
    chats = [chat_id] if chat_id else await db.all_chat_ids()
    processed = 0
    for cid in chats:
        rows = await db.recent_messages(chat_id=cid, limit=limit)
        if not rows: continue
        tone, style = infer_persona_from_messages(rows)
        await db.upsert_persona(chat_id=cid, tone=tone, style=style)
        log.info("persona_updated", chat_id=cid, tone=tone)
        processed += 1
    return processed
