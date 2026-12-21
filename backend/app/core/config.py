from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "简化广州中考公办高中录取模拟系统 API"
    app_version: str = "0.1.0"
    api_prefix: str = "/api"

    database_url: str = "sqlite:///./data/admission.db"
    snapshot_dir: str = "./snapshots"
    sql_echo: bool = False
    analysis_concurrency: int = Field(default=2, ge=1, le=8)

    default_year: int = 2026
    max_total_score: int = 810
    default_control_line_l: int = 492
    default_g1: int = 712
    default_delta: int = 40

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def ensure_runtime_dirs(self) -> None:
        Path(self.snapshot_dir).mkdir(parents=True, exist_ok=True)
        if self.is_sqlite and self.database_url != "sqlite:///:memory:":
            raw_path = self.database_url.removeprefix("sqlite:///")
            if raw_path and raw_path != ":memory:":
                Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
