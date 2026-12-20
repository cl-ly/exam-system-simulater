# -*- coding: utf-8 -*-
"""data_io 功能测试：模板、导入逐行校验、生成、导出与倒挂分析。"""
from __future__ import annotations

import io

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.data_io.generator import generate


def _csv_bytes(header: str, lines: list[str]) -> bytes:
    return ("\ufeff" + header + "\r\n" + "\r\n".join(lines) + "\r\n").encode("utf-8")


def test_template_csv_and_xlsx(client: TestClient) -> None:
    res = client.get("/api/data/template/candidates", params={"format": "csv"})
    assert res.status_code == 200
    assert res.text.lstrip("\ufeff").strip() == "exam_no,name,junior_code,total_score,tie_seq"

    res = client.get("/api/data/template/quota-allocations", params={"format": "xlsx"})
    assert res.status_code == 200
    wb = load_workbook(io.BytesIO(res.content))
    assert [c.value for c in wb.active[1]] == ["school_code", "junior_code", "initial_quota"]

    bad = client.get("/api/data/template/not-a-table")
    assert bad.status_code == 400


def test_generate_small_is_deterministic() -> None:
    a = generate("small", 2026, 2026)
    b = generate("small", 2026, 2026)
    assert a.data_hash() == b.data_hash()
    assert a.summary()["candidates"] == 16
    assert a.summary()["schools"] == 6


def test_generate_scales_and_seed() -> None:
    medium = generate("medium", 2026, 42)
    assert medium.summary()["candidates"] == 2000
    assert medium.summary()["junior_schools"] == 50
    assert medium.summary()["high_schools"] == 20
    other = generate("medium", 2026, 43)
    assert medium.data_hash() != other.data_hash()
    assert generate("medium", 2026, 42).data_hash() == medium.data_hash()


def test_generate_endpoint_and_import_flow(client: TestClient) -> None:
    gen = client.post("/api/data/generate", json={"scale": "small", "seed": 2026})
    assert gen.status_code == 200
    body = gen.json()
    assert body["summary"]["candidates"] == 16
    assert body["persisted"] is True

    # 学校 J1/J2 已由生成器写入，导入考生使用 code 引用
    payload = _csv_bytes(
        "exam_no,name,junior_code,total_score,tie_seq",
        ["20269999,新增考生,J1,700,99"],
    )
    res = client.post(
        "/api/data/import",
        data={"entity": "candidates", "year": "2026"},
        files={"file": ("cand.csv", payload, "text/csv")},
    )
    assert res.status_code == 200, res.text
    assert res.json()["imported"] == 1


def test_import_reports_row_field_code_message(client: TestClient) -> None:
    client.post("/api/data/generate", json={"scale": "small", "seed": 2026})
    # 第3行（数据第2条）分数非法、第4行考号重复
    payload = _csv_bytes(
        "exam_no,name,junior_code,total_score,tie_seq",
        ["20269998,合法,J1,650,50", "20269997,非法分,J1,999,51", "20269998,重复,J1,640,52"],
    )
    res = client.post(
        "/api/data/import",
        data={"entity": "candidates", "year": "2026"},
        files={"file": ("cand.csv", payload, "text/csv")},
    )
    assert res.status_code == 422
    errors = res.json()["errors"]
    assert all({"row", "field", "code", "message"} <= set(e) for e in errors)
    codes = {e["code"] for e in errors}
    assert "INVALID_SCORE" in codes
    assert "DUPLICATE_CANDIDATE" in codes


def test_import_header_mismatch(client: TestClient) -> None:
    payload = _csv_bytes("wrong,header", ["a,b"])
    res = client.post(
        "/api/data/import",
        data={"entity": "candidates", "year": "2026"},
        files={"file": ("x.csv", payload, "text/csv")},
    )
    assert res.status_code == 422
    assert res.json()["errors"][0]["code"] == "INVALID_HEADER"


def test_import_demo_dirty_sample(client: TestClient) -> None:
    res = client.post(
        "/api/data/import",
        data={"entity": "candidates", "year": "2026", "demo_dirty": "true"},
    )
    assert res.status_code == 422
    errors = res.json()["errors"]
    assert len(errors) >= 3
    assert {e["code"] for e in errors} >= {"INVALID_SCORE", "DUPLICATE_TIE_RANK"}


def test_export_and_inversion(client: TestClient) -> None:
    client.post("/api/data/generate", json={"scale": "small", "seed": 2026})
    run = client.post("/api/runs", json={"mode": "FULL", "target_batch": 4}).json()

    res = client.get(f"/api/export/{run['id']}", params={"format": "xlsx"})
    assert res.status_code == 200
    wb = load_workbook(io.BytesIO(res.content))
    assert set(["录取名单", "计划完成表", "结转流水", "统计汇总"]).issubset(set(wb.sheetnames))

    csv_res = client.get(f"/api/export/{run['id']}", params={"format": "csv"})
    assert csv_res.status_code == 200
    assert "# 录取名单" in csv_res.text

    inv = client.get(f"/api/data/inversion/{run['id']}")
    assert inv.status_code == 200
    assert inv.json()["run_id"] == run["id"]
