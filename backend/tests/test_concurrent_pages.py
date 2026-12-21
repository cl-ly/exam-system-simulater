"""Opt-in API benchmark. Uses an isolated SQLite database, not production runs."""
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.models import Run
from app.services.candidate_index import index_candidates


@pytest.mark.perf
def test_150k_parallel_pages(test_settings, db_session):
    n = 150_000
    run = Run(status='COMPLETED', rule_params={}, snapshot_path='unused', data_version='benchmark')
    db_session.add(run)
    db_session.flush()
    rows = (dict(id=i, exam_no=str(i), name=f'考生{i}', tie_rank=i, junior_id=1, total_score=600)
            for i in range(1, n+1))
    index_candidates(db_session, run.id, SimpleNamespace(candidates=rows, schools=[]), [], [])
    db_session.commit()
    path = f'/api/results/{run.id}/candidates'
    with TestClient(create_app(test_settings)) as client:
        def read(i):
            page = 1 + (i * 1499) % (n // 20)
            start = perf_counter()
            response = client.get(path, params={'page': page, 'page_size': 20})
            body = response.json()
            assert response.status_code == 200 and body['total'] == n
            assert [item['candidate_id'] for item in body['items']] == list(range(20*page-19, 20*page+1))
            return (perf_counter() - start) * 1000

        read(0)
        with ThreadPoolExecutor(max_workers=8) as pool:
            times = sorted(pool.map(read, range(100)))
        print(f'150k rows, 8 clients, 100 requests: p50={times[49]:.1f}ms p95={times[94]:.1f}ms max={times[-1]:.1f}ms')
