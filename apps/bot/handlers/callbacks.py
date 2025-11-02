from __future__ import annotations
import re
from pathlib import Path
from telethon import events
from telethon.tl.custom import Button
from apps.bot.middlewares.rate_limit import should_process
from core.telemetry import messages_total

def _stats(blob_dir: Path) -> dict:
    def c(glob): return len(list(blob_dir.glob(glob)))
    return {"images": c("img_chat*_*.*"), "gifs": c("gif_chat*_*.*"),
            "voices": c("voice_chat*_*.*"), "videos": c("video_chat*_*.*"), "docs": c("doc_chat*_*.*")}

def register(client, blob_dir: Path, **_):
    @client.on(events.CallbackQuery(data=re.compile(b"^stats:")))
    async def _stats_cb(event: events.CallbackQuery.Event):
        if not await should_process(event): return
        messages_total.labels("callback").inc()
        key = event.data.decode().split(":", 1)[1]
        st = _stats(blob_dir)
        if key == "all":
            text = (f"📊 Статистика (все):\nФото: {st['images']}\nГифы: {st['gifs']}\nГолоса: {st['voices']}\nВидео: {st['videos']}\nДокументы: {st['docs']}")
        else:
            names = {"images":"Фото","gifs":"Гифы","voices":"Голоса","videos":"Видео","docs":"Документы"}
            label = names.get(key, key); text = f"📊 {label}: {st.get(key,0)}"
        kb = [[Button.inline("Все", b"stats:all"), Button.inline("Фото", b"stats:images"), Button.inline("Видео", b"stats:videos")],
              [Button.inline("Голоса", b"stats:voices"), Button.inline("Гифы", b"stats:gifs"), Button.inline("Документы", b"stats:docs")]]
        try: await event.edit(text, buttons=kb)
        except Exception: await event.answer("Обновлено", alert=False)
