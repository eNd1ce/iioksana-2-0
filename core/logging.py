from __future__ import annotations
import logging, sys, time, json
from logging.handlers import RotatingFileHandler
from pathlib import Path
import structlog
from .config import settings

_LOGGED = False

def setup_logging() -> None:
    global _LOGGED
    if _LOGGED:
        return
    settings.ensure_dirs()
    log_dir = Path(settings.DATA_ROOT)/"logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir/"app.jsonl"

    logging.root.handlers.clear()
    logging.root.setLevel(getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO))

    fmt = logging.Formatter("%(message)s")
    fh = RotatingFileHandler(str(log_path), maxBytes=10*1024*1024, backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logging.root.addHandler(fh)
    logging.root.addHandler(ch)

    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(ensure_ascii=False)
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    _LOGGED = True

def get_logger(name: str = "iioksana"):
    if not _LOGGED:
        setup_logging()
    return structlog.get_logger(name)
