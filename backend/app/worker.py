"""Standalone background maintenance and recovery worker entrypoint."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import time
from datetime import UTC, datetime

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.redis import check_redis_connection
from app.db.session import SessionLocal, check_database_connection
from app.jobs.runner import mark_interrupted_jobs_failed
from app.services.export_service import ExportService

logger = logging.getLogger("app.worker")
_STOP_REQUESTED = False


def _handle_signal(signum: int, _frame: object) -> None:
    global _STOP_REQUESTED
    logger.info("Worker received shutdown signal (%s).", signum)
    _STOP_REQUESTED = True


def run_maintenance_cycle(
    *,
    session_factory: sessionmaker[Session] | None = None,
    settings: Settings | None = None,
) -> dict[str, object]:
    """Run one idempotent maintenance cycle: recover jobs and purge expired exports."""
    cfg = settings or get_settings()
    factory = session_factory or SessionLocal
    recovered_jobs = 0
    cleaned_exports = 0

    with factory() as db:
        recovered_jobs = mark_interrupted_jobs_failed(db)
        cleaned_exports = ExportService(
            db,
            session_factory=factory,
            settings=cfg,
        ).cleanup_expired_exports()

    db_ok, db_detail = check_database_connection(settings=cfg)
    redis_status = check_redis_connection(cfg)
    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "recovered_jobs": recovered_jobs,
        "cleaned_exports": cleaned_exports,
        "database_ok": db_ok,
        "database_detail": db_detail,
        "redis": redis_status,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TakeNotes background maintenance worker.")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single recovery + expiration cleanup cycle and exit.",
    )
    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=300,
        help="Sleep interval between periodic cleanup cycles.",
    )
    args = parser.parse_args(argv)

    cfg = get_settings()
    configure_logging(cfg)
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    logger.info("Starting TakeNotes worker (env=%s)", cfg.APP_ENV)
    summary = run_maintenance_cycle(settings=cfg)
    logger.info("Worker maintenance cycle completed: %s", summary)

    if args.once:
        return 0 if summary["database_ok"] else 1

    interval = max(15, args.interval_seconds)
    while not _STOP_REQUESTED:
        for _ in range(interval):
            if _STOP_REQUESTED:
                break
            time.sleep(1)
        if _STOP_REQUESTED:
            break
        cycle = run_maintenance_cycle(settings=cfg)
        logger.info("Periodic cleanup cycle: %s", cycle)

    logger.info("Worker exited cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
