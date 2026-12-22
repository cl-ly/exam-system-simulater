"""独立桌面版启动入口：托管前端构建产物、自动建表并初始化 16 人演示集。"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

import uvicorn
from fastapi import HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.db.session import build_engine
from app.main import create_app
from app.models import (
    Base,
    Candidate,
    Plan,
    Qualification,
    QuotaAllocation,
    School,
    Volunteer,
)

CAT_MAP = {"SELF": "SELF_ENROLL", "QUOTA_POOL": "QUOTA", "UNIFIED": "UNIFIED"}
API_RESERVED_PREFIXES = ("api/", "docs", "redoc", "openapi.json")


def _runtime_paths() -> tuple[Path, Path]:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        bundle_dir = Path(getattr(sys, "_MEIPASS", exe_dir)).resolve()
    else:
        exe_dir = Path(__file__).resolve().parent.parent
        bundle_dir = exe_dir
    return exe_dir, bundle_dir


def _pick_port(preferred: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _init_and_seed(database_url: str, dataset_path: Path) -> None:
    engine = build_engine(database_url)
    try:
        Base.metadata.create_all(engine)
        if not dataset_path.exists():
            return
        factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        with factory() as db:
            if db.query(School).count() > 0:
                return
            data = json.loads(dataset_path.read_text(encoding="utf-8"))
            for s in data["schools"]:
                db.add(
                    School(
                        id=s["id"],
                        code=s["code"],
                        name=s["name"],
                        school_type=s["type"],
                        high_school_tier=("DEMONSTRATION" if s["unified_batch"] == 3 else "REGULAR")
                        if s["type"] == "HIGH"
                        else None,
                        unified_batch=s["unified_batch"],
                        self_recruit_flag=s["self_recruit_flag"],
                    )
                )
            db.flush()
            for c in data["candidates"]:
                db.add(
                    Candidate(
                        id=c["id"],
                        year=c["year"],
                        exam_no=c["exam_no"],
                        name=c["name"],
                        junior_id=c["junior_id"],
                        total_score=c["total_score"],
                        tie_rank=c["tie_seq"],
                    )
                )
            db.flush()
            for p in data["plans"]:
                db.add(
                    Plan(
                        id=p["id"],
                        year=p["year"],
                        school_id=p["school_id"],
                        batch=p["batch"],
                        category=CAT_MAP[p["category"]],
                        initial_quota=p["initial_quota"],
                        control_line=p["control_line"],
                    )
                )
            db.flush()
            for qa in data["quota_allocations"]:
                db.add(
                    QuotaAllocation(
                        id=qa["id"],
                        plan_id=qa["plan_id"],
                        school_id=qa["school_id"],
                        junior_id=qa["junior_id"],
                        initial_quota=qa["initial_quota"],
                    )
                )
            db.flush()
            for q in data["qualifications"]:
                db.add(
                    Qualification(
                        id=q["id"],
                        year=q["year"],
                        candidate_id=q["candidate_id"],
                        school_id=q["school_id"],
                        qualified=q["status"] == "PASS",
                        assess_rank=q["rank"],
                    )
                )
            db.flush()
            for v in data["volunteers"]:
                db.add(
                    Volunteer(
                        id=v["id"],
                        year=v["year"],
                        candidate_id=v["candidate_id"],
                        batch=v["batch"],
                        vol_order=v["seq"],
                        target_school_id=v["target_school_id"],
                    )
                )
            db.commit()
    finally:
        engine.dispose()


def _mount_frontend(app, dist_dir: Path) -> None:
    if not dist_dir.is_dir():
        return
    resolved_root = dist_dir.resolve()
    assets_dir = resolved_root / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")
    index_file = resolved_root / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path == "api" or any(full_path.startswith(p) for p in API_RESERVED_PREFIXES):
            raise HTTPException(status_code=404, detail="Not Found")
        if full_path:
            candidate = (resolved_root / full_path).resolve()
            try:
                candidate.relative_to(resolved_root)
            except ValueError:
                raise HTTPException(status_code=404, detail="Not Found") from None
            if candidate.is_file():
                return FileResponse(candidate)
        if index_file.is_file():
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail="Frontend build not found")


def _open_when_ready(url: str) -> None:
    health_url = f"{url}api/health"
    for _ in range(100):
        try:
            with urllib.request.urlopen(health_url, timeout=1) as resp:
                if resp.status == 200:
                    webbrowser.open(url)
                    return
        except Exception:
            time.sleep(0.1)


def main() -> None:
    parser = argparse.ArgumentParser(description="广州中考公办高中录取模拟系统")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    exe_dir, bundle_dir = _runtime_paths()
    data_dir = exe_dir / "data"
    snapshot_dir = exe_dir / "snapshots"
    data_dir.mkdir(parents=True, exist_ok=True)
    snapshot_dir.mkdir(parents=True, exist_ok=True)

    db_path = data_dir / "admission.db"
    database_url = f"sqlite:///{db_path.as_posix()}"

    dataset_path = bundle_dir / "small_dataset.json"
    if not dataset_path.exists():
        dataset_path = exe_dir / "backend" / "tests" / "golden" / "small_dataset.json"

    frontend_dist = bundle_dir / "frontend_dist"
    if not frontend_dist.exists():
        frontend_dist = exe_dir / "frontend" / "dist"

    _init_and_seed(database_url, dataset_path)

    port = _pick_port(args.port)
    origin = f"http://127.0.0.1:{port}"
    url = f"{origin}/"

    cfg = Settings(
        database_url=database_url,
        snapshot_dir=str(snapshot_dir),
        cors_origins=f"{origin},http://localhost:{port}",
    )
    app = create_app(cfg)
    _mount_frontend(app, frontend_dist)

    print("========================================")
    print("  广州中考公办高中录取模拟系统（独立版）")
    print(f"  访问地址: {url}")
    print(f"  接口文档: {origin}/docs")
    print(f"  数据目录: {data_dir}")
    print("  关闭此窗口或按 Ctrl+C 停止服务")
    print("========================================")

    if not args.no_browser:
        threading.Thread(target=_open_when_ready, args=(url,), daemon=True).start()

    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
