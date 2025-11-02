from __future__ import annotations
import os, sys
from pathlib import Path
from alembic import context
from sqlalchemy import create_engine, pool

# Читаем DATABASE_URL из .env (если запущено в контексте проекта)
PROJECT_ROOT = os.getenv("PROJECT_ROOT", "/mnt/d/iioksana")
env_path = Path(PROJECT_ROOT) / ".env"
if env_path.exists():
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.strip().startswith("#") or "=" not in line: continue
        k,v = line.split("=",1)
        os.environ.setdefault(k.strip(), v.strip())

config = context.config
url = os.getenv("DATABASE_URL") or config.get_main_option("sqlalchemy.url")
if url:
    config.set_main_option("sqlalchemy.url", url)

target_metadata = None  # мы используем ручные SQL-миграции (schema.sql)

def run_migrations_offline():
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online():
    connectable = create_engine(url, poolclass=pool.NullPool, future=True)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
