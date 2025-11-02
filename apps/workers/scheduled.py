from __future__ import annotations
import os, asyncio
from domain.services.persona import refresh_all_personas
from persistence.pg import db

INTERVAL_SEC = int(os.getenv("SCHED_INTERVAL_SEC","3600"))

async def _tick():
    await refresh_all_personas(limit_per_chat=int(os.getenv("PERSONA_WINDOW","600")))

async def main():
    await db.ensure_pool()
    while True:
        try:
            await _tick()
        except Exception as e:
            print("scheduled error:", e)
        await asyncio.sleep(INTERVAL_SEC)

if __name__ == "__main__":
    asyncio.run(main())
