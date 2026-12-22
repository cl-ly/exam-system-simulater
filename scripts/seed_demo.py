from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = (ROOT / "backend") if (ROOT / "backend" / "app").is_dir() else ROOT
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.db.seed import DEFAULT_DATASET_PATH, seed_small_dataset
from app.db.session import init_db_engine


def _resolve_settings() -> Settings:
    env_file = BACKEND_DIR / ".env"
    cfg = Settings(_env_file=env_file if env_file.is_file() else None)
    if "DATABASE_URL" not in os.environ and cfg.is_sqlite and cfg.database_url.startswith("sqlite:///./"):
        rel = cfg.database_url.removeprefix("sqlite:///./")
        db_path = (BACKEND_DIR / rel).resolve()
        cfg = cfg.model_copy(update={"database_url": f"sqlite:///{db_path.as_posix()}"})
    if "SNAPSHOT_DIR" not in os.environ and cfg.snapshot_dir.startswith("./"):
        snap_path = (BACKEND_DIR / cfg.snapshot_dir.removeprefix("./")).resolve()
        cfg = cfg.model_copy(update={"snapshot_dir": str(snap_path)})
    return cfg


def run_seed() -> int:
    if not DEFAULT_DATASET_PATH.is_file():
        print(f"未找到基准数据集: {DEFAULT_DATASET_PATH}")
        return 0
    cfg = _resolve_settings()
    engine = init_db_engine(cfg)
    try:
        inserted = seed_small_dataset(engine, DEFAULT_DATASET_PATH)
        if inserted > 0:
            print(f"已写入默认 {inserted} 人演示集。")
        else:
            print("数据库已有学校数据，跳过默认演示数据写入。")
        return inserted
    finally:
        engine.dispose()


if __name__ == "__main__":
    run_seed()
