# -*- coding: utf-8 -*-
"""回归：五条不变量漏报与引擎/预检口径不一致（成员 1 审计修复）。"""
import copy
import json
from pathlib import Path

import pytest

from app.engine import run_full
from app.engine.invariants import check_invariants
from app.engine.runner import Sim
from app.schemas.run import RuleParamsIn
from app.services.engine_port import EngineRuleParams, SnapshotDataset
from app.services.team_engine import engine_issues
from app.services.validation_service import validate_dataset

GOLDEN = Path(__file__).with_name('golden') / 'small_dataset.json'


def _small():
    return json.loads(GOLDEN.read_text(encoding='utf-8'))


def _api_shape(data):
    """把引擎快照字段名换成 API 字段名。"""
    data = copy.deepcopy(data)
    for school in data['schools']:
        school['school_type'] = school.pop('type')
    for plan in data['plans']:
        plan['category'] = {1: 'SELF_ENROLL', 2: 'QUOTA'}.get(plan['batch'], 'UNIFIED')
    for candidate in data['candidates']:
        candidate['tie_rank'] = candidate.pop('tie_seq')
    for qualification in data['qualifications']:
        qualification['qualified'] = qualification.pop('status') == 'PASS'
        qualification['assess_rank'] = qualification.pop('rank')
    for volunteer in data['volunteers']:
        volunteer['vol_order'] = volunteer.pop('seq')
    return data


def _sim(data=None):
    data = data or _small()
    result = run_full(data)
    return result, Sim(data, result['rule_params'], result)


def _parity(data):
    dataset = SnapshotDataset(year=2026, **data)
    rules = RuleParamsIn()
    report = validate_dataset(dataset, rules)
    issues = engine_issues(dataset, EngineRuleParams())
    return report.valid, not issues


def test_stats_consistent_catches_per_plan_detail_mismatch():
    """旧实现只比对全局合计：同校/跨校挪动录取数后总量不变，旧检查仍全绿。"""
    result, sim = _sim()
    plan3 = next(p for p in sim.plan_states if p['plan_scope'] == 'PLAN' and p['ref_plan_id'] == 3)
    plan7 = next(p for p in sim.plan_states if p['plan_scope'] == 'PLAN' and p['ref_plan_id'] == 7)
    plan3['admitted'] -= 1
    plan3['remain'] += 1
    plan7['admitted'] += 1
    plan7['remain'] -= 1

    inv = check_invariants(sim)
    assert inv['unique_admission'] is True
    assert inv['no_over_capacity'] is True
    assert inv['valid_admission'] is True
    assert inv['plan_conservation'] is True
    assert inv['stats_consistent'] is False


def test_no_over_capacity_catches_negative_remain_and_transfer_ledger():
    """第一批结转后 source.remain 被篡改为负，旧检查仍可能通过。"""
    result, sim = _sim()
    plan1 = next(p for p in sim.plan_states if p['plan_scope'] == 'PLAN' and p['ref_plan_id'] == 1)
    plan3 = next(p for p in sim.plan_states if p['plan_scope'] == 'PLAN' and p['ref_plan_id'] == 3)
    plan1['admitted'] += 1
    plan1['remain'] -= 1
    plan3['admitted'] -= 1
    plan3['remain'] += 1

    inv = check_invariants(sim)
    assert inv['no_over_capacity'] is False
    assert inv['plan_conservation'] is False


def test_valid_admission_catches_admission_score_and_batch_plan_mismatch():
    """旧检查只核对考生总分、而不核对录取记录的 score/batch 与记录归属。"""
    result, sim = _sim()
    admission = next(a for a in sim.admissions if a['candidate_id'] == 1)
    admission['score'] += 1
    assert check_invariants(sim)['valid_admission'] is False

    result, sim = _sim()
    admission = next(a for a in sim.admissions if a['candidate_id'] == 1)
    # 考生 1 同时填了第一批和第三批，旧检查会通过“第三批志愿存在”的校验。
    admission['batch'] = 3
    assert check_invariants(sim)['valid_admission'] is False


def test_plan_conservation_checks_transfer_ledger_duplicates():
    result, sim = _sim()
    sim.transfers.append(dict(sim.transfers[0]))
    inv = check_invariants(sim)
    assert inv['plan_conservation'] is False


def test_unique_admission_checks_admit_order_uniqueness():
    result, sim = _sim()
    sim.admissions[1]['admit_order'] = sim.admissions[0]['admit_order']
    assert check_invariants(sim)['unique_admission'] is False


@pytest.mark.parametrize('name,mutate,expected_valid', [
    ('zero_quota_allocation', lambda d: d['quota_allocations'][0].update(initial_quota=0), False),
    ('missing_school_name', lambda d: d['schools'][0].update(name=''), False),
    ('missing_candidate_name', lambda d: d['candidates'][0].update(name=''), False),
    ('self_flag_false_with_batch1', lambda d: next(
        s for s in d['schools']
        if s['id'] == next(p['school_id'] for p in d['plans'] if p['batch'] == 1)
    ).update(self_recruit_flag=False), False),
    ('fail_qualification_rank_zero', lambda d: d['qualifications'][0].update(
        qualified=False, assess_rank=0), False),
    ('missing_plan_control_line', lambda d: d['plans'][0].update(control_line=None), True),
    ('plan_category_none', lambda d: d['plans'][0].update(category=None), True),
    ('plan_category_engine_alias', lambda d: d['plans'][0].update(category='SELF'), True),
    ('duplicate_school_id', lambda d: d['schools'].append(dict(d['schools'][0])), False),
    ('empty_candidates', lambda d: d.update(candidates=[]), False),
])
def test_engine_and_precheck_agree_on_audit_cases(name, mutate, expected_valid):
    data = _api_shape(_small())
    mutate(data)
    engine_valid, precheck_valid = _parity(data)
    assert engine_valid == precheck_valid, name
    assert engine_valid is expected_valid, name


def test_engine_and_precheck_agree_on_engine_shaped_data():
    data = _small()
    engine_valid, precheck_valid = _parity(data)
    assert engine_valid == precheck_valid is True


def test_alias_precedence_when_both_api_and_engine_fields_exist():
    """同时存在 API 与引擎字段时，预检与引擎都必须以 API 字段为准。"""
    data = _small()
    for school in data['schools']:
        school['school_type'] = school['type']
    for plan in data['plans']:
        plan['category'] = {1: 'SELF_ENROLL', 2: 'QUOTA'}.get(plan['batch'], 'UNIFIED')
    for candidate in data['candidates']:
        candidate['tie_rank'] = candidate['tie_seq']
    for qualification in data['qualifications']:
        qualification['qualified'] = qualification['status'] == 'PASS'
        qualification['assess_rank'] = qualification['rank']
    for volunteer in data['volunteers']:
        volunteer['vol_order'] = volunteer['seq']

    cases = [
        lambda d: d['candidates'][0].update(tie_rank=0),
        lambda d: d['volunteers'][0].update(vol_order=0),
        lambda d: d['qualifications'][0].update(assess_rank=0),
        lambda d: d['qualifications'][0].update(qualified='yes'),
        lambda d: d['schools'][2].update(school_type='BAD'),
        lambda d: d['plans'][0].update(category='UNIFIED'),
    ]
    for mutate in cases:
        candidate = copy.deepcopy(data)
        mutate(candidate)
        engine_valid, precheck_valid = _parity(candidate)
        assert engine_valid == precheck_valid is False


def test_engine_accepts_api_aliases_without_changing_admissions():
    engine_data = _small()
    api_data = _api_shape(_small())
    for plan in api_data['plans']:
        plan.pop('category', None)
        plan['control_line'] = None
    engine_result = run_full(engine_data)
    api_result = run_full(api_data)
    assert all(api_result['invariants'].values())
    assert sorted((a['candidate_id'], a['school_id'], a['batch'], a['vol_seq'])
                  for a in engine_result['admissions']) == sorted(
        (a['candidate_id'], a['school_id'], a['batch'], a['vol_seq'])
        for a in api_result['admissions'])


def test_no_over_capacity_catches_admission_moved_onto_full_plan():
    result, sim = _sim()
    adm8 = next(a for a in sim.admissions if a['candidate_id'] == 8)
    adm8['ref_plan_id'] = 3
    inv = check_invariants(sim)
    assert inv['no_over_capacity'] is False
    assert inv['valid_admission'] is False
    assert inv['stats_consistent'] is False


def test_invariants_handle_malformed_none_fields_without_crash():
    result, sim = _sim()
    sim.plan_states[0]['remain'] = None
    inv = check_invariants(sim)
    assert inv['no_over_capacity'] is False
    assert inv['plan_conservation'] is False
    assert inv['stats_consistent'] is False


def test_empty_school_type_precedes_engine_type():
    data = _small()
    data['schools'][0]['school_type'] = ''
    precheck_valid, engine_valid = _parity(data)
    assert precheck_valid is False and engine_valid is False


def test_missing_id_reports_invalid_id_without_keyerror():
    data = _api_shape(_small())
    data['schools'][0].pop('id')
    precheck_valid, engine_valid = _parity(data)
    assert precheck_valid is False and engine_valid is False
