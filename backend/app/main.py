import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock

from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.db.session import build_engine
from app.services.exceptions import DomainError, DomainValidationError


def _ensure_schema(cfg: Settings) -> None:
    if cfg.database_url == "sqlite:///:memory:":
        return
    check_engine = build_engine(cfg.database_url)
    try:
        with check_engine.connect() as conn:
            if inspect(conn).has_table("run"):
                return
    finally:
        check_engine.dispose()

    backend_root = Path(__file__).resolve().parent.parent
    alembic_ini = backend_root / "alembic.ini"
    if not alembic_ini.is_file():
        return
    alembic_cfg = Config(str(alembic_ini))
    alembic_cfg.set_main_option("script_location", str(backend_root / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", cfg.database_url.replace("%", "%%"))
    command.upgrade(alembic_cfg, "head")


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        cfg.ensure_runtime_dirs()
        _ensure_schema(cfg)
        engine = build_engine(cfg.database_url, echo=cfg.sql_echo)
        _app.state.db_engine = engine
        _app.state.sessions = sessionmaker(engine, autoflush=False, expire_on_commit=False)
        _app.state.writer = Lock()
        _app.state.analysis_slots = asyncio.BoundedSemaphore(cfg.analysis_concurrency)
        _app.state.analysis_pending = 0
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        lifespan=lifespan,
    )
    app.state.settings = cfg

    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(DomainValidationError)
    async def handle_validation_error(_request: Request, exc: DomainValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "errors": [i.model_dump() for i in exc.issues],
            },
        )

    @app.exception_handler(DomainError)
    async def handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.code, "message": exc.message},
        )

    app.include_router(api_router, prefix=cfg.api_prefix)
    return app


app = create_app()
