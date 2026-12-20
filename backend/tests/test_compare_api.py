from fastapi.testclient import TestClient


def test_case_compare_avoids_slip_and_detects_affected_candidate(client: TestClient) -> None:
    j1 = client.post("/api/schools", json={"code": "J1", "name": "第一初中", "school_type": "JUNIOR"}).json()
    h1 = client.post(
        "/api/schools", json={"code": "H1", "name": "热门高中", "school_type": "HIGH", "unified_batch": 3}
    ).json()
    h2 = client.post(
        "/api/schools", json={"code": "H2", "name": "保底高中", "school_type": "HIGH", "unified_batch": 3}
    ).json()

    client.post("/api/plans", json={"year": 2026, "school_id": h1["id"], "batch": 3, "initial_quota": 1})
    client.post("/api/plans", json={"year": 2026, "school_id": h2["id"], "batch": 3, "initial_quota": 1})

    # High-score candidate slips in A because they put H1 as vol2 while low-score candidate puts H1 as vol1 in same band!
    c_high = client.post(
        "/api/candidates",
        json={"year": 2026, "exam_no": "HIGH", "name": "高分生", "junior_id": j1["id"], "total_score": 710, "tie_rank": 1},
    ).json()
    c_low = client.post(
        "/api/candidates",
        json={"year": 2026, "exam_no": "LOW", "name": "低分生", "junior_id": j1["id"], "total_score": 685, "tie_rank": 1},
    ).json()
    c_other = client.post(
        "/api/candidates",
        json={"year": 2026, "exam_no": "TOP", "name": "顶尖生", "junior_id": j1["id"], "total_score": 730, "tie_rank": 1},
    ).json()

    # C_TOP takes H2 in band 1 (730 >= 720)
    client.post(
        "/api/volunteers",
        json={"year": 2026, "candidate_id": c_other["id"], "batch": 3, "vol_order": 1, "target_school_id": h2["id"]},
    )
    # C_LOW (685, band 2) puts H1 as vol1 -> takes H1 in band 2 vol 1!
    client.post(
        "/api/volunteers",
        json={"year": 2026, "candidate_id": c_low["id"], "batch": 3, "vol_order": 1, "target_school_id": h1["id"]},
    )
    # C_HIGH (710, band 2) puts H2 (already full!) as vol1, H1 as vol2 -> slips completely!
    client.put(
        f"/api/candidates/{c_high['id']}/volunteers/3",
        json={
            "year": 2026,
            "items": [
                {"vol_order": 1, "target_school_id": h2["id"]},
                {"vol_order": 2, "target_school_id": h1["id"]},
            ],
        },
    )

    rules = {"L": 600, "G1": 720, "delta": 40, "g1_mode": "FIXED"}
    base_run = client.post("/api/runs", json={"year": 2026, "mode": "FULL", "rule_params": rules}).json()

    # In baseline A, C_HIGH is unadmitted and C_LOW got H1
    assert client.get(f"/api/runs/{base_run['id']}/candidates/{c_high['id']}").json()["admitted"] is False
    assert client.get(f"/api/runs/{base_run['id']}/candidates/{c_low['id']}").json()["admitted_school_id"] == h1["id"]

    # Compare B: swap C_HIGH's vol1 to H1!
    res = client.post(
        "/api/cases/compare",
        json={
            "base_run_id": base_run["id"],
            "target_candidate_id": c_high["id"],
            "modified_volunteers": [
                {"batch": 3, "vol_order": 1, "target_school_id": h1["id"]},
                {"batch": 3, "vol_order": 2, "target_school_id": h2["id"]},
            ],
            "persist": True,
        },
    )
    assert res.status_code == 200
    body = res.json()

    assert body["base_run_id"] == base_run["id"]
    assert body["compare_run_id"] is not None
    assert body["summary"]["target_changed"] is True
    assert body["summary"]["target_change_type"] == "UNADMITTED_TO_ADMITTED"
    assert body["target_candidate"]["before"]["admitted"] is False
    assert body["target_candidate"]["after"]["admitted"] is True
    assert body["target_candidate"]["after"]["school_id"] == h1["id"]
    assert len(body["target_candidate"]["before_traces"]) == 2
    assert len(body["target_candidate"]["after_traces"]) == 1

    # C_LOW is displaced by C_HIGH -> reported in affected_candidates!
    assert body["summary"]["affected_other_candidates_count"] == 1
    assert body["affected_candidates"][0]["candidate_id"] == c_low["id"]
    assert body["affected_candidates"][0]["change_type"] == "ADMITTED_TO_UNADMITTED"

    # Baseline A remains untouched!
    assert client.get(f"/api/runs/{base_run['id']}/candidates/{c_high['id']}").json()["admitted"] is False

    # Non-persisted compare does not increase run count
    before_runs = client.get("/api/runs").json()["total"]
    ephemeral = client.post(
        "/api/cases/compare",
        json={
            "base_run_id": base_run["id"],
            "target_candidate_id": c_high["id"],
            "modified_volunteers": [{"batch": 3, "vol_order": 1, "target_school_id": h1["id"]}],
            "persist": False,
        },
    )
    assert ephemeral.status_code == 200
    assert ephemeral.json()["compare_run_id"] is None
    assert client.get("/api/runs").json()["total"] == before_runs

    # Invalid modified volunteer (gap) rejected with 422
    invalid_cmp = client.post(
        "/api/cases/compare",
        json={
            "base_run_id": base_run["id"],
            "target_candidate_id": c_high["id"],
            "modified_volunteers": [{"batch": 3, "vol_order": 2, "target_school_id": h1["id"]}],
        },
    )
    assert invalid_cmp.status_code == 422

