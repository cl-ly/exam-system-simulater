import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi.testclient import TestClient

from app.api.deps import get_engine_runner
from app.main import create_app
from app.services import query_service, team_engine
from .test_issue8 import post, seed


def test_overlapping_run_rejects_writes_but_serves_reads(test_settings):
    started, release = Event(), Event()

    def paused(payload):
        started.set()
        assert release.wait(15)
        return team_engine.simulate(payload)

    with TestClient(create_app(test_settings)) as first, TestClient(create_app(test_settings)) as second:
        seed(first)
        first.app.dependency_overrides[get_engine_runner] = lambda: paused
        with ThreadPoolExecutor(max_workers=10) as workers:
            active = workers.submit(first.post, '/api/runs', json={})
            try:
                assert started.wait(5)
                requests = [workers.submit(second.post, '/api/runs', json={}) for _ in range(6)]
                requests.append(workers.submit(first.post, '/api/data/generate', json={'scale':'small'}))
                requests.append(workers.submit(second.delete, '/api/schools/1'))
                assert first.get('/api/health').is_success
                assert second.get('/api/candidates').json()['total'] == 16
                for future in requests:
                    response = future.result(timeout=5)
                    assert response.status_code == 503 and response.headers['retry-after'] == '2'
            finally:
                release.set()
            assert active.result(timeout=10).status_code == 201
        assert second.get('/api/runs').json()['total'] == 1
        assert post(second, 'runs')['status'] == 'SUCCESS'


def test_analysis_queue_preserves_light_reads(test_settings, monkeypatch):
    test_settings.analysis_concurrency = 1
    started, release = Event(), Event()
    original = query_service.get_run_stats

    def slow_stats(db, run_id):
        started.set()
        assert release.wait(15)
        return original(db, run_id)

    with TestClient(create_app(test_settings)) as client, ThreadPoolExecutor(max_workers=4) as pool:
        seed(client)
        rid = post(client, 'runs')['id']
        monkeypatch.setattr(query_service, 'get_run_stats', slow_stats)
        stats = pool.submit(client.get, f'/api/stats/{rid}')
        try:
            assert started.wait(5)
            pages = [pool.submit(client.get, f'/api/results/{rid}/{path}') for path in ('schools', 'juniors', 'plans')]
            assert client.get(f'/api/results/{rid}/candidates').json()['total'] == 16
            assert not any(p.done() for p in pages)
        finally:
            release.set()
        assert all(p.result(timeout=10).is_success for p in [stats, *pages])
        assert client.app.state.analysis_pending == 0


def test_failed_write_releases_lock(test_settings):
    with TestClient(create_app(test_settings)) as first, TestClient(create_app(test_settings)) as second:
        seed(first)
        bad = first.post('/api/runs', json={'mode': 'BATCH', 'target_batch': 3})
        assert bad.status_code == 422
        assert post(second, 'runs')['status'] == 'SUCCESS'


def test_analysis_queue_overflow_returns_503(test_settings, monkeypatch):
    test_settings.analysis_concurrency = 1
    started, release = Event(), Event()
    original = query_service.get_run_stats

    def slow_stats(db, run_id):
        started.set()
        assert release.wait(15)
        return original(db, run_id)

    with TestClient(create_app(test_settings)) as client, ThreadPoolExecutor(max_workers=12) as pool:
        seed(client)
        rid = post(client, 'runs')['id']
        monkeypatch.setattr(query_service, 'get_run_stats', slow_stats)
        active = pool.submit(client.get, f'/api/stats/{rid}')
        try:
            assert started.wait(5)
            queued = [pool.submit(client.get, f'/api/results/{rid}/schools') for _ in range(8)]
            deadline = time.monotonic() + 5
            while client.app.state.analysis_pending < 9 and time.monotonic() < deadline:
                time.sleep(0.02)
            assert client.app.state.analysis_pending == 9
            overflow = client.get(f'/api/results/{rid}/plans')
            assert overflow.status_code == 503 and overflow.headers['retry-after'] == '2'
        finally:
            release.set()
        assert all(p.result(timeout=10).is_success for p in [active, *queued])
        assert client.app.state.analysis_pending == 0
