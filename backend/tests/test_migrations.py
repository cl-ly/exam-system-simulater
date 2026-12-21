from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from app.db.session import build_engine, normalize_database_url

EXPECTED_TABLES = {
    "school",
    "candidate",
    "plan",
    "quota_allocation",
    "qualification",
    "volunteer",
    "run",
    "run_plan_state",
    "admission",
    "admission_log",
    "candidate_result",
    "transfer_log",
}


def test_alembic_upgrade_and_downgrade_tables(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'mig.db'}"
    backend_root = Path(__file__).resolve().parent.parent
    alembic_cfg = Config(str(backend_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_root / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "head")
    engine = build_engine(db_url)
    with engine.connect() as conn:
        tables = set(inspect(conn).get_table_names())
        assert EXPECTED_TABLES.issubset(tables)

        fk_on = conn.execute(text("PRAGMA foreign_keys")).scalar()
        journal = conn.execute(text("PRAGMA journal_mode")).scalar()
        assert fk_on == 1
        assert str(journal).lower() == "wal"

        rps_cols = {col["name"] for col in inspect(conn).get_columns("run_plan_state")}
        assert "transferred_out" in rps_cols
        assert "transferred_in" in rps_cols

        vol_cols = {col["name"] for col in inspect(conn).get_columns("volunteer")}
        assert "target_school_id" in vol_cols

        cand_cols = {col["name"] for col in inspect(conn).get_columns("candidate")}
        assert "junior_id" in cand_cols

    command.downgrade(alembic_cfg, "base")
    with engine.connect() as conn:
        remaining = set(inspect(conn).get_table_names()) - {"alembic_version"}
        assert remaining == set()
    engine.dispose()


def test_postgresql_url_normalization() -> None:
    assert (
        normalize_database_url("postgresql://u:p@localhost:5432/db")
        == "postgresql+psycopg://u:p@localhost:5432/db"
    )
    assert (
        normalize_database_url("postgres://u:p@localhost:5432/db")
        == "postgresql+psycopg://u:p@localhost:5432/db"
    )
    assert normalize_database_url("sqlite:///./data/test.db") == "sqlite:///./data/test.db"


def test_real_engine_empty_plan_smoke(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    db_url = f"sqlite:///{tmp_path / 'smoke.db'}"
    backend_root = Path(__file__).resolve().parent.parent
    alembic_cfg = Config(str(backend_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_root / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    settings = Settings(database_url=db_url, snapshot_dir=str(tmp_path / "snapshots"))
    app = create_app(settings)
    with TestClient(app) as c:
        j1 = c.post("/api/schools", json={"code": "J1", "name": "初中", "school_type": "JUNIOR"}).json()
        h1 = c.post(
            "/api/schools", json={"code": "H1", "name": "高中", "school_type": "HIGH", "unified_batch": 3}
        ).json()
        c.post("/api/plans", json={"year": 2026, "school_id": h1["id"], "batch": 3, "initial_quota": 2})
        c.post(
            "/api/candidates",
            json={"year": 2026, "exam_no": "E1", "name": "测试生", "junior_id": j1["id"], "total_score": 700, "tie_rank": 1},
        )
        run = c.post("/api/runs", json={"year": 2026, "mode": "FULL"})
        assert run.status_code == 201
        stats = c.get(f"/api/runs/{run.json()['id']}/stats").json()
        assert stats["by_plan"][0]["min_score"] is None
        assert stats["by_plan"][0]["last_admitted"] is None

