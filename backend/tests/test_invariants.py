# -*- coding: utf-8 -*-
"""不变量、边界分数、名额隔离、幂等结转、可重复运行、400 人计划切分。"""
import copy
import json
import os

import pytest

from backend.app.engine import (run_batches, run_full, build_gradient_bands,
                                 calc_auto_g1, band_of, ValidationError)
from backend.app.engine.results import candidate_reasons_map

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'golden')


def load_small():
    with open(os.path.join(GOLDEN, 'small_dataset.json'), encoding='utf-8') as fh:
        return json.load(fh)


INV_KEYS = ['unique_admission', 'no_over_capacity', 'valid_admission',
            'plan_conservation', 'stats_consistent']


def test_five_invariants_on_baseline():
    r = run_full(load_small())
    for k in INV_KEYS:
        assert r['invariants'][k] is True, k
    assert sum(p['admitted'] for p in r['plan_states']) == len(r['admissions']) == 11


def test_bands_boundary_values():
    bands = build_gradient_bands(712, 40, 492)
    assert [[b['min'], b['max']] for b in bands] == [
        [712, None], [672, 712], [632, 672], [592, 632], [552, 592], [512, 552], [492, 512]]

    # 边界：=G1 归高档，G1-1 属下一档；=L 仍有效（末档），L-1 不属于任何档（BELOW_L）
    assert band_of(712, bands, 492) == 1      # = G1
    assert band_of(711, bands, 492) == 2      # G1-1
    assert band_of(672, bands, 492) == 2      # 档下界归本档
    assert band_of(671, bands, 492) == 3
    assert band_of(492, bands, 492) == 7      # = L，末档
    assert band_of(491, bands, 492) is None   # L-1 → BELOW_L
    assert band_of(730, bands, 492) == 1
    assert band_of(810, bands, 492) == 1


def test_auto_g1_top10_percent():
    ds = load_small()
    # 16 人 → 前 10% 向上取整 = 第 2 名 = 722
    assert calc_auto_g1(ds['candidates'], 492) == 722
    r = run_full(ds, {'g1_mode': 'AUTO_TOP10'})
    assert r['rule_params']['line_g1'] == 722
    assert all(r['invariants'].values())


def test_control_line_boundary_ge_vs_gt():
    ds = load_small()
    # 默认 >=：492 分的马宁达到控制线 492，可被第四批录取
    r_ge = run_full(ds)
    assert any(a['candidate_id'] == 15 for a in r_ge['admissions'])
    # 改为 >：492 分不再满足 492，SKIP BELOW_CONTROL，其余结果不变
    r_gt = run_full(ds, {'control_line_op': '>'})
    assert not any(a['candidate_id'] == 15 for a in r_gt['admissions'])
    assert candidate_reasons_map(r_gt, ds)[15] == 'BELOW_CONTROL'
    assert len(r_gt['admissions']) == len(r_ge['admissions']) - 1
    assert all(r_gt['invariants'].values())


def _isolation_dataset():
    return {
        'schools': [
            {'id': 1, 'code': 'J1', 'name': '初中1', 'type': 'JUNIOR', 'unified_batch': None, 'self_recruit_flag': False},
            {'id': 2, 'code': 'J2', 'name': '初中2', 'type': 'JUNIOR', 'unified_batch': None, 'self_recruit_flag': False},
            {'id': 3, 'code': 'H1', 'name': '高中1', 'type': 'HIGH', 'unified_batch': 3, 'self_recruit_flag': False},
        ],
        'candidates': [
            {'id': 1, 'year': 2026, 'exam_no': 'A1', 'name': '甲', 'junior_id': 2, 'total_score': 720, 'tie_seq': 1},
            {'id': 2, 'year': 2026, 'exam_no': 'A2', 'name': '乙', 'junior_id': 1, 'total_score': 700, 'tie_seq': 1},
        ],
        'plans': [
            {'id': 1, 'year': 2026, 'school_id': 3, 'batch': 2, 'category': 'QUOTA_POOL', 'initial_quota': 2, 'control_line': 492},
            {'id': 2, 'year': 2026, 'school_id': 3, 'batch': 3, 'category': 'UNIFIED', 'initial_quota': 1, 'control_line': 492},
        ],
        'quota_allocations': [
            {'id': 1, 'year': 2026, 'plan_id': 1, 'school_id': 3, 'junior_id': 1, 'initial_quota': 1},
            {'id': 2, 'year': 2026, 'plan_id': 1, 'school_id': 3, 'junior_id': 2, 'initial_quota': 1},
        ],
        'qualifications': [],
        'volunteers': [
            {'id': 1, 'year': 2026, 'candidate_id': 1, 'batch': 2, 'seq': 1, 'target_school_id': 3},
            {'id': 2, 'year': 2026, 'candidate_id': 2, 'batch': 2, 'seq': 1, 'target_school_id': 3},
        ],
    }


def test_quota_isolation_by_junior():
    """第二批名额按 (school_id, junior_id) 隔离：不同初中各用各自的池子，互不挤占。"""
    ds = _isolation_dataset()
    r = run_full(ds)
    assert all(r['invariants'].values())
    adm = {a['candidate_id']: a for a in r['admissions']}
    assert set(adm) == {1, 2}
    # 甲(J2) 用 J2 的名额池 → allocation id 2；乙(J1) 用 J1 的池 → id 1
    assert adm[1]['plan_scope'] == 'QUOTA_ALLOC' and adm[1]['ref_plan_id'] == 2
    assert adm[2]['plan_scope'] == 'QUOTA_ALLOC' and adm[2]['ref_plan_id'] == 1

    # 若 J2 没有名额：甲即使 720 分也不能用 J1 的池 → NOT_IN_POOL
    ds2 = copy.deepcopy(ds)
    ds2['quota_allocations'] = [q for q in ds2['quota_allocations'] if q['id'] != 2]
    r2 = run_full(ds2)
    assert not any(a['candidate_id'] == 1 for a in r2['admissions'])
    logs_c1_b2 = [l for l in r2['logs'] if l['candidate_id'] == 1 and l['batch'] == 2]
    assert logs_c1_b2 and logs_c1_b2[0]['reason_code'] == 'NOT_IN_POOL'


def test_rollover_is_idempotent():
    """结转只发生一次：第 1 批后 plan3 有效名额 = 1 + 1 = 2，不因续跑重复累加。"""
    ds = load_small()
    r1 = run_batches(ds, None, target_batch=1)
    roll = [t for t in r1['transfers'] if t['reason'] == 'BATCH1_ROLLOVER']
    assert len(roll) == 1 and roll[0]['amount'] == 1
    ps3 = next(p for p in r1['plan_states'] if p['plan_scope'] == 'PLAN' and p['ref_plan_id'] == 3)
    assert ps3['transferred_in'] == 1 and ps3['effective'] == 2

    # 用同一父快照重复跑第 2 批：结果一致（幂等），不会二次结转
    r2a = run_batches(ds, None, target_batch=2, prev_state=r1)
    r2b = run_batches(ds, None, target_batch=2, prev_state=r1)
    assert r2a['transfers'] == r2b['transfers']
    assert len([t for t in r2a['transfers'] if t['reason'] == 'BATCH1_ROLLOVER']) == 1
    ps3b = next(p for p in r2a['plan_states'] if p['plan_scope'] == 'PLAN' and p['ref_plan_id'] == 3)
    assert ps3b['transferred_in'] == 1 and ps3b['effective'] == 2

    # 逐批跑完全程后，第一批结转仍只有一笔
    prev = r1
    for step in (2, 3, 4):
        prev = run_batches(ds, None, target_batch=step, prev_state=prev)
    assert len([t for t in prev['transfers'] if t['reason'] == 'BATCH1_ROLLOVER']) == 1
    assert all(prev['invariants'].values())


def test_repeatable_runs():
    ds = load_small()
    a = run_full(copy.deepcopy(ds))
    b = run_full(copy.deepcopy(ds))
    assert a['admissions'] == b['admissions']
    assert a['transfers'] == b['transfers']
    assert a['plan_states'] == b['plan_states']
    assert a['logs'] == b['logs']


@pytest.mark.parametrize('rules', [
    None,
    {'control_line_op': '>'},
    {'line_g1': 700},
    {'line_g1': 700, 'line_delta': 30},
    {'line_min': 400, 'line_g1': 712},
    {'g1_mode': 'AUTO_TOP10'},
])
def test_invariants_hold_under_rule_variants(rules):
    r = run_full(load_small(), rules)
    for k in INV_KEYS:
        assert r['invariants'][k] is True, (rules, k)


def _plan_split_dataset(total=400):
    """任务书第 1 页口径：某第三批高中总计划 400 人 → 自招 40 / 名额分配 200 / 统招 160。"""
    self_q = total * 10 // 100      # 40
    quota_q = total * 50 // 100     # 200
    uni_q = total - self_q - quota_q  # 160
    schools = [
        {'id': 1, 'code': 'J1', 'name': '初中1', 'type': 'JUNIOR', 'unified_batch': None, 'self_recruit_flag': False},
        {'id': 2, 'code': 'H1', 'name': '第三批高中', 'type': 'HIGH', 'unified_batch': 3, 'self_recruit_flag': True},
    ]
    n = total
    candidates = [{'id': i, 'year': 2026, 'exam_no': '2026%04d' % i, 'name': '考生%d' % i,
                   'junior_id': 1, 'total_score': 700, 'tie_seq': i} for i in range(1, n + 1)]
    plans = [
        {'id': 1, 'year': 2026, 'school_id': 2, 'batch': 1, 'category': 'SELF',
         'initial_quota': self_q, 'control_line': 492},
        {'id': 2, 'year': 2026, 'school_id': 2, 'batch': 2, 'category': 'QUOTA_POOL',
         'initial_quota': quota_q, 'control_line': 492},
        {'id': 3, 'year': 2026, 'school_id': 2, 'batch': 3, 'category': 'UNIFIED',
         'initial_quota': uni_q, 'control_line': 492},
    ]
    quota_allocations = [{'id': 1, 'year': 2026, 'plan_id': 2, 'school_id': 2,
                          'junior_id': 1, 'initial_quota': quota_q}]
    qualifications = [{'id': i, 'year': 2026, 'candidate_id': i, 'school_id': 2,
                       'status': 'PASS', 'rank': i} for i in range(1, n + 1)]
    volunteers = []
    vid = 0
    for i in range(1, n + 1):
        for b in (1, 2, 3):
            vid += 1
            volunteers.append({'id': vid, 'year': 2026, 'candidate_id': i, 'batch': b,
                               'seq': 1, 'target_school_id': 2})
    return {'schools': schools, 'candidates': candidates, 'plans': plans,
            'quota_allocations': quota_allocations, 'qualifications': qualifications,
            'volunteers': volunteers}


def test_400_candidates_plan_split():
    """任务书第 1 页：第三批高中总计划 400 人 → 自招 40 / 名额分配 200 / 统招 160 的比例切分。

    10% / 50% / 40%：400 * 10% = 40（第1批 SELF），400 * 50% = 200（第2批名额分配池），
    400 * 40% = 160（第3批统招）。400 名考生按三轮依次录满 40 + 200 + 160 = 400。
    """
    total = 400
    self_q, quota_q, uni_q = total * 10 // 100, total * 50 // 100, total * 40 // 100
    assert (self_q, quota_q, uni_q) == (40, 200, 160)

    ds = _plan_split_dataset(total)
    r = run_full(ds)
    assert all(r['invariants'].values())

    states = r['plan_states']
    p1 = next(p for p in states if p['plan_scope'] == 'PLAN' and p['ref_plan_id'] == 1)
    p3 = next(p for p in states if p['plan_scope'] == 'PLAN' and p['ref_plan_id'] == 3)
    alloc = next(p for p in states if p['plan_scope'] == 'QUOTA_ALLOC')

    # 1) 计划切分：400 → 40 / 200 / 160，合计 400
    assert (p1['batch'], p1['initial']) == (1, self_q) == (1, 40)
    assert (alloc['batch'], alloc['initial'], alloc['junior_id']) == (2, quota_q, 1) == (2, 200, 1)
    assert (p3['batch'], p3['initial']) == (3, uni_q) == (3, 160)
    assert p1['initial'] + alloc['initial'] + p3['initial'] == total == 400

    # 2) 三轮按比例切分录满：40 / 200 / 160
    by_batch = {1: 0, 2: 0, 3: 0}
    for a in r['admissions']:
        by_batch[a['batch']] += 1
    assert by_batch == {1: 40, 2: 200, 3: 160}
    assert len(r['admissions']) == total == len(ds['candidates'])

    # 3) 各池名额用尽、无人剩余
    assert (p1['admitted'], p1['remain']) == (self_q, 0)
    assert (alloc['admitted'], alloc['remain']) == (quota_q, 0)
    assert (p3['admitted'], p3['remain']) == (uni_q, 0)

    # 4) 第一批录 rank 1~40，第二批录 41~240（tie_seq 升序），第三批录 241~400
    assert {a['candidate_id'] for a in r['admissions'] if a['batch'] == 1} == set(range(1, 41))
    assert {a['candidate_id'] for a in r['admissions'] if a['batch'] == 2} == set(range(41, 241))
    assert {a['candidate_id'] for a in r['admissions'] if a['batch'] == 3} == set(range(241, 401))

    reasons = candidate_reasons_map(r, ds)
    assert all(v is None for v in reasons.values())


def test_resume_rejects_rule_change():
    """续跑时修改规则参数应抛 ValidationError（RULES_CHANGED），不得静默沿用父参数。"""
    ds = load_small()
    r1 = run_batches(ds, None, target_batch=1)
    with pytest.raises(ValidationError) as ei:
        run_batches(ds, {'line_g1': 700}, target_batch=2, prev_state=r1)
    assert 'RULES_CHANGED' in {i['code'] for i in ei.value.issues}

    # 传入与父运行完全一致的规则（resolved 后相同）允许续跑
    r1b = run_batches(ds, {'line_g1': 700}, target_batch=1)
    r2b = run_batches(ds, {'line_g1': 700}, target_batch=2, prev_state=r1b)
    assert r2b['completed_batch'] == 2
    assert r2b['rule_params']['line_g1'] == 700

    # 不传 raw 参数 → 沿用父参数，允许
    r2c = run_batches(ds, None, target_batch=2, prev_state=r1)
    assert r2c['completed_batch'] == 2


def test_batch_transition_guard():
    """拦截越界、跳批、回退批次及对已完成运行的续跑。"""
    ds = load_small()

    def code_of(fn):
        with pytest.raises(ValidationError) as ei:
            fn()
        return {i['code'] for i in ei.value.issues}

    # 越界
    for bad in (0, 5, -1, None):
        assert 'INVALID_BATCH' in code_of(lambda bad=bad: run_batches(ds, None, target_batch=bad))
    # 首次运行跳批（只允许 1 或 FULL=4）
    for bad in (2, 3):
        assert 'INVALID_BATCH' in code_of(lambda bad=bad: run_batches(ds, None, target_batch=bad))

    r1 = run_batches(ds, None, target_batch=1)
    # 回退 / 跳批
    for bad in (1, 3, 4):
        assert 'INVALID_BATCH' in code_of(
            lambda bad=bad: run_batches(ds, None, target_batch=bad, prev_state=r1))
    # 正常下一批可跑
    r2 = run_batches(ds, None, target_batch=2, prev_state=r1)
    assert r2['completed_batch'] == 2
    # 顺序跑完 3、4
    r3 = run_batches(ds, None, target_batch=3, prev_state=r2)
    r4 = run_batches(ds, None, target_batch=4, prev_state=r3)
    assert r4['completed_batch'] == 4
    # 已完成运行的续跑
    assert 'INVALID_BATCH' in code_of(lambda: run_batches(ds, None, target_batch=4, prev_state=r4))


def test_statistics_wu_and_last_admitted():
    """统计口径：无人录取返回 null；最低录取分 ≠ 末位考生总分（T01 的 H1：711 vs 718）。"""
    from backend.app.engine.stats import plan_statistics, school_statistics
    ds = load_small()
    r = run_full(ds)
    schools = {x['school_id']: x for x in school_statistics(r)}
    h1 = schools[3]
    assert h1['min_score'] == 711
    assert h1['min_score_tie_rank'] == 1
    assert h1['admitted_count'] == 5
    assert h1['last_admitted'] == {
        'candidate_id': 3, 'total_score': 718, 'vol_order': 1,
        'tie_rank': 1, 'admit_order': 6, 'plan_admit_order': 2,
    }
    assert h1['min_score'] != h1['last_admitted']['total_score']

    plans = {(x['plan_scope'], x['ref_plan_id']): x for x in plan_statistics(r)}
    q4 = plans[('QUOTA_ALLOC', 4)]
    assert q4['admitted_count'] == 0
    assert q4['min_score'] is None
    assert q4['min_score_tie_rank'] is None
    assert q4['last_admitted'] is None


def test_validation_issue_reports_record_index_and_id():
    """validation.py：issue 带具体记录位置（row/entity/id），不再是固定的 row:0。"""
    from backend.app.engine import validate_data
    ds = load_small()
    ds['candidates'][0]['total_score'] = 850
    rep = validate_data(ds)
    it = next(i for i in rep['issues'] if i['code'] == 'INVALID_SCORE')
    assert (it['row'], it['entity'], it['id']) == (1, 'candidates', 1)

    ds = load_small()
    ds['volunteers'].append({'id': 99, 'year': 2026, 'candidate_id': 4, 'batch': 3,
                             'seq': 3, 'target_school_id': 4})
    rep = validate_data(ds)
    it = next(i for i in rep['issues'] if i['code'] == 'VOLUNTEER_GAP')
    assert (it['row'], it['entity'], it['id']) == (len(ds['volunteers']), 'volunteers', 99)


def test_rollover_duplicate_guard():
    """rollover.py 显式防重：源计划 transferred_out 非 0 时再次结转必须报错。"""
    from backend.app.engine.runner import Sim
    from backend.app.engine.rollover import _assert_transfer_allowed, TransferError
    ds = load_small()
    r1 = run_batches(ds, None, target_batch=1)
    assert [t['reason'] for t in r1['transfers']] == ['BATCH1_ROLLOVER']
    sim = Sim(ds, r1['rule_params'], r1)
    p1 = next(p for p in sim.plan_states if p['plan_scope'] == 'PLAN' and p['ref_plan_id'] == 1)
    assert p1['transferred_out'] == 1
    with pytest.raises(TransferError):
        _assert_transfer_allowed(sim, p1, 1, 'BATCH1_ROLLOVER')
    keys = [(t['reason'], t['source_plan_scope'], t['source_plan_id']) for t in r1['transfers']]
    assert len(keys) == len(set(keys))

    rfull = run_full(ds)
    keys = [(t['reason'], t['source_plan_scope'], t['source_plan_id']) for t in rfull['transfers']]
    assert len(keys) == len(set(keys)) == 2
