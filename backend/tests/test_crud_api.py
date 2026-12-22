from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "database": "sqlite"}


def test_crud_full_lifecycle_and_constraints(client: TestClient) -> None:
    # 1. Schools CRUD (HIGH & JUNIOR)
    j1 = client.post("/api/schools", json={"code": "J1", "name": "第一初中", "school_type": "JUNIOR"}).json()
    h1 = client.post(
        "/api/schools",
        json={"code": "H1", "name": "第一示范高中", "school_type": "HIGH", "unified_batch": 3},
    ).json()
    h2 = client.post(
        "/api/schools",
        json={"code": "H2", "name": "第二示范高中", "school_type": "HIGH", "unified_batch": 3},
    ).json()
    h3 = client.post(
        "/api/schools",
        json={"code": "H3", "name": "第四批高中", "school_type": "HIGH", "unified_batch": 4},
    ).json()
    assert h1["high_school_tier"] == "DEMONSTRATION"
    assert h3["high_school_tier"] == "REGULAR"

    # Duplicate school code -> 409
    dup_school = client.post("/api/schools", json={"code": "J1", "name": "重名", "school_type": "JUNIOR"})
    assert dup_school.status_code == 409

    # Pagination & filter
    high_list = client.get("/api/schools", params={"school_type": "HIGH", "page": 1, "page_size": 2}).json()
    assert high_list["total"] == 3
    assert len(high_list["items"]) == 2

    # 2. Candidates CRUD
    c1 = client.post(
        "/api/candidates",
        json={"year": 2026, "exam_no": "C001", "name": "张三", "junior_id": j1["id"], "total_score": 710, "tie_rank": 1},
    ).json()
    assert c1["junior_name"] == "第一初中"

    # Duplicate tie_rank for same score -> 409
    dup_tie = client.post(
        "/api/candidates",
        json={"year": 2026, "exam_no": "C002", "name": "李四", "junior_id": j1["id"], "total_score": 710, "tie_rank": 1},
    )
    assert dup_tie.status_code == 409

    # Score above max -> 422
    bad_score = client.post(
        "/api/candidates",
        json={"year": 2026, "exam_no": "C003", "name": "王五", "junior_id": j1["id"], "total_score": 900, "tie_rank": 1},
    )
    assert bad_score.status_code == 422

    # 3. Plans CRUD & invalid batch combinations
    # Batch 4 school cannot have batch 1/2/3 plans
    bad_b1 = client.post(
        "/api/plans",
        json={"year": 2026, "school_id": h3["id"], "batch": 1, "initial_quota": 5},
    )
    assert bad_b1.status_code == 422

    p_b2 = client.post(
        "/api/plans",
        json={"year": 2026, "school_id": h1["id"], "batch": 2, "initial_quota": 5, "control_line": 650},
    ).json()
    assert p_b2["category"] == "QUOTA_POOL"

    # 4. Quota allocation & pool capacity enforcement
    qa = client.post(
        "/api/quota-allocations",
        json={"plan_id": p_b2["id"], "junior_id": j1["id"], "initial_quota": 4},
    )
    assert qa.status_code == 201

    overflow = client.put(
        f"/api/quota-allocations/{qa.json()['id']}",
        json={"initial_quota": 6},
    )
    assert overflow.status_code == 422

    # 5. Qualification CRUD
    q1 = client.post(
        "/api/qualifications",
        json={"year": 2026, "candidate_id": c1["id"], "school_id": h1["id"], "qualified": True, "assess_rank": 1},
    )
    assert q1.status_code == 201

    # 6. Volunteers CRUD (contiguous order, dedup, auto re-pack on delete, atomic batch replace)
    # Skipping order 1 -> 2 rejected
    gap_v = client.post(
        "/api/volunteers",
        json={"year": 2026, "candidate_id": c1["id"], "batch": 3, "vol_order": 2, "target_school_id": h1["id"]},
    )
    assert gap_v.status_code == 422

    v1 = client.post(
        "/api/volunteers",
        json={"year": 2026, "candidate_id": c1["id"], "batch": 3, "vol_order": 1, "target_school_id": h1["id"]},
    ).json()
    v2 = client.post(
        "/api/volunteers",
        json={"year": 2026, "candidate_id": c1["id"], "batch": 3, "vol_order": 2, "target_school_id": h2["id"]},
    ).json()

    # Delete vol 1 -> vol 2 automatically shifts to vol_order=1
    assert client.delete(f"/api/volunteers/{v1['id']}").status_code == 200
    v2_after = client.get(f"/api/volunteers/{v2['id']}").json()
    assert v2_after["vol_order"] == 1

    # Atomic replace
    replaced = client.put(
        f"/api/candidates/{c1['id']}/volunteers/3",
        json={
            "year": 2026,
            "items": [
                {"vol_order": 1, "target_school_id": h2["id"]},
                {"vol_order": 2, "target_school_id": h1["id"]},
            ],
        },
    )
    assert replaced.status_code == 200
    assert [v["target_school_id"] for v in replaced.json()] == [h2["id"], h1["id"]]


def test_batch_update_plan_control_line(client: TestClient) -> None:
    h1 = client.post(
        "/api/schools",
        json={"code": "BH1", "name": "批次示范", "school_type": "HIGH", "unified_batch": 3},
    ).json()
    h2 = client.post(
        "/api/schools",
        json={"code": "BH2", "name": "批次普通", "school_type": "HIGH", "unified_batch": 4},
    ).json()
    p1 = client.post(
        "/api/plans",
        json={"year": 2026, "school_id": h1["id"], "batch": 1, "initial_quota": 5, "control_line": 650},
    ).json()
    p2 = client.post(
        "/api/plans",
        json={"year": 2026, "school_id": h1["id"], "batch": 2, "initial_quota": 5, "control_line": 492},
    ).json()
    p3 = client.post(
        "/api/plans",
        json={"year": 2026, "school_id": h1["id"], "batch": 3, "initial_quota": 10, "control_line": None},
    ).json()
    p4 = client.post(
        "/api/plans",
        json={"year": 2026, "school_id": h2["id"], "batch": 4, "initial_quota": 10, "control_line": 492},
    ).json()
    other_year = client.post(
        "/api/plans",
        json={"year": 2025, "school_id": h2["id"], "batch": 4, "initial_quota": 10, "control_line": 400},
    ).json()

    bad = client.put("/api/plans/control-line", json={"year": 2026, "control_line": 811})
    assert bad.status_code == 422

    # RAISE_ONLY keeps NULL and higher lines untouched.
    raised = client.put(
        "/api/plans/control-line",
        json={"year": 2026, "control_line": 550, "mode": "RAISE_ONLY"},
    )
    assert raised.status_code == 200
    assert raised.json() == {"updated": 2, "control_line": 550, "batch": None, "mode": "RAISE_ONLY"}
    assert client.get(f"/api/plans/{p1['id']}").json()["control_line"] == 650
    assert client.get(f"/api/plans/{p2['id']}").json()["control_line"] == 550
    assert client.get(f"/api/plans/{p3['id']}").json()["control_line"] is None
    assert client.get(f"/api/plans/{p4['id']}").json()["control_line"] == 550
    assert client.get(f"/api/plans/{other_year['id']}").json()["control_line"] == 400

    again = client.put(
        "/api/plans/control-line",
        json={"year": 2026, "control_line": 550, "mode": "RAISE_ONLY"},
    )
    assert again.status_code == 200
    assert again.json()["updated"] == 0

    # Batch filter + SET_ALL updates matching batch only (including NULL / higher).
    b4 = client.put(
        "/api/plans/control-line",
        json={"year": 2026, "batch": 4, "control_line": 500, "mode": "SET_ALL"},
    )
    assert b4.status_code == 200
    assert b4.json()["updated"] == 1
    assert client.get(f"/api/plans/{p4['id']}").json()["control_line"] == 500
    assert client.get(f"/api/plans/{p2['id']}").json()["control_line"] == 550

    all_set = client.put(
        "/api/plans/control-line",
        json={"year": 2026, "control_line": 520, "mode": "SET_ALL"},
    )
    assert all_set.status_code == 200
    assert all_set.json()["updated"] == 4
    assert [client.get(f"/api/plans/{p['id']}").json()["control_line"] for p in (p1, p2, p3, p4)] == [520] * 4
    assert client.get(f"/api/plans/{other_year['id']}").json()["control_line"] == 400
