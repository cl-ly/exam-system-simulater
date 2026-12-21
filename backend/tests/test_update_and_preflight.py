"""Regression cases for the edit forms, mixed quota pools and real preflight."""
import pytest

from .test_issue8 import post, seed


def put(client, resource, **body):
    response = client.put('/api/' + resource, json=body)
    assert response.is_success, response.text
    saved = client.get('/api/' + resource).json()
    for key, value in body.items():
        assert saved[key] == value
    return saved


def setup_pool(client):
    for n in (1, 2):
        post(client, 'schools', code=f'J{n}', name=f'初中{n}', type='JUNIOR')
    for n in (3, 4):
        post(client, 'schools', code=f'H{n}', name=f'高中{n}', type='HIGH', unified_batch=3, self_recruit_flag=True)
        post(client, 'plans', school_id=n, batch=3, initial_quota=2)
        post(client, 'plans', school_id=n, batch=2, initial_quota=3)
        post(client, 'plans', school_id=n, batch=1, initial_quota=1)
    for n in (1, 2, 3):
        post(client, 'candidates', exam_no=f'E{n}', name=f'考生{n}', junior_id=1 if n < 3 else 2,
             total_score=740 - n, tie_seq=1)


def test_form_relationships_survive_reload(client):
    setup_pool(client)
    post(client, 'qualifications', school_id=3, candidate_id=1, status='PASS', rank=1)
    put(client, 'qualifications/1', school_id=4, candidate_id=2, status='PASS', rank=2)
    post(client, 'volunteers', candidate_id=1, batch=3, seq=1, target_school_id=3)
    put(client, 'volunteers/1', candidate_id=2, batch=2, seq=1, target_school_id=4)
    post(client, 'quota-allocations', plan_id=2, junior_id=1, initial_quota=1)
    put(client, 'quota-allocations/1', plan_id=5, school_id=4, junior_id=2, initial_quota=2)
    post(client, 'schools', code='H5', name='高中5', type='HIGH', unified_batch=3)
    put(client, 'plans/3', school_id=5, batch=2, category='QUOTA_POOL', initial_quota=3)
    assert client.put('/api/plans/5', json={'school_id': 5, 'initial_quota': 7}).status_code == 422
    assert client.get('/api/plans/5').json()['initial_quota'] == 3


@pytest.mark.parametrize('resource', ['schools', 'candidates', 'qualifications', 'volunteers', 'plans', 'quota-allocations'])
def test_unknown_update_fields_are_rejected(client, resource):
    seed(client)
    before = client.get(f'/api/{resource}/1').json()
    res = client.put(f'/api/{resource}/1', json={'typo': 1, **({'initial_quota': 1} if resource=='quota-allocations' else {})})
    assert res.status_code == 422
    assert client.get(f'/api/{resource}/1').json() == before


def test_second_batch_last_is_global_not_pool_order(client):
    setup_pool(client)
    for junior, seats in [(1, 2), (2, 1)]:
        post(client, 'quota-allocations', plan_id=2, junior_id=junior, initial_quota=seats)
    for cid in (1, 2, 3):
        post(client, 'volunteers', candidate_id=cid, batch=2, seq=1, target_school_id=3)
    rid = post(client, 'runs')['id']
    detail = client.get(f'/api/runs/{rid}/plans/2').json()
    stats = client.get(f'/api/stats/{rid}').json()
    plans = client.get(f'/api/results/{rid}/plans').json()['items']
    for plan in [detail, *[p for p in stats['by_plan'] + plans if p['plan_id'] == 2]]:
        assert plan['last_admitted']['candidate_id'] == 3
        assert plan['last_admitted']['plan_admit_order'] == 1
        assert plan['last_admitted']['admit_order'] == 3
        assert {j['junior_id']: j['last_admitted']['candidate_id'] for j in plan['junior_allocations']} == {1: 2, 2: 3}
    assert [a['candidate_id'] for a in detail['admissions']] == [1, 2, 3]


def test_preflight_matches_engine(client):
    seed(client)
    assert post(client, 'runs/validate')['valid']
    put(client, 'schools/3', self_recruit_flag=False)
    report = post(client, 'runs/validate')
    assert not report['valid']
    failure = client.post('/api/runs', json={})
    assert failure.status_code == 422
    assert report['errors'] == failure.json()['errors']
    assert client.get('/api/runs').json()['total'] == 0


def test_empty_dataset_and_zero_quota_do_not_pass_preflight(client):
    assert not post(client, 'runs/validate')['valid']
    setup_pool(client)
    post(client, 'quota-allocations', plan_id=2, junior_id=1, initial_quota=0)
    report = post(client, 'runs/validate')
    assert not report['valid']
    assert 'INVALID_QUOTA' in {e['code'] for e in report['errors']}
    assert client.post('/api/runs', json={}).status_code == 422


def test_rejected_moves_do_not_write_partial_changes(client):
    setup_pool(client)
    post(client, 'volunteers', candidate_id=1, batch=3, seq=1, target_school_id=3)
    post(client, 'volunteers', candidate_id=1, batch=3, seq=2, target_school_id=4)
    post(client, 'quota-allocations', plan_id=2, junior_id=1, initial_quota=1)
    post(client, 'quota-allocations', plan_id=5, junior_id=2, initial_quota=3)
    for resource, changes in [
        ('volunteers/1', {'candidate_id': 2, 'batch': 2}),
        ('plans/1', {'category': 'SELF', 'initial_quota': 8}),
        ('quota-allocations/1', {'plan_id': 5, 'school_id': 4, 'initial_quota': 2}),
        ('candidates/1', {'total_score': None}),
        ('candidates/1', {'name': '不应保存', 'unknown': True}),
    ]:
        path = '/api/' + resource
        before = client.get(path).json()
        assert client.put(path, json=changes).status_code == 422
        assert client.get(path).json() == before
    assert client.put('/api/candidates/1/volunteers/3', json={'wrong_items': []}).status_code == 422
    assert client.get('/api/volunteers/1').is_success
