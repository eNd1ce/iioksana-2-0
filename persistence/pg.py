from __future__ import annotations
import os, asyncio
from typing import Any, List, Optional
import asyncpg

# ENV:
# DATABASE_URL=postgresql://user:pass@host:5432/db
# DB_POOL_MIN=1
# DB_POOL_MAX=10

class _DB:
    def __init__(self):
        self.url = os.getenv("DATABASE_URL", "postgresql://localhost/postgres")
        self.pool: Optional[asyncpg.pool.Pool] = None
        self._lock = asyncio.Lock()

    async def ensure_pool(self):
        if self.pool:
            return
        async with self._lock:
            if self.pool:
                return
            min_size = int(os.getenv("DB_POOL_MIN", "1"))
            max_size = int(os.getenv("DB_POOL_MAX", "10"))
            self.pool = await asyncpg.create_pool(self.url, min_size=min_size, max_size=max_size)

    async def close(self):
        if self.pool:
            await self.pool.close()
            self.pool = None

    async def fetch(self, query: str, *args) -> List[asyncpg.Record]:
        await self.ensure_pool()
        assert self.pool
        async with self.pool.acquire() as con:
            return await con.fetch(query, *args)

    async def fetchrow(self, query: str, *args) -> Optional[asyncpg.Record]:
        await self.ensure_pool()
        assert self.pool
        async with self.pool.acquire() as con:
            return await con.fetchrow(query, *args)

    async def execute(self, query: str, *args) -> str:
        await self.ensure_pool()
        assert self.pool
        async with self.pool.acquire() as con:
            return await con.execute(query, *args)

    async def executemany(self, query: str, args_seq: List[tuple]) -> None:
        await self.ensure_pool()
        assert self.pool
        async with self.pool.acquire() as con:
            await con.executemany(query, args_seq)

    # Утилиты, которые у тебя уже зовутся из сервисов:
    async def all_chat_ids(self) -> List[int]:
        rows = await self.fetch("SELECT chat_id FROM chat ORDER BY chat_id")
        return [int(r["chat_id"]) for r in rows]

db = _DB()
