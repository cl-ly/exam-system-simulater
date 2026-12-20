from pathlib import Path

from fastapi.testclient import TestClient


def test_validate_catches_dirty_dataset_errors(client: TestClient) -> None:
    dirty_payload = {
        "year": 2026,
        "rule_params": {"L": 492, "G1": 712, "delta": 40, "g1_mode": "FIXED"},
        "dataset": {
            "schools": [
                {"id": 1, "code": "J1", "name": "初中1", "school_type": "JUNIOR", "unified_batch": None},
                {"id": 2, "code": "H1", "name": "三批高中", "school_type": "HIGH", "unified_batch": 3},
                {"id": 3, "code": "H4", "name": "四批高中", "school_type": "HIGH", "unified_batch": 4},
            ],
            "candidates": [
                {"id": 1, "exam_no": "E01", "name": "甲", "junior_id": 1, "total_score": 700, "tie_rank": 1},
                {"id": 2, "exam_no": "E01", "name": "重复考号", "junior_id": 1, "total_score": 700, "tie_rank": 1},
                {"id": 3, "exam_no": "E03", "name": "非法分", "junior_id": 1, "total_score": 850, "tie_rank": 1},
            ],
            "plans": [
                {"id": 10, "school_id": 3, "batch": 1, "category": "SELF_ENROLL", "initial_quota": 5, "control_line": 400},
                {"id": 11, "school_id": 2, "batch": 2, "category": "QUOTA", "initial_quota": 2, "control_line": 500},
            ],
            "quota_allocations": [
                {"id": 100, "plan_id": 11, "school_id": 2, "junior_id": 1, "initial_quota": 5},
            ],
            "qualifications": [
                {"id": 200, "candidate_id": 1, "school_id": 2, "qualified": True, "assess_rank": 1},
                {"id": 201, "candidate_id": 3, "school_id": 2, "qualified": True, "assess_rank": 1},
            ],
            "volunteers": [
                {"id": 300, "candidate_id": 1, "batch": 2, "vol_order": 1, "target_school_id": 2},
                {"id": 301, "candidate_id": 1, "batch": 2, "vol_order": 3, "target_school_id": 2},
                {"id": 302, "candidate_id": 1, "batch": 3, "vol_order": 1, "target_school_id": 2},
            ],
        },
    }

    res = client.post("/api/runs/validate", json=dirty_payload)
    assert res.status_code == 200
    body = res.json()
    assert body["valid"] is False
    codes = {e["code"] for e in body["errors"]}

    assert "DUPLICATE_CANDIDATE" in codes
    assert "DUPLICATE_TIE_RANK" in codes
    assert "INVALID_SCORE" in codes
    assert "INVALID_PLAN_COMBINATION" in codes
    assert "CONTROL_LINE_BELOW_L" in codes
    assert "QUOTA_EXCEEDS_POOL" in codes
    assert "DUPLICATE_ASSESS_RANK" in codes
    assert "DUPLICATE_VOLUNTEER" in codes
    assert "VOLUNTEER_ORDER_GAP" in codes
    assert "INVALID_VOLUNTEER_PLAN" in codes


def test_snapshot_freeze_and_deterministic_data_version(client: TestClient) -> None:
    j1 = client.post("/api/schools", json={"code": "J1", "name": "初中1", "school_type": "JUNIOR"}).json()
    h1 = client.post(
        "/api/schools", json={"code": "H1", "name": "高中1", "school_type": "HIGH", "unified_batch": 3}
    ).json()
    client.post("/api/plans", json={"year": 2026, "school_id": h1["id"], "batch": 3, "initial_quota": 2})
    c1 = client.post(
        "/api/candidates",
        json={"year": 2026, "exam_no": "S01", "name": "甲", "junior_id": j1["id"], "total_score": 700, "tie_rank": 1},
    ).json()
    client.post(
        "/api/volunteers",
        json={"year": 2026, "candidate_id": c1["id"], "batch": 3, "vol_order": 1, "target_school_id": h1["id"]},
    )

    val = client.post("/api/runs/validate", json={"year": 2026}).json()
    assert val["valid"] is True

    r1 = client.post("/api/runs", json={"year": 2026, "mode": "FULL"}).json()
    r2 = client.post("/api/runs", json={"year": 2026, "mode": "FULL"}).json()

    assert r1["id"] != r2["id"]
    assert r1["data_version"] == r2["data_version"]
    assert r1["result_hash"] == r2["result_hash"]
    assert Path(r1["snapshot_path"]).exists()
    assert Path(r2["snapshot_path"]).exists()

    snap = client.get(f"/api/runs/{r1['id']}/snapshot").json()
    assert snap["data_version"] == r1["data_version"]
    assert len(snap["dataset"]["candidates"]) == 1
