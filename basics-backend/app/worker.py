"""Run the background job worker on its own:   python -m app.worker

Use this when the web server runs with BASICS_RUN_WORKER=0 (for example
several web processes behind one worker, or a host that pauses idle web
processes). Stops cleanly on Ctrl+C or SIGTERM."""

import logging
import signal
import threading

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

from app.core.config import get_settings
from app.core.db import get_db
from app.core.logging_setup import setup_logging
from app.services import jobs, register_jobs

logger = logging.getLogger("basics.worker")


def run_forever() -> None:
    settings = get_settings()
    setup_logging(settings.log_json)
    problems = settings.production_problems()
    if problems:
        for p in problems:
            logger.critical("UNSAFE SETTING: %s", p)
        raise SystemExit(1)

    db = get_db()
    register_jobs()
    jobs.requeue_expired(db)
    worker = jobs.Worker(db, threads=settings.worker_threads)
    worker.start()

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    logger.info("worker running; press Ctrl+C to stop")
    stop.wait()
    logger.info("stopping worker")
    worker.shutdown(timeout=30)
    db.close()


if __name__ == "__main__":
    run_forever()
