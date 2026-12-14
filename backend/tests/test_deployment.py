"""Phase 6: things a deployment relies on: pinned ML versions, artifact integrity, repeatable migrations."""

import hashlib
import json
import re
import shutil
from importlib.metadata import version
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text

from app.config import get_settings
from app.prestart import check_artifacts, migrate

from .conftest import BACKEND_DIR, TEST_DATABASE_URL

ARTIFACTS = Path(get_settings().ml_artifacts_dir)
needs_artifacts = pytest.mark.skipif(not (ARTIFACTS / "metadata.json").exists(), reason="no model artifacts")


def _pins(name: str) -> dict[str, str]:
    text_ = (BACKEND_DIR / name).read_text(encoding="utf-8")
    return {m[1].lower(): m[2] for m in re.finditer(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]*\])?==([^\s#]+)", text_, re.M)}


def test_requirements_are_exactly_pinned():
    for name in ("requirements.txt", "requirements-dev.txt", "requirements-ml.txt"):
        for line in (BACKEND_DIR / name).read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line and not line.startswith("-r"):
                assert "==" in line, f"{name}: not pinned: {line}"
    runtime, constraints = _pins("requirements.txt"), _pins("constraints.txt")
    for pkg, ver in runtime.items():
        assert constraints.get(pkg) == ver, f"{pkg} differs between requirements.txt and constraints.txt"


@needs_artifacts
def test_ml_pins_match_the_versions_the_models_were_trained_with():
    meta = json.loads((ARTIFACTS / "metadata.json").read_text(encoding="utf-8"))
    pins = _pins("requirements.txt")
    assert pins["scikit-learn"] == meta["sklearn"] == version("scikit-learn")
    assert pins["numpy"] == meta["numpy"] == version("numpy")
    assert _pins("requirements-ml.txt")["pandas"] == meta["pandas"]


@needs_artifacts
def test_artifacts_match_recorded_checksums(tmp_path):
    assert check_artifacts(ARTIFACTS)
    for f in ARTIFACTS.iterdir():
        shutil.copy(f, tmp_path / f.name)
    (tmp_path / "thresholds.json").write_text("{}", encoding="utf-8")
    assert not check_artifacts(tmp_path)  # a modified file is detected
    (tmp_path / "category.joblib").unlink()
    assert not check_artifacts(tmp_path)  # so is a missing one


def test_checksum_file_lists_every_model_file():
    listed = {line.split(maxsplit=1)[1].lstrip("*") for line in (ARTIFACTS / "SHA256SUMS").read_text().splitlines()}
    assert {"category.joblib", "priority.joblib", "sentiment.joblib", "metadata.json", "thresholds.json"} <= listed
    for line in (ARTIFACTS / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        assert len(digest) == 64 and hashlib.sha256((ARTIFACTS / name.lstrip("*")).read_bytes()).hexdigest() == digest


def _alembic_cfg() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    return cfg


def _current_revision() -> str | None:
    engine = create_engine(TEST_DATABASE_URL)
    with engine.connect() as conn:
        rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    engine.dispose()
    return rev


def test_migrations_roundtrip_and_match_models():
    cfg = _alembic_cfg()
    head = ScriptDirectory.from_config(cfg).get_current_head()
    command.downgrade(cfg, "base")
    engine = create_engine(TEST_DATABASE_URL)
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    engine.dispose()
    migrate(TEST_DATABASE_URL)  # the container entrypoint's path, under the advisory lock
    assert _current_revision() == head
    migrate(TEST_DATABASE_URL)  # running it again is a no-op
    assert _current_revision() == head
    command.check(cfg)  # raises if the SQLAlchemy models and the migrated schema disagree


# ---------- database settings from separate parts (Docker Compose) ----------
TRICKY_PASSWORD = "p@ss:w/rd%#?!"  # made-up value containing every URL-special character


@pytest.fixture
def no_database_url(monkeypatch):
    """conftest exports DATABASE_URL for the test database; these tests exercise the DB_* style instead."""
    monkeypatch.delenv("DATABASE_URL", raising=False)


def test_database_url_from_parts_escapes_special_characters(no_database_url):
    from sqlalchemy.engine import make_url

    from app.config import Settings

    s = Settings(db_host="db", db_user="csi", db_password=TRICKY_PASSWORD, db_name="csi")
    url = make_url(s.database_url)
    assert (url.host, url.port, url.username, url.password, url.database) == ("db", 5432, "csi", TRICKY_PASSWORD, "csi")
    assert url.drivername == "postgresql+psycopg"


def test_database_url_parts_are_validated(no_database_url):
    from pydantic import ValidationError

    from app.config import Settings

    with pytest.raises(ValidationError, match="not both"):
        Settings(database_url="postgresql+psycopg://u:p@h/d", db_host="db", db_user="u", db_password="p", db_name="d")
    with pytest.raises(ValidationError, match="DB_PASSWORD"):
        Settings(db_host="db", db_user="csi", db_name="csi")


def test_escaped_url_survives_alembic_config(no_database_url):
    from app.config import Settings

    url = Settings(db_host="db", db_user="csi", db_password=TRICKY_PASSWORD, db_name="csi").database_url
    cfg = Config()
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))  # what env.py and prestart do
    assert cfg.get_main_option("sqlalchemy.url") == url
