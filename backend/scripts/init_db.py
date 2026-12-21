#!/usr/bin/env python3
"""Initialize database schema via Alembic upgrade head."""

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    settings.ensure_runtime_dirs()

    backend_root = Path(__file__).resolve().parent.parent
    alembic_cfg = Config(str(backend_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_root / "alembic"))
    command.upgrade(alembic_cfg, "head")
    print(f"Database migrated to head: {settings.database_url}")


if __name__ == "__main__":
    main()
