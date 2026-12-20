# -*- coding: utf-8 -*-
"""成员 1：参数校验与续跑快照一致性（Issue #6 P1）。"""
import copy
import json
import os

import pytest

from backend.app.engine import (ValidationError, compute_data_version,
                                run_batches, run_full)
from backend.app.engine.rollover import TransferError
from backend.app.engine.runner import resolve_rule_params

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'golden')


def load_small():
    with open(os.path.join(GOLDEN, 'small_dataset.json'), encoding='utf-8') as fh:
        return json.load(fh)


@pytest.mark.parametrize('raw,code', [
    ({'line_min': 'abc'}, 'INVALID_L'),
    ({'line_min': None}, 'INVALID_L'),
    ({'line_min': True}, 'INVALID_L'),
    ({'line_g1': 'abc'}, 'INVALID_G1'),
    ({'line_delta': 'abc'}, 'INVALID_DELTA'),
    ({'control_line_op': '='}, 'INVALID_OP'),
    ({'g1_mode': 'AUTO'}, 'INVALID_MODE'),
])
def test_resolve_rule_params_reports_validation_error(raw, code):
    ds = load_small()
    with pytest.raises(ValidationError) as ei:
        resolve_rule_params(ds, raw)
    assert code in {i['code'] for i in ei.value.issues}


def test_run_full_invalid_param_raises_validation_error():
    with pytest.raises(ValidationError) as ei:
        run_full(load_small(), {'line_min': 'abc'})
    assert 'INVALID_L' in {i['code'] for i in ei.value.issues}


def test_data_version_is_stable_and_content_sensitive():
    ds = load_small()
    a = run_full(copy.deepcopy(ds))
    b = run_full(copy.deepcopy(ds))
    assert isinstance(a['data_version'], str) and len(a['data_version']) == 64
    assert a['data_version'] == b['data_version']

    changed = copy.deepcopy(ds)
    changed['candidates'][0]['total_score'] -= 1
    assert run_full(changed)['data_version'] != a['data_version']


def test_resume_rejects_changed_snapshot():
    ds = load_small()
    r1 = run_batches(ds, None, target_batch=1)
    changed = copy.deepcopy(ds)
    changed['candidates'][0]['total_score'] -= 1
    with pytest.raises(ValidationError) as ei:
        run_batches(changed, None, target_batch=2, prev_state=r1)
    assert 'DATA_VERSION_MISMATCH' in {i['code'] for i in ei.value.issues}


def test_resume_same_snapshot_succeeds():
    ds = load_small()
    r1 = run_batches(ds, None, target_batch=1)
    r2 = run_batches(ds, None, target_batch=2, prev_state=r1)
    assert r2['completed_batch'] == 2
    assert r2['data_version'] == r1['data_version']


@pytest.mark.parametrize('tamper', ['score', 'volunteer'])
def test_resume_rejects_tampered_snapshot_with_stale_data_version(tamper):
    """保留调用方 data_version 字段，改成绩或志愿仍必须被续跑拦截。"""
    ds = load_small()
    ds['data_version'] = compute_data_version(ds)
    r1 = run_batches(ds, None, target_batch=1)
    changed = copy.deepcopy(ds)
    if tamper == 'score':
        changed['candidates'][0]['total_score'] -= 1
    else:
        changed['volunteers'][0]['target_school_id'] = 4
    with pytest.raises(ValidationError) as ei:
        run_batches(changed, None, target_batch=2, prev_state=r1)
    assert 'DATA_VERSION_MISMATCH' in {i['code'] for i in ei.value.issues}

    # 原始快照仍可正常续跑
    r2 = run_batches(ds, None, target_batch=2, prev_state=r1)
    assert r2['completed_batch'] == 2


def test_resume_rejects_duplicate_transfer_logs():
    ds = load_small()
    r1 = run_batches(ds, None, target_batch=1)
    assert len(r1['transfers']) == 1
    r1['transfers'].append(r1['transfers'][0].copy())
    with pytest.raises(TransferError):
        run_batches(ds, None, target_batch=2, prev_state=r1)


def test_full_run_has_two_transfers():
    result = run_full(load_small())
    assert len(result['transfers']) == 2


def test_below_l_log_order_matches_full_and_batches():
    """移除 16 号第一批志愿后，FULL 与逐批的 BELOW_L 记录时机一致。"""
    ds = load_small()
    ds['volunteers'] = [v for v in ds['volunteers']
                        if not (v['candidate_id'] == 16 and v['batch'] == 1)]
    full = run_full(copy.deepcopy(ds))
    prev = None
    for batch in (1, 2, 3, 4):
        prev = run_batches(copy.deepcopy(ds), None, target_batch=batch, prev_state=prev)
    assert full['logs'] == prev['logs']
    assert full['admissions'] == prev['admissions']
    assert full['plan_states'] == prev['plan_states']
    assert full['transfers'] == prev['transfers']
    below = [i for i, log in enumerate(full['logs'])
             if log['candidate_id'] == 16 and log['reason_code'] == 'BELOW_L']
    assert below == [1]
