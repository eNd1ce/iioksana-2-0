import asyncio, os, sys, logging
from pathlib import Path
from telethon import TelegramClient, events
from telethon.sessions import StringSession
from apps.bot.handlers import auto_pilot  # register autopilot

ROOT = Path("/mnt/d/iioksana")
LOGS = ROOT / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(LOGS / "bot.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("iioksana.bot")

def read_env():
    d = {}
    p = ROOT / ".env"
    if p.exists():
        for ln in p.read_text(encoding="utf-8").splitlines():
            if "=" in ln and not ln.strip().startswith("#"):
                k, v = ln.split("=", 1)
                d[k] = v
    # приоритет переменных окружения
    for k in ("API_ID","API_HASH","TG_STRING_SESSION"):
        if os.getenv(k):
            d[k] = os.getenv(k)
    return d


# --- Safe bootstrap for Telethon client (idempotent) ---
try:
    client  # type: ignore[name-defined]
except NameError:
    import os
    from telethon import TelegramClient
    # Попробуем взять из ENV: TELEGRAM_API_ID/TELEGRAM_API_HASH (или API_ID/API_HASH)
    _api_id = os.getenv("TELEGRAM_API_ID") or os.getenv("API_ID")
    _api_hash = os.getenv("TELEGRAM_API_HASH") or os.getenv("API_HASH")
    if _api_id is None or _api_hash is None:
        raise RuntimeError("TELEGRAM_API_ID/TELEGRAM_API_HASH не заданы и client не создан ранее")
    api_id = int(_api_id)
    api_hash = _api_hash
    client = TelegramClient("session", api_id, api_hash)
# --- End bootstrap ---
async def main():
    await client.start()

    @client.on(events.NewMessage(pattern=r'^/ping$'))
    async def _(event):
        await event.reply("pong")

    # TODO: здесь подключатся все хендлеры из apps/bot/handlers/*
    # from apps.bot.handlers.text import setup_text_handlers
    # setup_text_handlers(client)

    log.info("Client is running. Press Ctrl+C to stop.")
    auto_pilot.register(client)
    await client.run_until_disconnected()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass


# ---- Minimal FastAPI app (added) ----
try:
    from fastapi import FastAPI
except Exception as e:
    raise RuntimeError("FastAPI не установлен: pip install fastapi uvicorn") from e

app = FastAPI()

@app.on_event("startup")
async def _startup():
    # Запускаем телеграм-клиент в фоне
    import asyncio
    asyncio.create_task(main())

@app.post("/bot/start")
async def bot_start():
    return {"ok": True}

@app.post("/worker/start")
async def worker_start():
    return {"ok": True}
# ---- End minimal app ----
