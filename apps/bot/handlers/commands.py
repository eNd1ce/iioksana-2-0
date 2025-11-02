from __future__ import annotations
import json
from pathlib import Path
from telethon import events, Button
from apps.bot.middlewares.rate_limit import should_process
from core.telemetry import messages_total

def _persona_store(data_root: Path) -> Path: return data_root / "persona.json"
def _load_persona(path: Path) -> dict:
    try: return json.loads(path.read_text(encoding="utf-8"))
    except Exception: return {}
def _save_persona(path: Path, obj: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
def _stats(blob_dir: Path) -> dict:
    def c(glob): return len(list(blob_dir.glob(glob)))
    return {"images": c("img_chat*_*.*"), "gifs": c("gif_chat*_*.*"),
            "voices": c("voice_chat*_*.*"), "videos": c("video_chat*_*.*"), "docs": c("doc_chat*_*.*")}

def register(client, blob_dir: Path, data_root: Path):
    persona_path = _persona_store(data_root)

    @client.on(events.NewMessage(pattern=r"^/start(?:@[\w_]+)?$", incoming=True))
    async def _start(event):
        if not await should_process(event): return
        messages_total.labels("command").inc()
        await event.reply("Привет! Я iioksana. Шли текст/фото/голос/видео/документы.\n/help — помощь.")

    @client.on(events.NewMessage(pattern=r"^/help(?:@[\w_]+)?$", incoming=True))
    async def _help(event):
        if not await should_process(event): return
        messages_total.labels("command").inc()
        await event.reply("/start\n/help\n/stats\n/persona <тон>\n/vqa <вопрос> (в ответ на фото)")

    @client.on(events.NewMessage(pattern=r"^/stats(?:@[\w_]+)?$", incoming=True))
    async def _stats_cmd(event):
        if not await should_process(event): return
        messages_total.labels("command").inc()
        st = _stats(blob_dir)
        text = (f"📊 Статистика:\nФото: {st['images']}\nГифы: {st['gifs']}\nГолоса: {st['voices']}\nВидео: {st['videos']}\nДокументы: {st['docs']}")
        kb = [[Button.inline("Все", b"stats:all"), Button.inline("Фото", b"stats:images"), Button.inline("Видео", b"stats:videos")],
              [Button.inline("Голоса", b"stats:voices"), Button.inline("Гифы", b"stats:gifs"), Button.inline("Документы", b"stats:docs")]]
        await event.reply(text, buttons=kb)

    @client.on(events.NewMessage(pattern=r"^/persona(?:@[\w_]+)?\s+(.+)$", incoming=True))
    async def _persona_set(event):
        if not await should_process(event): return
        messages_total.labels("command").inc()
        tone = (event.raw_text or "").split(" ", 1)[1].strip()
        store = _load_persona(persona_path); store[str(event.chat_id)] = {"tone": tone}; _save_persona(persona_path, store)
        await event.reply(f"🧠 Персона для чата {event.chat_id} установлена: {tone}")

    @client.on(events.NewMessage(pattern=r"^/persona(?:@[\w_]+)?$", incoming=True))
    async def _persona_show(event):
        if not await should_process(event): return
        messages_total.labels("command").inc()
        store = _load_persona(persona_path); tone = (store.get(str(event.chat_id)) or {}).get("tone","(не задан)")
        await event.reply(f"Текущая персона: {tone}")
