"""data_io 功能测试：模板、导入逐行校验、回滚、生成与导出。"""
from __future__ import annotations

import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from app.data_io.fields import TEMPLATE_COLUMNS
from app.data_io.generator import generate


def _csv_bytes(header: str, lines: list[str]) -> bytes:
    return ("\ufeff" + header + "\r\n" + "\r\n".join(lines) + "\r\n").encode("utf-8")


def _xlsx_bytes(headers: list[str], rows: list[list[object]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_all_six_templates_csv_and_xlsx(client: TestClient) -> None:
    for entity, columns in TEMPLATE_COLUMNS.items():
        csv_res = client.get(f"/api/data/template/{entity}", params={"format": "csv"})
        assert csv_res.status_code == 200, entity
        assert csv_res.text.lstrip("\ufeff").strip() == ",".join(columns), entity

        xlsx_res = client.get(f"/api/data/template/{entity}", params={"format": "xlsx"})
        assert xlsx_res.status_code == 200, entity
        wb = load_workbook(io.BytesIO(xlsx_res.content))
        assert [c.value for c in wb.active[1]] == list(columns), entity

    assert client.get("/api/data/template/quota-allocations", params={"format": "csv"}).status_code == 200
    assert client.get("/api/data/template/not-a-table").status_code == 400
    assert client.get("/api/data/template/candidates", params={"format": "pdf"}).status_code == 400


def test_generate_small_matches_golden_dataset() -> None:
    golden_path = Path(__file__).resolve().parent / "golden" / "small_dataset.json"
    golden = json.loads(golden_path.read_text(encoding="utf-8"))
    gen = generate("small", 2026, 2026)
    cat_map = {"SELF": "SELF_ENROLL", "QUOTA_POOL": "QUOTA", "UNIFIED": "UNIFIED"}

    assert gen.data_hash() == generate("small", 2026, 999).data_hash()
    assert sum(p["initial_quota"] for p in gen.plans) == 12
    assert [(s["id"], s["code"], s["name"], s["school_type"], s["unified_batch"], s["self_recruit_flag"]) for s in gen.schools] == [
        (s["id"], s["code"], s["name"], s["type"], s["unified_batch"], s["self_recruit_flag"])
        for s in golden["schools"]
    ]
    assert [(c["id"], c["exam_no"], c["name"], c["junior_id"], c["total_score"], c["tie_rank"]) for c in gen.candidates] == [
        (c["id"], c["exam_no"], c["name"], c["junior_id"], c["total_score"], c["tie_seq"])
        for c in golden["candidates"]
    ]
    assert [(p["id"], p["school_id"], p["batch"], p["category"], p["initial_quota"], p["control_line"]) for p in gen.plans] == [
        (p["id"], p["school_id"], p["batch"], cat_map[p["category"]], p["initial_quota"], p["control_line"])
        for p in golden["plans"]
    ]
    assert [(a["id"], a["plan_id"], a["school_id"], a["junior_id"], a["initial_quota"]) for a in gen.quota_allocations] == [
        (a["id"], a["plan_id"], a["school_id"], a["junior_id"], a["initial_quota"])
        for a in golden["quota_allocations"]
    ]
    assert [(q["id"], q["candidate_id"], q["school_id"], q["qualified"], q["assess_rank"]) for q in gen.qualifications] == [
        (q["id"], q["candidate_id"], q["school_id"], q["status"] == "PASS", q["rank"])
        for q in golden["qualifications"]
    ]
    assert [(v["id"], v["candidate_id"], v["batch"], v["vol_order"], v["target_school_id"]) for v in gen.volunteers] == [
        (v["id"], v["candidate_id"], v["batch"], v["seq"], v["target_school_id"])
        for v in golden["volunteers"]
    ]


def test_generate_scales_and_seat_ratios() -> None:
    medium = generate("medium", 2026, 42)
    assert medium.summary()["candidates"] == 2000
    assert medium.summary()["junior_schools"] == 50
    assert medium.summary()["high_schools"] == 20
    assert 1800 <= sum(p["initial_quota"] for p in medium.plans) <= 2000
    assert len({a["junior_id"] for a in medium.quota_allocations}) == 50
    assert medium.data_hash() != generate("medium", 2026, 43).data_hash()
    assert medium.data_hash() == generate("medium", 2026, 42).data_hash()


def test_import_enums_flags_and_xlsx_float(client: TestClient) -> None:
    bad_schools = _csv_bytes(
        "code,name,type,unified_batch,self_recruit_flag",
        ["X1,非法类型,BAD,,false", "X2,非法批次,HIGH,9,maybe"],
    )
    res = client.post(
        "/api/data/import",
        data={"entity": "schools", "year": "2026"},
        files={"file": ("schools.csv", bad_schools, "text/csv")},
    )
    assert res.status_code == 422
    codes = {e["code"] for e in res.json()["errors"]}
    assert {"INVALID_SCHOOL_TYPE", "INVALID_SCHOOL", "INVALID_FLAG"} <= codes

    client.post("/api/data/generate", json={"scale": "small", "seed": 2026})
    ok_xlsx = _xlsx_bytes(
        ["exam_no", "name", "junior_code", "total_score", "tie_seq"],
        [["20269001", "浮点分考生", "J1", 710.0, 99.0]],
    )
    r_ok = client.post(
        "/api/data/import",
        data={"entity": "candidates", "year": "2026"},
        files={"file": ("c.xlsx", ok_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["imported"] == 1

    bad_xlsx = _xlsx_bytes(
        ["exam_no", "name", "junior_code", "total_score", "tie_seq"],
        [["20269002", "小数分", "J1", 710.5, 100]],
    )
    r_bad = client.post(
        "/api/data/import",
        data={"entity": "candidates", "year": "2026"},
        files={"file": ("bad.xlsx", bad_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_bad.status_code == 422
    assert r_bad.json()["errors"][0]["code"] == "INVALID_NUMBER"


def test_import_rollback_and_negative_score(client: TestClient) -> None:
    client.post("/api/data/generate", json={"scale": "small", "seed": 2026})
    before = client.get("/api/candidates", params={"page_size": 100}).json()["total"]
    assert before == 16

    payload = _csv_bytes(
        "exam_no,name,junior_code,total_score,tie_seq",
        [
            "20269998,合法行,J1,650,50",
            "20269997,超分,J1,999,51",
            "20269996,负分,J1,-5,52",
            "20269998,重复号,J1,640,53",
        ],
    )
    res = client.post(
        "/api/data/import",
        data={"entity": "candidates", "year": "2026"},
        files={"file": ("cand.csv", payload, "text/csv")},
    )
    assert res.status_code == 422
    errors = res.json()["errors"]
    assert all({"row", "field", "code", "message"} <= set(e) for e in errors)
    assert {"INVALID_SCORE", "DUPLICATE_CANDIDATE"} <= {e["code"] for e in errors}
    assert client.get("/api/candidates", params={"page_size": 100}).json()["total"] == before


def test_import_cross_table_rules_and_error_handling(client: TestClient) -> None:
    client.post("/api/data/generate", json={"scale": "small", "seed": 2026})

    bad_quota = _csv_bytes("school_code,junior_code,initial_quota", ["H1,J1,5"])
    r_q = client.post(
        "/api/data/import",
        data={"entity": "quota_allocations", "year": "2026"},
        files={"file": ("qa.csv", bad_quota, "text/csv")},
    )
    assert r_q.status_code == 422
    assert {"DUPLICATE_QUOTA_ALLOCATION", "QUOTA_EXCEEDS_POOL"} <= {e["code"] for e in r_q.json()["errors"]}

    bad_qual = _csv_bytes("exam_no,school_code,status,rank", ["20260003,H2,BAD,1", "20260004,H2,PASS,1"])
    r_ql = client.post(
        "/api/data/import",
        data={"entity": "qualifications", "year": "2026"},
        files={"file": ("q.csv", bad_qual, "text/csv")},
    )
    assert r_ql.status_code == 422
    assert {"INVALID_STATUS", "INVALID_QUALIFICATION"} <= {e["code"] for e in r_ql.json()["errors"]}

    bad_dup_qual = _csv_bytes("exam_no,school_code,status,rank", ["20260003,H1,PASS,1"])
    r_qd = client.post(
        "/api/data/import",
        data={"entity": "qualifications", "year": "2026"},
        files={"file": ("qd.csv", bad_dup_qual, "text/csv")},
    )
    assert r_qd.status_code == 422
    assert "DUPLICATE_ASSESS_RANK" in {e["code"] for e in r_qd.json()["errors"]}

    bad_vol = _csv_bytes("exam_no,batch,seq,target_school_code", ["20260016,3,2,H1"])
    r_v = client.post(
        "/api/data/import",
        data={"entity": "volunteers", "year": "2026"},
        files={"file": ("v.csv", bad_vol, "text/csv")},
    )
    assert r_v.status_code == 422
    assert r_v.json()["errors"][0]["code"] == "VOLUNTEER_ORDER_GAP"

    bad_plan = _csv_bytes("school_code,batch,category,initial_quota,control_line", ["H3,1,SELF_ENROLL,2,492"])
    r_p = client.post(
        "/api/data/import",
        data={"entity": "plans", "year": "2026"},
        files={"file": ("p.csv", bad_plan, "text/csv")},
    )
    assert r_p.status_code == 422
    assert r_p.json()["errors"][0]["code"] == "INVALID_PLAN_COMBINATION"

    gbk_res = client.post(
        "/api/data/import",
        data={"entity": "candidates", "year": "2026"},
        files={"file": ("gbk.csv", "考号,姓名".encode("gbk"), "text/csv")},
    )
    assert gbk_res.status_code == 422
    assert gbk_res.json()["errors"][0]["code"] == "INVALID_ENCODING"

    bad_ext = client.post(
        "/api/data/import",
        data={"entity": "candidates", "year": "2026"},
        files={"file": ("bad.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 422
    assert bad_ext.json()["errors"][0]["code"] == "INVALID_FORMAT"

    bad_ent = client.post(
        "/api/data/import",
        data={"entity": "unknown", "year": "2026"},
        files={"file": ("x.csv", b"a\n1", "text/csv")},
    )
    assert bad_ent.status_code == 422


def test_import_demo_dirty_runs_real_validator(client: TestClient) -> None:
    client.post("/api/data/generate", json={"scale": "small", "seed": 2026})
    res = client.post(
        "/api/data/import",
        data={"entity": "candidates", "year": "2026", "demo_dirty": "true"},
    )
    assert res.status_code == 422
    codes = {e["code"] for e in res.json()["errors"]}
    assert {"INVALID_SCORE", "INVALID_SCHOOL_CODE", "DUPLICATE_CANDIDATE", "DUPLICATE_TIE_RANK"} <= codes


def test_export_and_persist_conflict_after_run(client: TestClient) -> None:
    gen = client.post("/api/data/generate", json={"scale": "small", "seed": 2026})
    assert gen.status_code == 200
    assert gen.json()["summary"]["candidates"] == 16

    run_res = client.post("/api/runs", json={"mode": "FULL", "target_batch": 4})
    assert run_res.status_code == 201
    run = run_res.json()
    assert run["invariants"] and all(run["invariants"].values())

    stats = client.get(f"/api/stats/{run['id']}").json()
    assert stats["overview"]["total_initial_quota"] == 12
    assert stats["overview"]["admitted_candidates"] == 11

    conflict = client.post("/api/data/generate", json={"scale": "small", "seed": 2026, "persist": True})
    assert conflict.status_code == 409

    preview = client.post("/api/data/generate", json={"scale": "small", "seed": 2026, "persist": False})
    assert preview.status_code == 200
    assert preview.json()["persisted"] is False

    res = client.get(f"/api/export/{run['id']}", params={"format": "xlsx"})
    assert res.status_code == 200
    wb = load_workbook(io.BytesIO(res.content))
    assert {"录取名单", "计划完成表", "结转流水", "统计汇总"} <= set(wb.sheetnames)

    csv_res = client.get(f"/api/export/{run['id']}", params={"format": "csv"})
    assert csv_res.status_code == 200
    assert "# 录取名单" in csv_res.text

    assert client.get("/api/export/999999", params={"format": "csv"}).status_code == 404
    assert client.get(f"/api/export/{run['id']}", params={"format": "pdf"}).status_code == 400

    inv = client.get(f"/api/data/inversion/{run['id']}")
    assert inv.status_code == 200
    body = inv.json()
    assert body["run_id"] == run["id"]
    assert body["total_pairs"] == 2
    assert body["inverted_count"] == 1
    assert body["items"][0]["school_code"] == "H4"
    assert body["items"][0]["gap"] == 40
    assert client.get("/api/data/inversion/999999").status_code == 404


def test_demo_dataset_importable_in_order(client: TestClient) -> None:
    root = Path(__file__).resolve().parents[2] / "data" / "demo" / "small"
    order = ["schools", "candidates", "plans", "quota_allocations", "qualifications", "volunteers"]
    for entity in order:
        content = (root / f"{entity}.csv").read_bytes()
        res = client.post(
            "/api/data/import",
            data={"entity": entity, "year": "2026"},
            files={"file": (f"{entity}.csv", content, "text/csv")},
        )
        assert res.status_code == 200, f"{entity}: {res.text}"
    run = client.post("/api/runs", json={"mode": "FULL", "target_batch": 4})
    assert run.status_code == 201
    stats = client.get(f"/api/stats/{run.json()['id']}").json()
    assert stats["overview"]["total_initial_quota"] == 12
    assert stats["overview"]["admitted_candidates"] == 11


def test_dirty_demo_csv_rejected(client: TestClient) -> None:
    client.post("/api/data/generate", json={"scale": "small", "seed": 2026})
    dirty = Path(__file__).resolve().parents[2] / "data" / "demo" / "dirty" / "candidates_dirty.csv"
    res = client.post(
        "/api/data/import",
        data={"entity": "candidates", "year": "2026"},
        files={"file": ("candidates_dirty.csv", dirty.read_bytes(), "text/csv")},
    )
    assert res.status_code == 422
    codes = {e["code"] for e in res.json()["errors"]}
    assert {"INVALID_SCORE", "INVALID_SCHOOL_CODE", "DUPLICATE_CANDIDATE", "DUPLICATE_TIE_RANK"} <= codes


def test_unrelated_volunteer_gap_does_not_block_import() -> None:
    from app.data_io.importer import ROW
    from app.data_io.validators import validate_rows

    ds = {
        "plans": [{"school_id": 3, "batch": 3}],
        "volunteers": [{"candidate_id": 1, "batch": 3, "vol_order": 2, "target_school_id": 3}],
    }
    imported = [{ROW: 2, "candidate_id": 2, "batch": 3, "vol_order": 1, "target_school_id": 3}]
    assert validate_rows("volunteers", imported, ds) == []


def test_generate_large_seat_ratio_and_junior_coverage() -> None:
    large = generate("large", 2026, 2026)
    assert large.summary()["candidates"] == 150_000
    assert large.summary()["junior_schools"] == 500
    assert large.summary()["high_schools"] == 150
    total_quota = sum(p["initial_quota"] for p in large.plans)
    assert 140_000 <= total_quota <= 150_000
    assert len({a["junior_id"] for a in large.quota_allocations}) == 500
    assert len(large.candidates[0]["exam_no"]) == 10
    assert len(large.candidates[-1]["exam_no"]) == 10


def test_generate_population_distribution_is_realistic() -> None:
    """中规模生成应呈现近似正态分数分布与分层滑档，而非均匀满分。"""
    from app.engine.runner import run_full

    medium = generate("medium", 2026, 2026)
    cat_map = {"SELF_ENROLL": "SELF", "QUOTA": "QUOTA_POOL", "UNIFIED": "UNIFIED"}
    snap = {
        "schools": [
            {
                "id": s["id"], "code": s["code"], "name": s["name"],
                "type": s["school_type"], "unified_batch": s["unified_batch"],
                "self_recruit_flag": s["self_recruit_flag"],
            }
            for s in medium.schools
        ],
        "candidates": [
            {
                "id": c["id"], "year": c["year"], "exam_no": c["exam_no"],
                "name": c["name"], "junior_id": c["junior_id"],
                "total_score": c["total_score"], "tie_seq": c["tie_rank"],
            }
            for c in medium.candidates
        ],
        "plans": [
            {
                "id": p["id"], "year": p["year"], "school_id": p["school_id"],
                "batch": p["batch"], "category": cat_map[p["category"]],
                "initial_quota": p["initial_quota"], "control_line": p["control_line"],
            }
            for p in medium.plans
        ],
        "quota_allocations": [
            {
                "id": a["id"], "year": medium.year, "plan_id": a["plan_id"],
                "school_id": a["school_id"], "junior_id": a["junior_id"],
                "initial_quota": a["initial_quota"],
            }
            for a in medium.quota_allocations
        ],
        "qualifications": [
            {
                "id": q["id"], "year": q["year"], "candidate_id": q["candidate_id"],
                "school_id": q["school_id"], "status": "PASS" if q["qualified"] else "FAIL",
                "rank": q["assess_rank"],
            }
            for q in medium.qualifications
        ],
        "volunteers": [
            {
                "id": v["id"], "year": v["year"], "candidate_id": v["candidate_id"],
                "batch": v["batch"], "seq": v["vol_order"],
                "target_school_id": v["target_school_id"],
            }
            for v in medium.volunteers
        ],
    }
    res = run_full(snap, {"line_min": 492, "line_g1": 712, "line_delta": 40, "control_line_op": ">=", "g1_mode": "MANUAL"})
    assert all(res["invariants"].values())

    adm_ids = {a["candidate_id"] for a in res["admissions"]}
    total_n = len(medium.candidates)
    g1_cnt = sum(1 for c in medium.candidates if c["total_score"] >= 712)
    mid_cnt = sum(1 for c in medium.candidates if 552 <= c["total_score"] <= 631)
    low_cnt = sum(1 for c in medium.candidates if c["total_score"] < 492)
    assert 0.05 <= g1_cnt / total_n <= 0.15
    assert mid_cnt > g1_cnt * 2
    assert 0.05 <= low_cnt / total_n <= 0.20

    above_bands = [(712, 810), (672, 711), (632, 671), (592, 631), (552, 591), (512, 551), (492, 511)]
    slipped_bands = 0
    rates = []
    for lo, hi in above_bands:
        inb = [c for c in medium.candidates if lo <= c["total_score"] <= hi]
        adm = sum(1 for c in inb if c["id"] in adm_ids)
        if adm < len(inb):
            slipped_bands += 1
        rates.append(adm / len(inb) if inb else 0.0)
    assert slipped_bands >= 4
    assert rates[0] > rates[-1]
    assert all(c["id"] not in adm_ids for c in medium.candidates if c["total_score"] < 492)


# ---- 群聊 Issue（成员 4）三项修复的回归测试 ----

def test_generate_is_year_scoped_and_preserves_other_years(db_session) -> None:
    """生成新年度数据不得清空其他年度，学校全局表不得重复插入。"""
    from sqlalchemy import func, select

    from app.data_io.service import persist_generated
    from app.models import Candidate, Plan, School

    persist_generated(db_session, generate("small", 2025, 2026))
    before = set(db_session.scalars(select(Candidate.id).where(Candidate.year == 2025)).all())
    school_ids = set(db_session.scalars(select(School.id)).all())
    assert len(before) == 16

    persist_generated(db_session, generate("small", 2026, 2026))
    after = set(db_session.scalars(select(Candidate.id).where(Candidate.year == 2025)).all())
    assert after == before, "2025 年度考生被跨年度清库"
    assert db_session.scalar(
        select(func.count()).select_from(Candidate).where(Candidate.year == 2026)
    ) == 16
    assert set(db_session.scalars(select(School.id)).all()) == school_ids, "学校全局表被清空/重复插入"
    for year in (2025, 2026):
        assert db_session.scalar(
            select(func.count()).select_from(Plan).where(Plan.year == year)
        ) == 7


def test_generate_for_new_year_allowed_when_other_year_has_run(client: TestClient) -> None:
    """仅当目标年度已有运行时才拒绝覆盖，其他年度的运行不应阻塞。"""
    assert client.post(
        "/api/data/generate", json={"scale": "small", "year": 2025, "seed": 2026}
    ).status_code == 200
    assert client.post("/api/runs", json={"mode": "FULL", "target_batch": 4, "year": 2025}).status_code == 201
    assert client.post(
        "/api/data/generate", json={"scale": "small", "year": 2026, "seed": 2026}
    ).status_code == 200


def test_export_uses_snapshot_not_live_base_tables(client: TestClient, db_session) -> None:
    """导出必须取运行快照，后续修改基础数据不得污染历史导出。"""
    from sqlalchemy import select, update

    from app.models import School

    assert client.post(
        "/api/data/generate", json={"scale": "small", "seed": 2026}
    ).status_code == 200
    run = client.post("/api/runs", json={"mode": "FULL", "target_batch": 4})
    assert run.status_code == 201
    run_id = run.json()["id"]

    original = db_session.scalar(select(School.name).where(School.code == "H4"))
    before = client.get(f"/api/export/{run_id}", params={"format": "csv"}).text
    assert original in before

    db_session.execute(update(School).where(School.code == "H4").values(name="污染后的高中名称"))
    db_session.commit()

    after = client.get(f"/api/export/{run_id}", params={"format": "csv"}).text
    assert "污染后的高中名称" not in after, "历史导出被当前基础数据污染"
    assert original in after


def test_inversion_uses_snapshot_not_live_base_tables(client: TestClient, db_session) -> None:
    """倒挂分析同样按快照取学校/计划，不受基础数据修改影响。"""
    from sqlalchemy import select, update

    from app.models import School

    assert client.post(
        "/api/data/generate", json={"scale": "small", "seed": 2026}
    ).status_code == 200
    run = client.post("/api/runs", json={"mode": "FULL", "target_batch": 4})
    assert run.status_code == 201
    run_id = run.json()["id"]

    original = db_session.scalar(select(School.name).where(School.code == "H4"))
    db_session.execute(update(School).where(School.code == "H4").values(name="污染后的高中名称"))
    db_session.commit()

    body = client.get(f"/api/data/inversion/{run_id}").json()
    assert body["inverted_count"] >= 1
    assert all(item["school_name"] != "污染后的高中名称" for item in body["items"])
    assert any(item["school_name"] == original for item in body["items"])


def test_export_summary_is_complete(client: TestClient) -> None:
    """导出的统计汇总须与 /api/stats 同口径，覆盖概览、分批次、分数分布与高中汇总。"""
    assert client.post(
        "/api/data/generate", json={"scale": "small", "seed": 2026}
    ).status_code == 200
    run = client.post("/api/runs", json={"mode": "FULL", "target_batch": 4})
    assert run.status_code == 201
    run_id = run.json()["id"]

    stats = client.get(f"/api/stats/{run_id}").json()
    text = client.get(f"/api/export/{run_id}", params={"format": "csv"}).text
    for label in ("考生总数", "录取人数", "录取率", "初始名额总数", "计划完成率",
                  "【分批次】", "【分数分布】", "【高中汇总】", "校验状态"):
        assert label in text, f"统计汇总缺少 {label}"
    assert str(stats["overview"]["total_candidates"]) in text
    assert "第1批" in text and "第4批" in text

