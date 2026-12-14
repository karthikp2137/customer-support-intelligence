"""Container entrypoint: wait for PostgreSQL, apply migrations, check model artifacts, then exec the server.

    python -m app.prestart uvicorn app.main:app --host 0.0.0.0 --port 8000

Migrations run under a PostgreSQL advisory lock, so several backend replicas starting together cannot apply
the same migration twice. `alembic upgrade head` is idempotent: an up-to-date database is left as it is.
"""

import logging
import os
import sys
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from app.config import BACKEND_DIR, get_settings
from app.ml.artifacts import ArtifactStatus, verify_artifacts

log = logging.getLogger("prestart")
MIGRATION_LOCK_ID = 7_302_114  # arbitrary, constant advisory-lock key for this app


def wait_for_database(url: str, timeout_s: float = 60.0) -> None:
    engine = create_engine(url, pool_pre_ping=True)
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            log.info("database is reachable")
            return
        except OperationalError as exc:
            if time.monotonic() > deadline:
                raise SystemExit(f"database not reachable after {timeout_s:.0f}s: {exc.orig}") from None
            log.info("waiting for database...")
            time.sleep(2)
        finally:
            engine.dispose()


def migrate(url: str) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))  # ConfigParser interpolation escape
    engine = create_engine(url)
    with engine.connect() as lock_conn:
        lock_conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": MIGRATION_LOCK_ID})
        try:
            command.upgrade(cfg, "head")
            log.info("migrations are at head")
        finally:
            lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": MIGRATION_LOCK_ID})
    engine.dispose()


def check_artifacts(directory: Path) -> ArtifactStatus:
    """Report the model-artifact state. Missing models are allowed (the API runs without ML); supplied models
    are loaded only if they match SHA256SUMS. The API applies the same check when it loads them."""
    status = verify_artifacts(directory)
    if status.state == "verified":
        log.info("model artifacts match SHA256SUMS")
    elif status.state == "not_supplied":
        log.warning("ML predictions unavailable: %s", status.detail)
    else:
        log.error("ML predictions unavailable: %s", status.detail)
    return status


def main(argv: list[str]) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    log.setLevel(logging.INFO)  # alembic.ini sets the root logger to WARN during migrations
    settings = get_settings()  # fails fast on unsafe production settings (see app.config)
    wait_for_database(settings.database_url)
    migrate(settings.database_url)
    check_artifacts(Path(settings.ml_artifacts_dir))
    if argv:
        sys.stdout.flush()
        os.execvp(argv[0], argv)


if __name__ == "__main__":
    main(sys.argv[1:])
