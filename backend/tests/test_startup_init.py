import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.core.config import Settings
from app.db.seed import seed_small_dataset
from app.db.session import build_engine
from app.main import create_app


def test_create_app_auto_migrates_empty_sqlite_without_seeding(tmp_path: Path) -> None:
    db_file = tmp_path / "fresh.db"
    cfg = Settings(
        database_url=f"sqlite:///{db_file.as_posix()}",
        snapshot_dir=str(tmp_path / "snapshots"),
    )
    with TestClient(create_app(cfg)) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/runs").status_code == 200
        validate = client.post("/api/runs/validate", json={"year": 2026})
        assert validate.status_code == 200
        body = validate.json()
        assert body["valid"] is False
        assert any(err["code"] == "EMPTY_DATASET" for err in body["errors"])

    engine = build_engine(cfg.database_url)
    try:
        with engine.connect() as conn:
            tables = set(inspect(conn).get_table_names())
        assert "run" in tables
        assert "school" in tables
        assert "candidate_result" in tables
        assert "alembic_version" in tables
    finally:
        engine.dispose()


def test_seed_small_dataset_is_idempotent(tmp_path: Path) -> None:
    db_file = tmp_path / "seed.db"
    cfg = Settings(
        database_url=f"sqlite:///{db_file.as_posix()}",
        snapshot_dir=str(tmp_path / "snapshots"),
    )
    with TestClient(create_app(cfg)) as client:
        assert client.get("/api/health").status_code == 200

    engine = build_engine(cfg.database_url)
    try:
        assert seed_small_dataset(engine) == 16
        assert seed_small_dataset(engine) == 0
    finally:
        engine.dispose()

    with TestClient(create_app(cfg)) as client:
        assert client.get("/api/schools").json()["total"] == 6
        assert client.get("/api/candidates").json()["total"] == 16
        assert client.get("/api/plans").json()["total"] == 7
        run = client.post(
            "/api/runs",
            json={
                "year": 2026,
                "mode": "FULL",
                "rule_params": {"line_min": 492, "g1": 712, "g1_mode": "MANUAL", "delta": 40},
            },
        )
        assert run.status_code == 201
        stats = client.get(f"/api/stats/{run.json()['id']}").json()
        assert stats["overview"]["admitted_candidates"] == 11


def test_seed_demo_script_anchors_default_sqlite_to_backend(monkeypatch) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    script_path = repo_root / "scripts" / "seed_demo.py"
    spec = importlib.util.spec_from_file_location("seed_demo_mod", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SNAPSHOT_DIR", raising=False)
    cfg = mod._resolve_settings()
    expected_db = (repo_root / "backend" / "data" / "admission.db").resolve().as_posix()
    assert cfg.database_url == f"sqlite:///{expected_db}"

    monkeypatch.setenv("DATABASE_URL", "sqlite:///./custom.db")
    cfg_custom = mod._resolve_settings()
    assert cfg_custom.database_url == "sqlite:///./custom.db"
