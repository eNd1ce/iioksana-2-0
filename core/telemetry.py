from __future__ import annotations
import time
from typing import Callable, Any
from prometheus_client import Counter, Histogram, start_http_server
from .config import settings
from .logging import get_logger

log = get_logger("telemetry")

# Счётчики и гистограммы
messages_total = Counter("iioksana_messages_total", "Incoming messages", ["kind"])
media_saved_total = Counter("iioksana_media_saved_total", "Saved media files", ["kind"])
jobs_total = Counter("iioksana_jobs_total", "Worker jobs executed", ["name", "status"])
handler_latency = Histogram("iioksana_handler_latency_seconds", "Handler execution time", ["name"])
stt_latency = Histogram("iioksana_stt_latency_seconds", "STT time")
ocr_latency = Histogram("iioksana_ocr_latency_seconds", "OCR time")
video_latency = Histogram("iioksana_video_latency_seconds", "Video processing time")

_started = False
def start_metrics_server() -> None:
    global _started
    if _started:
        return
    start_http_server(port=settings.METRICS_PORT, addr=settings.METRICS_ADDR)
    log.info("metrics_started", addr=settings.METRICS_ADDR, port=settings.METRICS_PORT)
    _started = True

def track_latency(metric: Histogram, label: str | None = None):
    """
    @track_latency(handler_latency, "voice")
    def fn(...): ...
    """
    def deco(fn: Callable[..., Any]):
        def wrap(*args, **kwargs):
            with (metric.labels(label) if label is not None else metric).time():
                return fn(*args, **kwargs)
        return wrap
    return deco
