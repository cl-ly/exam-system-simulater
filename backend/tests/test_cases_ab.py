# -*- coding: utf-8 -*-
"""高分滑档 A/B 对照用例（仅改指定考生志愿后重跑）。

案例一：同梯度低分第 1 志愿先录，导致高分第 2 志愿滑档（林乙 710 vs 陈甲 690，H2 只招 1 人）
案例二：高分无保底全批滑档（周悦 715），补填第四批保底志愿后录取
"""
import copy
import json
import os

import pytest

from backend.app.engine import run_full
from backend.app.engine.results import candidate_reasons_map

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'golden')


def load_small():
    with open(os.path.join(GOLDEN, 'small_dataset.json'), encoding='utf-8') as fh:
        return json.load(fh)


def adm_map(result):
    return {a['candidate_id']: a for a in result['admissions']}


# ---------------------------------------------------------------------------
# 案例一：同梯度内，低分者的第 1 志愿先占满名额 → 高分者的第 2 志愿滑档
# ---------------------------------------------------------------------------

def test_case1_before_gaofen_slides_to_second_choice():
    """A 组（原志愿）：林乙 710 第1志愿 H1(广雅)、第2志愿 H2(执信)；陈甲 690 第1志愿 H2。
    H2 第3批只招 1 人：同梯度内陈甲以第 1 志愿先被检索 → 录满；林乙到第 2 志愿时已 QUOTA_FULL。"""
    r = run_full(load_small())
    by = adm_map(r)
    assert 7 not in by, '林乙（710）在 A 组应滑档'
    assert 8 in by and by[8]['school_id'] == 4 and by[8]['batch'] == 3, '陈甲（690）应录 H2'

    reasons = candidate_reasons_map(r, load_small())
    assert reasons[7] == 'QUOTA_FULL'
    logs7 = [l for l in r['logs'] if l['candidate_id'] == 7 and l['action'] == 'SKIP']
    assert all(l['reason_code'] == 'QUOTA_FULL' for l in logs7)
    assert any(l['vol_seq'] == 2 and l['school_id'] == 4 for l in logs7), '林乙第2志愿 H2 应为 QUOTA_FULL'


def test_case1_after_moving_h2_to_first_choice():
    """B 组（仅改林乙志愿）：把 H2 提到第 1 志愿、H1 降到第 2 志愿 → 林乙被录，陈甲转为未录。"""
    ds = load_small()
    # 林乙（c7）第3批志愿：id11 = seq1→H1(3)，id12 = seq2→H2(4)；对调目标学校
    for v in ds['volunteers']:
        if v['id'] == 11:
            v['target_school_id'] = 4
        elif v['id'] == 12:
            v['target_school_id'] = 3

    r = run_full(ds)
    by = adm_map(r)
    assert 7 in by, '调整志愿后林乙应被录取'
    assert by[7]['school_id'] == 4 and by[7]['batch'] == 3 and by[7]['vol_seq'] == 1
    assert 8 not in by, '陈甲被挤掉，应转为未录'
    assert candidate_reasons_map(r, ds)[8] == 'QUOTA_FULL'

    base = adm_map(run_full(load_small()))
    assert set(base) - set(by) == {8}
    assert set(by) - set(base) == {7}
    # 除 c7/c8 外的其他考生结果不受影响（admit_order 流水号可能顺延，不比较）
    for cid in set(base) & set(by):
        if cid in (7, 8):
            continue
        assert {k: v for k, v in base[cid].items() if k != 'admit_order'} == \
               {k: v for k, v in by[cid].items() if k != 'admit_order'}
    assert all(r['invariants'].values())


# ---------------------------------------------------------------------------
# 案例二：高分无保底，全批滑档；补填第四批保底后录取
# ---------------------------------------------------------------------------

def test_case2_before_gaofen_no_safety_slides_all_batches():
    """A 组：周悦 715 只在第三批填了 H1 一个志愿（H1 第3批仅 1 个名额，被 722/718 先占）。"""
    ds = load_small()
    c4 = next(c for c in ds['candidates'] if c['id'] == 4)
    assert c4['total_score'] == 715
    r = run_full(ds)
    assert 4 not in adm_map(r)
    assert candidate_reasons_map(r, ds)[4] == 'QUOTA_FULL'
    # 周悦只有第 3 批志愿（无任何保底）
    vols = [v for v in ds['volunteers'] if v['candidate_id'] == 4]
    assert {v['batch'] for v in vols} == {3}


def test_case2_after_adding_batch4_safety_choice():
    """B 组（仅给周悦补一个第四批志愿 H3）：重跑后周悦在第四批被录，其余考生不受影响。"""
    ds = load_small()
    ds['volunteers'].append({'id': 22, 'year': 2026, 'candidate_id': 4, 'batch': 4,
                             'seq': 1, 'target_school_id': 5})
    r = run_full(ds)
    by = adm_map(r)
    assert 4 in by, '补填第四批保底后周悦应被录取'
    assert by[4]['school_id'] == 5 and by[4]['batch'] == 4 and by[4]['vol_seq'] == 1
    # 第四批 H3 原计划 3 人：周悦(715) + 徐畅(552) + 马宁(492) 全部录取，名额刚好用完
    assert by[14]['school_id'] == 5 and by[15]['school_id'] == 5
    ps7 = next(p for p in r['plan_states'] if p['plan_scope'] == 'PLAN' and p['ref_plan_id'] == 7)
    assert ps7['admitted'] == 3 and ps7['remain'] == 0
    assert all(r['invariants'].values())

    base = adm_map(run_full(load_small()))
    assert set(by) - set(base) == {4}
    for cid in base:
        # admit_order 是录取流水号，新增一名录取者后其后序号会顺延，不参与比较
        assert {k: v for k, v in base[cid].items() if k != 'admit_order'} == \
               {k: v for k, v in by[cid].items() if k != 'admit_order'}
    assert len(r['admissions']) == len(base) + 1
