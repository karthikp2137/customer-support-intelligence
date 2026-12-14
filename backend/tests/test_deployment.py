"""Phase 6: things a deployment relies on: pinned ML versions, artifact integrity, repeatable migrations."""

import json
import re
from importlib.metadata import version
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text

from app.config import get_settings
from app.main import app
from app.ml.artifacts import (
    CHECKSUM_FILE,
    REQUIRED_FILES,
    SUPPORT_FILES,
    read_checksums,
    sha256_file,
    verify_artifacts,
)
from app.ml.predictor import load_models
from app.prestart import migrate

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


# ---------- model artifacts: optional, but strictly verified when supplied ----------
def _fake_artifacts(directory: Path, *, sums: bool = True) -> None:
    """Placeholder bytes (not real models) with a matching SHA256SUMS, for exercising verification only."""
    for name in REQUIRED_FILES:
        (directory / name).write_bytes(f"placeholder {name}".encode())
    if sums:
        lines = [f"{sha256_file(directory / f)} *{f}" for f in REQUIRED_FILES]
        (directory / CHECKSUM_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_no_model_binaries_is_a_supported_state(tmp_path):
    assert verify_artifacts(tmp_path).state == "not_supplied"  # empty directory
    for name in SUPPORT_FILES:  # the public release ships these, but no binaries
        (tmp_path / name).write_text("{}", encoding="utf-8")
    status = verify_artifacts(tmp_path)
    assert status.state == "not_supplied" and not status.usable and "unavailable" in status.detail
    predictor, status = load_models(tmp_path)
    assert predictor is None and status.state == "not_supplied"


def test_supplied_models_are_verified_strictly(tmp_path):
    _fake_artifacts(tmp_path)
    assert verify_artifacts(tmp_path).state == "verified"

    (tmp_path / "thresholds.json").write_bytes(b"tampered")
    status = verify_artifacts(tmp_path)
    assert status.state == "invalid" and "mismatch" in status.detail and "thresholds.json" in status.detail

    _fake_artifacts(tmp_path)
    (tmp_path / "priority.joblib").unlink()
    assert verify_artifacts(tmp_path).state == "invalid"  # incomplete set

    _fake_artifacts(tmp_path)
    (tmp_path / CHECKSUM_FILE).unlink()
    status = verify_artifacts(tmp_path)
    assert status.state == "invalid" and "unverified" in status.detail

    _fake_artifacts(tmp_path)
    lines = (tmp_path / CHECKSUM_FILE).read_text().splitlines()
    (tmp_path / CHECKSUM_FILE).write_text("\n".join(x for x in lines if "metrics.json" not in x) + "\n")
    assert verify_artifacts(tmp_path).state == "invalid"  # unlisted file


def test_verified_but_unloadable_models_do_not_crash_startup(tmp_path):
    _fake_artifacts(tmp_path)  # checksums match, but the bytes are not real pipelines
    predictor, status = load_models(tmp_path)
    assert predictor is None and status.state == "load_failed"


def test_api_runs_and_reports_ml_unavailable_without_models(client, customer, agent, tmp_path):
    original = app.state.predictor, app.state.ml_status
    app.state.predictor, app.state.ml_status = load_models(tmp_path)  # no models at all
    try:
        _, cust_h = customer
        _, agent_h = agent
        info = client.get("/api/v1/ml/info", headers=agent_h).json()
        assert info["models_loaded"] is False and info["status"] == "not_supplied" and "unavailable" in info["detail"]
        r = client.post("/api/v1/tickets", json={"subject": "Broken item", "description": "The item arrived broken."},
                        headers=cust_h)
        assert r.status_code == 201
        t = client.get(f"/api/v1/tickets/{r.json()['id']}", headers=agent_h).json()
        assert t["prediction_status"] == "unavailable"
        assert all(t[f] is None for f in ("predicted_category", "predicted_priority", "predicted_sentiment",
                                          "prediction_details", "suggested_response"))
        r = client.post("/api/v1/ml/predict", json={"subject": "x" * 5, "description": "y" * 20}, headers=agent_h)
        assert r.status_code == 503 and "unavailable" in r.json()["detail"]
        # core workflow without ML: manual review and resolution
        r = client.patch(f"/api/v1/tickets/{t['id']}", headers=agent_h,
                         json={"category": "Returns and Exchanges", "priority": "high", "status": "resolved"})
        assert r.status_code == 200 and r.json()["reviewed_at"] and r.json()["resolved_at"]
    finally:
        app.state.predictor, app.state.ml_status = original


def test_installed_artifacts_are_consistent():
    """Whatever this checkout has installed must be a supported state: no binaries, or verified ones."""
    assert verify_artifacts(ARTIFACTS).state in ("not_supplied", "verified")


def test_checksum_file_lists_every_required_file():
    sums = read_checksums(ARTIFACTS / CHECKSUM_FILE)
    assert set(REQUIRED_FILES) <= set(sums)
    for name, digest in sums.items():  # every listed file that is present must match
        if (ARTIFACTS / name).is_file():
            assert sha256_file(ARTIFACTS / name) == digest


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
