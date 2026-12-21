import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.models import School
from app.services import query_service, run_service
from .test_issue8 import post, seed


def test_fast_results_endpoints_match_full_and_skip_full_snapshot(client: TestClient, db_session, monkeypatch) -> None:
    seed(client)
    full_run = post(client, "runs", mode="FULL", target_batch=4)
    rid = full_run["id"]

    full_stats = client.get(f"/api/stats/{rid}").json()
    full_schools = client.get(f"/api/results/{rid}/schools", params={"page_size": 100}).json()
    full_plans = client.get(f"/api/results/{rid}/plans", params={"page_size": 100}).json()
    full_detail = client.get(f"/api/runs/{rid}").json()
    full_cand = client.get(f"/api/results/{rid}/candidate/1").json()

    # Mutate live school name to verify sidecar preserves immutable snapshot names.
    db_session.execute(update(School).where(School.code == "H4").values(name="已改名高中"))
    db_session.commit()

    def forbid_full_snapshot(*_args, **_kwargs):
        pytest.fail("fast query path must not parse full snapshot JSON")

    monkeypatch.setattr(query_service, "load_snapshot", forbid_full_snapshot)
    monkeypatch.setattr(run_service, "load_snapshot", forbid_full_snapshot)

    summary = client.get(f"/api/stats/{rid}", params={"include_details": False}).json()
    assert summary["overview"] == full_stats["overview"]
    assert summary["score_distribution"] == full_stats["score_distribution"]
    assert summary["by_batch"] == full_stats["by_batch"]
    assert summary["by_school"] == []
    assert summary["by_plan"] == []
    assert summary["inversions"] == []

    fast_schools = client.get(
        f"/api/results/{rid}/schools", params={"include_allocations": False, "page": 1, "page_size": 2}
    ).json()
    assert fast_schools["total"] == full_schools["total"]
    assert len(fast_schools["items"]) == 2
    for fast_s, orig_s in zip(fast_schools["items"], full_schools["items"][:2]):
        assert fast_s["school_id"] == orig_s["school_id"]
        assert fast_s["school_name"] == orig_s["school_name"]
        assert fast_s["admitted_count"] == orig_s["admitted_count"]
        assert fast_s["min_score"] == orig_s["min_score"]
        assert fast_s["last_admitted"] == orig_s["last_admitted"]
        assert all(p["junior_allocations"] == [] for p in fast_s["plans"])

    fast_juniors = client.get(f"/api/results/{rid}/juniors", params={"page": 1, "page_size": 10}).json()
    assert fast_juniors["total"] == 2
    assert sum(j["candidate_count"] for j in fast_juniors["items"]) == 16

    plan_items = client.get(f"/api/results/{rid}/plan-items", params={"page": 1, "page_size": 50}).json()
    expected_plan_rows = sum(
        len(p["junior_allocations"]) if p["batch"] == 2 and p["junior_allocations"] else 1
        for p in full_plans["items"]
    )
    assert plan_items["total"] == expected_plan_rows
    assert all(item["school_name"] != "已改名高中" for item in plan_items["items"])

    inversions = client.get(f"/api/results/{rid}/inversions", params={"page": 1, "page_size": 10}).json()
    assert inversions["total"] == len(full_stats["inversions"])
    assert inversions["total"] >= 1
    assert inversions["items"][0]["diff"] == max(i["diff"] for i in full_stats["inversions"])
    assert inversions["items"][0]["school_name"] != "已改名高中"

    fast_cand = client.get(f"/api/results/{rid}/candidate/1").json()
    assert fast_cand == full_cand

    fast_run = client.get(f"/api/runs/{rid}", params={"include_details": False}).json()
    assert fast_run["plan_states"] == []
    assert fast_run["transfer_logs"] == []
    assert fast_run["plan_states_total"] == len(full_detail["plan_states"])
    assert fast_run["transfer_logs_total"] == len(full_detail["transfer_logs"])
    assert sum(fast_run["batch_admitted"]) == full_detail["admitted_candidates"]

    ps_page = client.get(f"/api/runs/{rid}/plan-states", params={"page": 1, "page_size": 3}).json()
    assert ps_page["total"] == len(full_detail["plan_states"])
    assert len(ps_page["items"]) == 3

    tl_page = client.get(f"/api/runs/{rid}/transfer-logs", params={"page": 1, "page_size": 5}).json()
    assert tl_page["total"] == len(full_detail["transfer_logs"])

    adm_page = client.get(f"/api/runs/{rid}/admissions", params={"keyword": full_cand["exam_no"]}).json()
    assert adm_page["total"] == 1
    assert adm_page["items"][0]["candidate_id"] == 1


def test_partial_batch_stats_summary_matches_full(client: TestClient) -> None:
    seed(client)
    part = post(client, "runs", mode="BATCH", target_batch=1)
    rid = part["id"]
    full = client.get(f"/api/stats/{rid}").json()
    fast = client.get(f"/api/stats/{rid}", params={"include_details": False}).json()
    assert fast["overview"] == full["overview"]
    assert fast["score_distribution"] == full["score_distribution"]
    assert fast["by_batch"] == full["by_batch"]
