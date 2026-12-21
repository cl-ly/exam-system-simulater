import json
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def post(client, path, **data):
    response = client.post('/api/' + path, json=data)
    assert response.is_success, response.text
    return response.json()


def seed(client, adjust=False):
    data = json.loads(Path(__file__).with_name('golden').joinpath('small_dataset.json').read_text(encoding="utf-8"))
    for table in ['schools', 'candidates', 'plans', 'quota_allocations', 'qualifications', 'volunteers']:
        for row in sorted(data[table], key=lambda r: r['id']):
            if adjust and table == 'plans' and row['id'] == 2:
                row['initial_quota'] += 1
            result = post(client, table.replace('_', '-'), **row)
            assert result['id'] == row['id']


def test_golden_api(client):
    seed(client)
    full = post(client, 'runs')
    assert full['total_candidates'] == 16
    assert len(full['invariants']) == 5 and all(full['invariants'].values())
    expected = json.loads(Path(__file__).with_name('golden').joinpath('T01.json').read_text(encoding="utf-8"))['expected']['admissions']
    actual = client.get(f"/api/results/{full['id']}/candidates").json()['items']
    assert sorted((c['candidate_id'], c['admit_school_id'], c['admit_batch'], c['admit_vol_seq']) for c in actual if c['admit_school_id']) == sorted((c['candidate_id'], c['school_id'], c['batch'], c['vol_seq']) for c in expected)
    parent = None
    for batch in range(1, 5):
        part = post(client, 'runs', mode='BATCH', target_batch=batch, parent_run_id=parent)
        parent = part['id']
        if batch == 1:
            err = client.post('/api/runs', json=dict(mode='BATCH', target_batch=2, parent_run_id=parent, rule_params={'G1':700}))
            assert err.status_code == 422 and err.json()['code'] == 'RULES_CHANGED'
    assert part['result_hash'] == full['result_hash']
    for table in ['schools', 'juniors']:
        assert client.get(f'/api/results/{parent}/{table}').json()['items']


def test_adjustment(client, db_session):
    seed(client, True)
    run = post(client, 'runs')
    assert any(t['reason'] == 'INIT_ADJUST' for t in run['transfer_logs'])
    rows = client.get(f"/api/results/{run['id']}/plans").json()['items']
    assert sum(p['init_adjust_in'] for p in rows) == sum(p['init_adjust_out'] for p in rows) == 1
    for cond in ['IS NULL', 'IS NOT NULL']:
        with pytest.raises(IntegrityError):
            db_session.execute(text(f'''INSERT INTO transfer_log (run_id,school_id,from_batch,to_batch,from_plan_id,to_plan_id,from_junior_id,amount,note,created_at)
                SELECT run_id,school_id,from_batch,to_batch,from_plan_id,to_plan_id,from_junior_id,amount,note,created_at FROM transfer_log WHERE from_junior_id {cond} LIMIT 1'''))
        db_session.rollback()


def test_strict_control(client):
    j = post(client, 'schools', type='JUNIOR', code='J', name='初中')
    h = post(client, 'schools', type='HIGH', code='H', name='高中', unified_batch=4)
    post(client, 'plans', school_id=h['id'], batch=4, category='UNIFIED', initial_quota=1, control_line=492)
    c = post(client, 'candidates', exam_no='20260001', name='考生', junior_id=j['id'], total_score=492, tie_seq=1)
    choice = dict(batch=4, seq=1, target_school_id=h['id'])
    post(client, 'volunteers', candidate_id=c['id'], **choice)
    run = post(client, 'runs', rule_params={'control_line_op':'>'})
    assert run['admitted_candidates'] == 0
    comparison = post(client, 'cases/compare', run_id=run['id'], candidate_id=c['id'], volunteers=[choice])
    assert not comparison['target_candidate']['after']['admitted']
    assert post(client, 'runs')['admitted_candidates'] == 1


@pytest.mark.parametrize('score', [730, -1, 1000])
def test_validation_agreement(client, score):
    from app.engine import validate_data
    from app.engine.runner import resolve_rule_params
    data = json.loads(Path(__file__).with_name('golden').joinpath('small_dataset.json').read_text(encoding="utf-8"))
    data['candidates'][0]['total_score'] = score
    expected = not validate_data(data, resolve_rule_params(data))['issues']
    for s in data['schools']:
        s['school_type'] = s['type']
    for c in data['candidates']:
        c['tie_rank'] = c['tie_seq']
    for v in data['volunteers']:
        v['vol_order'] = v['seq']
    for q in data['qualifications']:
        q.update(qualified=q['status'] == 'PASS', assess_rank=q['rank'])
    for p in data['plans']:
        p['category'] = {1:'SELF_ENROLL',2:'QUOTA'}.get(p['batch'], 'UNIFIED')
    assert post(client, 'runs/validate', dataset=data)['valid'] == expected
