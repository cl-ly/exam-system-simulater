from fastapi.testclient import TestClient


def _seed_scenario(client: TestClient) -> dict[str, int]:
    """Seed scenario covering batch 1/2/3/4, rollover, lowest-score != last-admitted, and empty plan."""
    j1 = client.post("/api/schools", json={"code": "J1", "name": "第一初中", "school_type": "JUNIOR"}).json()
    j2 = client.post("/api/schools", json={"code": "J2", "name": "第二初中", "school_type": "JUNIOR"}).json()
    h1 = client.post(
        "/api/schools", json={"code": "H1", "name": "示范一中", "school_type": "HIGH", "unified_batch": 3}
    ).json()
    h2 = client.post(
        "/api/schools", json={"code": "H2", "name": "示范二中", "school_type": "HIGH", "unified_batch": 3}
    ).json()
    h3 = client.post(
        "/api/schools", json={"code": "H3", "name": "四批中学", "school_type": "HIGH", "unified_batch": 4}
    ).json()

    # H1 has batch 1 (quota 2), batch 2 (quota 2: J1=1, J2=1), batch 3 (quota 1)
    p_h1_b1 = client.post(
        "/api/plans", json={"year": 2026, "school_id": h1["id"], "batch": 1, "initial_quota": 2, "control_line": 680}
    ).json()
    p_h1_b2 = client.post(
        "/api/plans", json={"year": 2026, "school_id": h1["id"], "batch": 2, "initial_quota": 2, "control_line": 650}
    ).json()
    p_h1_b3 = client.post(
        "/api/plans", json={"year": 2026, "school_id": h1["id"], "batch": 3, "initial_quota": 1}
    ).json()
    # H2 has batch 3 (quota 2) -> used for min_score (690) != last_admitted (710, vol 2)
    p_h2_b3 = client.post(
        "/api/plans", json={"year": 2026, "school_id": h2["id"], "batch": 3, "initial_quota": 2}
    ).json()
    # H3 has batch 4 (quota 2) -> nobody applies -> must report null
    p_h3_b4 = client.post(
        "/api/plans", json={"year": 2026, "school_id": h3["id"], "batch": 4, "initial_quota": 2}
    ).json()

    client.post("/api/quota-allocations", json={"plan_id": p_h1_b2["id"], "junior_id": j1["id"], "initial_quota": 1})
    client.post("/api/quota-allocations", json={"plan_id": p_h1_b2["id"], "junior_id": j2["id"], "initial_quota": 1})

    # Candidates (G1=720, delta=40, L=600 -> band1>=720, band2: 680..719)
    # C1: 730, J1 -> self-enroll H1 (1 of 2 seats used; 1 rolls over to H1 batch 3)
    c1 = client.post(
        "/api/candidates",
        json={"year": 2026, "exam_no": "C01", "name": "自招生", "junior_id": j1["id"], "total_score": 730, "tie_rank": 1},
    ).json()
    # C2: 705, J1 -> batch 2 H1 quota for J1 (1 used; J2's 1 rolls over to H1 batch 3)
    c2 = client.post(
        "/api/candidates",
        json={"year": 2026, "exam_no": "C02", "name": "名额生", "junior_id": j1["id"], "total_score": 705, "tie_rank": 1},
    ).json()
    # C3: 690, J2 -> band 2, vol1=H2 -> admitted 1st to H2
    c3 = client.post(
        "/api/candidates",
        json={"year": 2026, "exam_no": "C03", "name": "甲690", "junior_id": j2["id"], "total_score": 690, "tie_rank": 1},
    ).json()
    # C4: 710, J2 -> band 2, vol1=H1 (wait: H1 batch 3 has 1+1+1=3 seats, so let's fill H1 or make C4 vol1=H2? No: let's add 3 higher vol1 H1 fillers? Simpler: make H1 b3 quota=0? No, use a third high school H_FULL!)
    h_full = client.post(
        "/api/schools", json={"code": "H0", "name": "满额示范", "school_type": "HIGH", "unified_batch": 3}
    ).json()
    p_full_b3 = client.post(
        "/api/plans", json={"year": 2026, "school_id": h_full["id"], "batch": 3, "initial_quota": 1}
    ).json()
    c_top = client.post(
        "/api/candidates",
        json={"year": 2026, "exam_no": "C00", "name": "状元", "junior_id": j2["id"], "total_score": 740, "tie_rank": 1},
    ).json()
    c4 = client.post(
        "/api/candidates",
        json={"year": 2026, "exam_no": "C04", "name": "乙710", "junior_id": j2["id"], "total_score": 710, "tie_rank": 2},
    ).json()

    # Qualifications
    client.post(
        "/api/qualifications",
        json={"year": 2026, "candidate_id": c1["id"], "school_id": h1["id"], "qualified": True, "assess_rank": 1},
    )

    # Volunteers
    client.post(
        "/api/volunteers",
        json={"year": 2026, "candidate_id": c1["id"], "batch": 1, "vol_order": 1, "target_school_id": h1["id"]},
    )
    client.post(
        "/api/volunteers",
        json={"year": 2026, "candidate_id": c2["id"], "batch": 2, "vol_order": 1, "target_school_id": h1["id"]},
    )
    client.post(
        "/api/volunteers",
        json={"year": 2026, "candidate_id": c_top["id"], "batch": 3, "vol_order": 1, "target_school_id": h_full["id"]},
    )
    client.post(
        "/api/volunteers",
        json={"year": 2026, "candidate_id": c3["id"], "batch": 3, "vol_order": 1, "target_school_id": h2["id"]},
    )
    # C4 (710, band 2): vol1=H0 (already filled by C00 in band 1!), vol2=H2 -> admitted AFTER C3 (690, vol1)!
    client.put(
        f"/api/candidates/{c4['id']}/volunteers/3",
        json={
            "year": 2026,
            "items": [
                {"vol_order": 1, "target_school_id": h_full["id"]},
                {"vol_order": 2, "target_school_id": h2["id"]},
            ],
        },
    )

    return {
        "j1": j1["id"],
        "j2": j2["id"],
        "h1": h1["id"],
        "h2": h2["id"],
        "h3": h3["id"],
        "p_h1_b1": p_h1_b1["id"],
        "p_h1_b2": p_h1_b2["id"],
        "p_h1_b3": p_h1_b3["id"],
        "p_h2_b3": p_h2_b3["id"],
        "p_h3_b4": p_h3_b4["id"],
        "p_full_b3": p_full_b3["id"],
        "c1": c1["id"],
        "c2": c2["id"],
        "c3": c3["id"],
        "c4": c4["id"],
    }


def test_full_vs_batch_execution_and_four_dimension_queries(client: TestClient) -> None:
    ids = _seed_scenario(client)
    rules = {"L": 600, "G1": 720, "delta": 40, "g1_mode": "FIXED"}

    # 1. FULL run
    full_run = client.post("/api/runs", json={"year": 2026, "mode": "FULL", "rule_params": rules}).json()
    assert full_run["status"] == "SUCCESS"
    assert full_run["admitted_candidates"] == 5

    # 2. BATCH incremental runs chained by parent_run_id
    b1 = client.post(
        "/api/runs", json={"year": 2026, "mode": "BATCH", "target_batch": 1, "rule_params": rules}
    ).json()
    assert b1["executed_batches"] == [1]
    assert b1["admitted_candidates"] == 1

    b2 = client.post(
        "/api/runs", json={"year": 2026, "mode": "BATCH", "target_batch": 2, "parent_run_id": b1["id"]}
    ).json()
    assert b2["executed_batches"] == [1, 2]
    assert b2["admitted_candidates"] == 2
    assert b2["data_version"] == b1["data_version"]

    # Historical parent run b1 remains immutable!
    assert client.get(f"/api/runs/{b1['id']}").json()["admitted_candidates"] == 1

    b3 = client.post(
        "/api/runs", json={"year": 2026, "mode": "BATCH", "target_batch": 3, "parent_run_id": b2["id"]}
    ).json()
    b4 = client.post(
        "/api/runs", json={"year": 2026, "mode": "BATCH", "target_batch": 4, "parent_run_id": b3["id"]}
    ).json()
    assert b4["result_hash"] == full_run["result_hash"]

    run_id = full_run["id"]

    # 3. Dimension 1: Candidate detail with volunteer trace & reason codes
    c4_detail = client.get(f"/api/runs/{run_id}/candidates/{ids['c4']}").json()
    assert c4_detail["admitted"] is True
    assert c4_detail["admitted_school_id"] == ids["h2"]
    assert c4_detail["admitted_vol_order"] == 2
    assert [t["action"] for t in c4_detail["traces"]] == ["SKIP", "ADMIT"]
    assert c4_detail["traces"][0]["reason_code"] == "QUOTA_FULL"
    assert c4_detail["traces"][1]["reason_code"] == "ADMITTED"

    # 4. Dimension 2: Plans & Stats (min_score vs last_admitted, plus null for empty plan)
    p_h2 = client.get(f"/api/runs/{run_id}/plans/{ids['p_h2_b3']}").json()
    assert p_h2["min_score"] == 690
    assert p_h2["last_admitted"]["name"] == "乙710"
    assert p_h2["last_admitted"]["total_score"] == 710
    assert p_h2["last_admitted"]["vol_order"] == 2
    assert p_h2["last_admitted_score"] == 710
    assert p_h2["last_admitted_vol_order"] == 2

    p_h3 = client.get(f"/api/runs/{run_id}/plans/{ids['p_h3_b4']}").json()
    assert p_h3["admitted_count"] == 0
    assert p_h3["min_score"] is None
    assert p_h3["min_score_tie_rank"] is None
    assert p_h3["last_admitted"] is None
    assert p_h3["last_admitted_score"] is None
    assert p_h3["last_admitted_vol_order"] is None

    # Check rollover into H1 batch 3: initial=1 + b1_leftover(1) + b2_j2_leftover(1) = effective 3
    p_h1_b3 = client.get(f"/api/runs/{run_id}/plans/{ids['p_h1_b3']}").json()
    assert p_h1_b3["initial_quota"] == 1
    assert p_h1_b3["transferred_in"] == 2
    assert p_h1_b3["effective_quota"] == 3
    assert len(p_h1_b3["transfers_in"]) == 2

    # 5. Dimension 3: High school query
    h1_detail = client.get(f"/api/runs/{run_id}/high-schools/{ids['h1']}").json()
    assert h1_detail["initial_quota"] == 5
    assert h1_detail["effective_quota"] == 5
    assert h1_detail["admitted_count"] == 2
    assert len(h1_detail["transfers"]) == 2

    # 6. Dimension 4: Junior school query
    j1_detail = client.get(f"/api/runs/{run_id}/junior-schools/{ids['j1']}").json()
    assert j1_detail["candidate_count"] == 2
    assert j1_detail["admitted_count"] == 2
    assert j1_detail["batch2_quota_total"] == 1
    assert j1_detail["batch2_admitted_count"] == 1
    assert len(j1_detail["quota_stats"]) == 1

    # 7. Stats overview
    stats = client.get(f"/api/runs/{run_id}/stats").json()
    assert stats["overview"]["total_candidates"] == 5
    assert stats["overview"]["admitted_candidates"] == 5
    assert len(stats["by_batch"]) == 4
    assert len(stats["score_distribution"]) >= 2

    # 8. Supporting read-only run queries & immutability checks
    assert client.get(f"/api/runs/{run_id}/admissions").json()["total"] == 5
    assert client.get(f"/api/runs/{run_id}/logs").json()["total"] >= 5
    assert len(client.get(f"/api/runs/{run_id}/transfers").json()) == 2
    assert client.put(f"/api/runs/{run_id}", json={}).status_code == 405
    assert client.delete(f"/api/runs/{run_id}").status_code == 405

    # Invalid parent_run_id chaining rejected
    bad_chain = client.post(
        "/api/runs",
        json={"year": 2026, "mode": "BATCH", "target_batch": 3, "parent_run_id": b1["id"]},
    )
    assert bad_chain.status_code == 422

    # Invalid DB state rejected before execution
    bad_plan_school = client.post(
        "/api/schools", json={"code": "HX", "name": "缺三批高中", "school_type": "HIGH", "unified_batch": 3}
    ).json()
    client.post(
        "/api/plans", json={"year": 2026, "school_id": bad_plan_school["id"], "batch": 1, "initial_quota": 1}
    )
    bad_run = client.post("/api/runs", json={"year": 2026, "mode": "FULL", "rule_params": rules})
    assert bad_run.status_code == 422
    assert any(e["code"] == "INVALID_PLAN_COMBINATION" for e in bad_run.json()["errors"])



def test_team_engine_persistence(client):
    _seed_scenario(client)
    def run(payload):
        response = client.post('/api/runs', json=payload)
        assert response.is_success, response.text
        return response.json()
    rules = {'line_min': 490, 'line_g1': 710, 'line_delta': 35, 'g1_mode': 'MANUAL'}
    full = run({'mode': 'FULL', 'target_batch': 4, 'rule_params': rules})
    assert full['rule_params']['G1'] == 710
    parent = None
    for batch in range(1, 5):
        part = run({'mode': 'BATCH', 'target_batch': batch, 'parent_run_id': parent, 'rule_params': rules})
        parent = part['id']
    assert part['result_hash'] == full['result_hash']
    assert client.get(f'/api/runs/{parent}/admissions').json()['total'] > 0
    for path in ['plans', 'schools', 'juniors', 'candidates']:
        assert client.get(f'/api/results/{parent}/{path}').is_success
    assert client.get(f'/api/stats/{parent}').is_success
