# -*- coding: utf-8 -*-
"""大规模压测：2000 与 15 万考生的生成、哈希与落库耗时。

默认 pytest 不执行（耗时较长）；用 `pytest -m perf` 显式运行。
"""
from __future__ import annotations

import time

import pytest
from sqlalchemy.orm import Session

from app.data_io.generator import generate
from app.data_io.service import persist_generated

pytestmark = pytest.mark.perf


@pytest.mark.parametrize("scale,count", [("medium", 2000), ("large", 150_000)])
def test_generation_perf(scale: str, count: int) -> None:
    start = time.perf_counter()
    data = generate(scale, 2026, 2026)
    gen_time = time.perf_counter() - start

    assert data.summary()["candidates"] == count
    start = time.perf_counter()
    digest = data.data_hash()
    hash_time = time.perf_counter() - start
    assert len(digest) == 64
    print(f"\n[{scale}] 生成 {gen_time:.2f}s, 哈希 {hash_time:.2f}s, 考生 {count}")


@pytest.mark.parametrize("scale", ["medium"])
def test_persist_perf(db_session: Session, scale: str) -> None:
    data = generate(scale, 2026, 2026)
    start = time.perf_counter()
    persist_generated(db_session, data)
    elapsed = time.perf_counter() - start
    print(f"\n[{scale}] 批量入库 {elapsed:.2f}s, 考生 {data.summary()['candidates']}")
    assert elapsed > 0
