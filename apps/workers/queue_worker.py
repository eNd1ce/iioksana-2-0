from __future__ import annotations
import os, sys, signal
from redis import Redis
from rq import Queue, Worker, Connection
from core.config import settings
from core.logging import setup_logging, get_logger
from core.telemetry import start_metrics_server

def main():
    setup_logging(); start_metrics_server()
    log = get_logger("worker")

    redis_url = settings.REDIS_URL
    queue_names = [x.strip() for x in (settings.QUEUE_NAMES or "").split(",") if x.strip()] or ["iioksana","default"]
    worker_name = settings.WORKER_NAME
    burst = settings.RQ_BURST

    try:
        conn = Redis.from_url(redis_url); conn.ping()
    except Exception as e:
        log.error("redis_connect_error", url=redis_url, err=str(e)); sys.exit(2)

    queues = [Queue(name, connection=conn) for name in queue_names]
    log.info("worker_start", name=worker_name, redis=redis_url, queues=queue_names, burst=burst)

    def _stop(signum, _):
        log.info("worker_signal", sig=signum); raise SystemExit(0)
    signal.signal(signal.SIGINT, _stop); signal.signal(signal.SIGTERM, _stop)

    with Connection(conn):
        Worker(queues, name=worker_name).work(burst=burst, with_scheduler=True)

if __name__ == "__main__":
    main()
