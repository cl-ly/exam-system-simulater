from fastapi import Request

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.services.engine_port import EngineRunner, resolve_engine_runner


def get_app_settings(request: Request) -> Settings:
    return getattr(request.app.state, "settings", None) or get_settings()


def get_engine_runner() -> EngineRunner:
    return resolve_engine_runner()


__all__ = ["get_db", "get_app_settings", "get_engine_runner"]
