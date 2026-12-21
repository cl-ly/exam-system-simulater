# -*- coding: utf-8 -*-
"""T01–T14 黄金用例回归测试（对应 docs/manual_dry_run.md 的人工推演）。

黄金用例来自 backend/tests/golden/T01..T14.json（golden-frozen 标签）；
任何失败都不允许改期望值，只能改引擎实现或证明推演有误。
"""
import copy
import json
import os

import pytest

from backend.app.engine import run_batches, run_full, validate_data, reject_issues, ValidationError
from backend.app.engine.results import candidate_reasons_map
from backend.app.engine.stats import plan_statistics, school_statistics

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'golden')

SIDS = ['T01', 'T02', 'T03', 'T04', 'T05', 'T06', 'T07', 'T08', 'T09', 'T10', 'T11', 'T12', 'T13', 'T14']


def load_json(fn):
    with open(os.path.join(GOLDEN, fn), encoding='utf-8') as fh:
        return json.load(fh)


def apply_ops(ds, ops):
    for op in ops or []:
        coll = op.get('collection')
        if op['op'] == 'set':
            for item in ds[coll]:
                if item.get('id') == op['id']:
                    item[op['field']] = op['value']
                    break
            else:
                raise KeyError(op)
        elif op['op'] == 'add':
            ds[coll].append(copy.deepcopy(op['value']))
        elif op['op'] == 'remove':
            ds[coll] = [x for x in ds[coll] if x.get('id') != op['id']]
        else:
            raise ValueError(op)
    return ds


def prepare(scenario):
    ds = load_json(scenario['dataset'])
    return apply_ops(ds, scenario.get('dataset_ops', []))


def run_by_mode(scenario, ds):
    run = scenario.get('run', 'FULL')
    if run == 'FULL':
        return run_full(ds, scenario.get('rule_params'))
    if run.startswith('BATCH:'):
        batches = [int(x) for x in run.split(':', 1)[1].split(',')]
        prev = None
        for b in batches:
            prev = run_batches(ds, scenario.get('rule_params'), target_batch=b, prev_state=prev)
        return prev
    raise ValueError(run)


def adm_tuples(result):
    return sorted((a['candidate_id'], a['school_id'], a['batch'], a['vol_seq'],
                   a['plan_scope'], a['ref_plan_id']) for a in result['admissions'])


def exp_tuples(expected):
    return sorted((a['candidate_id'], a['school_id'], a['batch'], a['vol_seq'],
                   a['plan_scope'], a['ref_plan_id']) for a in expected)


def transfer_matches(actual, expected):
    for k, v in expected.items():
        if actual.get(k) != v:
            return False
    return True


def assert_expected(scenario, ds, result):
    exp = scenario['expected']

    if 'admissions' in exp:
        assert adm_tuples(result) == exp_tuples(exp['admissions']), scenario['id'] + ' admissions 不符'

    if 'transfers' in exp:
        assert len(result['transfers']) == len(exp['transfers']), scenario['id'] + ' transfers 数量不符'
        for et in exp['transfers']:
            assert any(transfer_matches(at, et) for at in result['transfers']), \
                '%s transfer 缺失: %r' % (scenario['id'], et)

    if 'invariants' in exp:
        assert result['invariants'] == exp['invariants'], scenario['id'] + ' 不变量不符'

    if 'reasons' in exp:
        got = candidate_reasons_map(result, ds)
        for cid, code in exp['reasons'].items():
            assert got[int(cid)] == code, '%s c%s reason: %r != %r' % (scenario['id'], cid, got[int(cid)], code)

    if 'bands' in exp:
        got = [[b['min'], b['max']] for b in result['bands']]
        assert got == exp['bands'], scenario['id'] + ' bands 不符: %r' % (got,)

    if 'band_expect' in exp:
        for cid, band in exp['band_expect'].items():
            logged = [l['band_idx'] for l in result['logs']
                      if l['candidate_id'] == int(cid) and l.get('band_idx') is not None]
            if band is None:
                assert not logged, '%s c%s 不应进入任何梯度带' % (scenario['id'], cid)
            else:
                assert logged and logged[0] == band, \
                    '%s c%s band: %r != %r' % (scenario['id'], cid, logged[:1], band)

    for al in exp.get('assert_logs', []):
        logs = [l for l in result['logs'] if l['candidate_id'] == al['candidate_id']]
        if al.get('first_log'):
            assert logs and logs[0]['reason_code'] == al['reason_code'], \
                '%s c%s first log: %r' % (scenario['id'], al['candidate_id'], logs[:1])
            continue
        ok = any(all(l.get(k) == v for k, v in al.items() if k != 'first_log') for l in logs)
        assert ok, '%s 缺少日志 %r' % (scenario['id'], al)

    if 'plan_check' in exp:
        pc = dict(exp['plan_check'])
        pid = pc.pop('plan')
        ps = next(p for p in result['plan_states']
                  if p['plan_scope'] == 'PLAN' and p['ref_plan_id'] == pid)
        for k, v in pc.items():
            assert ps[k] == v, '%s plan %s.%s: %r != %r' % (scenario['id'], pid, k, ps[k], v)

    if 'stats_checks' in exp:
        plan_rows = {(r['plan_scope'], r['ref_plan_id']): r for r in plan_statistics(result)}
        school_rows = {r['school_id']: r for r in school_statistics(result)}
        for chk in exp['stats_checks']:
            chk = dict(chk)
            scope = chk.pop('scope')
            if scope == 'plan':
                row = plan_rows[(chk.pop('plan_scope'), chk.pop('ref_plan_id'))]
            elif scope == 'school':
                row = school_rows[chk.pop('school_id')]
            else:
                raise ValueError(scope)
            for k, v in chk.items():
                assert row.get(k) == v, '%s stats %s.%s: %r != %r' % (scenario['id'], scope, k, row.get(k), v)


@pytest.mark.parametrize('sid', [s for s in SIDS if s not in ('T11', 'T12')])
def test_golden_scenarios(sid):
    scenario = load_json(sid + '.json')
    ds = prepare(scenario)
    result = run_by_mode(scenario, ds)
    assert_expected(scenario, ds, result)


def test_golden_T12_repeatable():
    """T12：同快照同参数重复 FULL 结果一致；逐批续跑与 FULL 完全一致。"""
    scenario = load_json('T12.json')
    ds = prepare(scenario)
    a = run_full(ds, scenario.get('rule_params'))
    b = run_full(ds, scenario.get('rule_params'))
    assert adm_tuples(a) == adm_tuples(b)
    assert a['transfers'] == b['transfers']
    assert a['plan_states'] == b['plan_states']
    assert_expected(scenario, ds, a)

    prev = None
    for step in (1, 2, 3, 4):
        prev = run_batches(ds, scenario.get('rule_params'), target_batch=step, prev_state=prev)
    assert adm_tuples(prev) == adm_tuples(a)
    assert prev['transfers'] == a['transfers']
    assert prev['plan_states'] == a['plan_states']


@pytest.mark.parametrize('case', load_json('T11.json')['expected']['dirty_cases'],
                         ids=lambda c: c['id'])
def test_golden_T11_dirty_data(case):
    """T11：脏数据必须被拦截并给出对应错误码。"""
    scenario = load_json('T11.json')
    ds = prepare(scenario)
    ds = copy.deepcopy(ds)
    change = case['change']
    if change['op'] == 'rules':
        rules = {'line_min': 492, 'line_g1': 712, 'line_delta': 40,
                 'control_line_op': '>=', 'g1_mode': 'MANUAL'}
        rules[change['field']] = change['value']
        with pytest.raises(ValidationError) as ei:
            reject_issues(validate_data(ds, rules)['issues'])
    else:
        apply_ops(ds, [change])
        with pytest.raises(ValidationError) as ei:
            run_full(ds)
    codes = {i['code'] for i in ei.value.issues}
    assert case['expect_code'] in codes, '%s 期望 %s，实际 %s' % (case['id'], case['expect_code'], codes)


@pytest.mark.parametrize('sid', SIDS)
def test_golden_file_shape(sid):
    """黄金文件自身合规：有 id/title/expected，且 frozen。"""
    sc = load_json(sid + '.json')
    assert sc['id'] == sid
    assert sc['title']
    assert 'expected' in sc
    assert load_json('index.json')['frozen'] is True
