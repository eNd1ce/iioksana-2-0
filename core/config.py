from __future__ import annotations
import os
from pathlib import Path
from typing import Dict, List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator, ValidationError


def _on_d(p: str) -> bool:
    return str(p).startswith("/mnt/d/")

class Settings(BaseSettings):
    # Корневые пути
    PROJECT_ROOT: str = "/mnt/d/iioksana"
    DATA_ROOT: str = "/mnt/d/iioksana-data"
    SESSION_PATH: str = "/mnt/d/iioksana-data/sessions/bot.session"
    BLOB_DIR: str = "/mnt/d/iioksana-data/blobs"
    LLAMA_MODEL_PATH: str = "/mnt/d/iioksana-data/models/llama-3.1-8b-instruct-q4_k_m.gguf"

    # Telegram
    API_ID: int = 0
    API_HASH: str = ""
    TG_BOT_TOKEN: str = ""

    # ASR / OCR / и т.п.
    WHISPER_MODEL: str = "medium"
    WHISPER_DEVICE: str = "auto"
    TESS_LANG: str = "rus+ukr+eng"

    # Workers / Redis / Scheduler
    USE_WORKERS: bool = True
    REDIS_URL: str = "redis://127.0.0.1:6379/0"
    QUEUE_NAMES: str = "iioksana,default"
    WORKER_NAME: str = "iioksana-worker"
    RQ_BURST: bool = False
    SCHED_TZ: str = "Europe/Kyiv"
    SCHED_QUEUE: str = "iioksana"

    # Логи/метрики
    LOG_LEVEL: str = "INFO"
    METRICS_ADDR: str = "127.0.0.1"
    METRICS_PORT: int = 9108

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("PROJECT_ROOT","DATA_ROOT","SESSION_PATH","BLOB_DIR","LLAMA_MODEL_PATH")
    @classmethod
    def _must_be_on_drive_d(cls, v: str) -> str:
        if v and not _on_d(v):
            raise ValueError(f"path must be on /mnt/d: {v}")
        return v

    def ensure_dirs(self) -> None:
        pr = Path(self.PROJECT_ROOT); pr.mkdir(parents=True, exist_ok=True)
        dr = Path(self.DATA_ROOT); dr.mkdir(parents=True, exist_ok=True)
        Path(self.BLOB_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.SESSION_PATH).parent.mkdir(parents=True, exist_ok=True)
        # кэши
        for p in ["pip","transformers","torch","hf","xdg"]:
            (Path(self.DATA_ROOT)/"cache"/p).mkdir(parents=True, exist_ok=True)
        (Path(self.DATA_ROOT)/"logs").mkdir(parents=True, exist_ok=True)
        (Path(self.DATA_ROOT)/"tmp").mkdir(parents=True, exist_ok=True)

    def cache_env(self) -> Dict[str,str]:
        base = str(Path(self.DATA_ROOT)/"cache")
        return {
            "XDG_CACHE_HOME":      f"{base}/xdg",
            "PIP_CACHE_DIR":       f"{base}/pip",
            "TRANSFORMERS_CACHE":  f"{base}/transformers",
            "TORCH_HOME":          f"{base}/torch",
            "HF_HOME":             f"{base}/hf",
        }

    def as_env(self) -> Dict[str,str]:
        """Удобно, если надо прокинуть в подпроцесс."""
        d = {k:str(getattr(self,k)) for k in self.model_fields}
        d.update(self.cache_env())
        return d

# Экспорт готового синглтона
try:
    settings = Settings()  # читает из .env + ENV
except ValidationError as e:
    # если кто-то запускает без GUI и переменные невалидны — не падаем молча
    raise RuntimeError(f"settings validation failed: {e}") from e
