import pytest
from sqlalchemy import func, select

from app.models import Run
from app.services import query_service, team_engine
from .test_issue8 import post, seed


def test_auto_resume_and_partial_baseline(client, monkeypatch):
    seed(client)
    first = post(client, 'runs', mode='BATCH', target_batch=1,
                 rule_params={'g1_mode': 'AUTO_TOP_10', 'G1': None})
    rules = first['rule_params']
    assert isinstance(rules['G1'], int)
    rejected = client.post('/api/cases/compare', json={'run_id': first['id'], 'candidate_id': 1})
    assert rejected.status_code == 422
    calls = []
    original = team_engine.run_batches

    def traced(data, rules, batch, prior):
        calls.append((batch, prior['completed_batch']))
        return original(data, rules, batch, prior)

    monkeypatch.setattr(team_engine, 'run_batches', traced)
    payload = dict(mode='BATCH', target_batch=2, parent_run_id=first['id'])
    second = post(client, 'runs', **payload, rule_params=rules)
    assert calls == [(2, 1)]
    assert second['rule_params'] == rules
    for change in [{'G1': rules['G1'] - 1}, {'delta': 31}, {'control_line_op': '>'}]:
        r = client.post('/api/runs', json=dict(**payload, rule_params=change))
        assert r.status_code == 422 and r.json()['code'] == 'RULES_CHANGED'


def test_clear_all_and_historical_pages(client, monkeypatch):
    seed(client)
    full = post(client, 'runs', rule_params={'g1_mode': 'AUTO_TOP10', 'line_g1': None})
    rid = full['id']
    diff = post(client, 'cases/compare', run_id=rid, candidate_id=1, adjusted_volunteers=[],
                replace_all_batches=True, persist=True)
    assert diff['target_candidate']['before']['admitted']
    assert not diff['target_candidate']['after']['admitted']
    snap = client.get(f"/api/runs/{diff['compare_run_id']}/snapshot").json()
    assert snap['rule_params']['G1'] == full['rule_params']['G1']
    assert not any(v['candidate_id'] == 1 for v in snap['dataset']['volunteers'])
    stats = client.get(f'/api/stats/{rid}').json()
    assert stats['rule_params']['G1'] == full['rule_params']['G1']
    assert isinstance(stats['inversions'], list)
    monkeypatch.setattr(query_service, 'load_snapshot', lambda *_: pytest.fail('page scanned snapshot'))
    url = f'/api/results/{rid}/candidates'
    page = client.get(url, params={'batch': 2, 'page_size': 1}).json()
    assert page['items'][0]['plan_scope'] == 'QUOTA_ALLOC'
    assert page['items'][0]['ref_plan_id']
    assert client.get(url, params={'keyword': '20260001'}).json()['total'] == 1
    for alias in ['type', 'school_type']:
        assert client.get('/api/schools', params={alias: 'JUNIOR'}).json()['total'] == 2


def test_invalid_run_is_not_saved(client, db_session):
    seed(client)
    assert client.put('/api/schools/3', json={'self_recruit_flag': False}).is_success
    assert client.post('/api/runs', json={}).status_code == 422
    assert db_session.scalar(select(func.count(Run.id))) == 0
