# -*- coding: utf-8 -*-
"""核心排序规则定向回归（评审：补强关键测试）。

现有黄金夹具里，同分序号恰好与输入顺序丶总分顺序一致，因此两类改错仍能全绿：
  1) 丢掉 tie_seq（只按总分排序）——同分两人谁先录由输入顺序决定；
  2) 先 tie_seq 再总分——低分但 tie_seq 小的人会挤掉高分考生；
  3) 删掉第一批的 eligible.sort(key=rank) ——自招合格名单的输入顺序刚好是名次顺序。

本文件只新增独立小夹具，不改既有黄金期望与既有测试。
"""
from backend.app.engine import run_full


def _base(candidates, volunteers, plans, qualifications=None, self_recruit=False):
    return {
        'schools': [
            {'id': 1, 'code': 'J1', 'name': '初中1', 'type': 'JUNIOR', 'unified_batch': None,
             'self_recruit_flag': False},
            {'id': 2, 'code': 'H1', 'name': '高中1', 'type': 'HIGH', 'unified_batch': 3,
             'self_recruit_flag': self_recruit},
        ],
        'candidates': candidates,
        'plans': plans,
        'quota_allocations': [],
        'qualifications': qualifications or [],
        'volunteers': volunteers,
    }


def _cand(cid, exam_no, total_score, tie_seq, name):
    return {'id': cid, 'year': 2026, 'exam_no': exam_no, 'name': name, 'junior_id': 1,
            'total_score': total_score, 'tie_seq': tie_seq}


def _batch3_plan():
    return {'id': 1, 'year': 2026, 'school_id': 2, 'batch': 3, 'category': 'UNIFIED',
            'initial_quota': 1, 'control_line': 492}


def _vols():
    return [{'id': 1, 'year': 2026, 'candidate_id': 1, 'batch': 3, 'seq': 1, 'target_school_id': 2},
            {'id': 2, 'year': 2026, 'candidate_id': 2, 'batch': 3, 'seq': 1, 'target_school_id': 2}]


def test_batch234_higher_score_beats_smaller_tie_seq():
    """同梯同池：总分高者先录，tie_seq 只在总分相同时起作用（先 tie_seq 再总分应挂）。"""
    ds = _base(
        candidates=[
            _cand(1, 'A1', 610, 2, '甲'),   # 总分高，tie_seq 大
            _cand(2, 'A2', 600, 1, '乙'),   # 总分低，tie_seq 小
        ],
        volunteers=_vols(),
        plans=[_batch3_plan()],
    )
    r = run_full(ds)
    assert [a['candidate_id'] for a in r['admissions']] == [1]
    assert all(r['invariants'].values())
    skip = [x for x in r['logs'] if x['candidate_id'] == 2 and x['action'] == 'SKIP']
    assert skip and skip[-1]['reason_code'] == 'QUOTA_FULL'


def test_batch234_equal_score_uses_tie_seq_not_input_order():
    """总分相同：tie_seq 小者先录；候选/志愿输入顺序不得决定胜负（丢掉 tie_seq 应挂）。"""
    ds = _base(
        candidates=[
            _cand(1, 'A1', 600, 2, '甲'),   # tie_seq 大，排在前面
            _cand(2, 'A2', 600, 1, '乙'),   # tie_seq 小，排在后面
        ],
        volunteers=_vols(),
        plans=[_batch3_plan()],
    )
    r = run_full(ds)
    assert [a['candidate_id'] for a in r['admissions']] == [2]
    assert all(r['invariants'].values())
    skip = [x for x in r['logs'] if x['candidate_id'] == 1 and x['action'] == 'SKIP']
    assert skip and skip[-1]['reason_code'] == 'QUOTA_FULL'


def test_batch1_uses_qualification_rank_not_candidate_order():
    """第一批自招按校内考核排名升序，而非考生输入顺序（删掉 rank 排序应挂）。"""
    ds = _base(
        candidates=[
            _cand(1, 'A1', 600, 1, '甲'),   # 排名 2，但排在前面
            _cand(2, 'A2', 590, 1, '乙'),   # 排名 1
        ],
        plans=[
            {'id': 1, 'year': 2026, 'school_id': 2, 'batch': 1, 'category': 'SELF',
             'initial_quota': 1, 'control_line': 492},
            {'id': 2, 'year': 2026, 'school_id': 2, 'batch': 3, 'category': 'UNIFIED',
             'initial_quota': 0, 'control_line': 492},   # 第一批接收计划（校验要求）
        ],
        qualifications=[
            {'id': 1, 'year': 2026, 'candidate_id': 1, 'school_id': 2, 'status': 'PASS', 'rank': 2},
            {'id': 2, 'year': 2026, 'candidate_id': 2, 'school_id': 2, 'status': 'PASS', 'rank': 1},
        ],
        volunteers=[
            {'id': 1, 'year': 2026, 'candidate_id': 1, 'batch': 1, 'seq': 1, 'target_school_id': 2},
            {'id': 2, 'year': 2026, 'candidate_id': 2, 'batch': 1, 'seq': 1, 'target_school_id': 2},
        ],
        self_recruit=True,
    )
    r = run_full(ds)
    assert [a['candidate_id'] for a in r['admissions']] == [2]
    assert all(r['invariants'].values())
    skip = [x for x in r['logs'] if x['candidate_id'] == 1 and x['action'] == 'SKIP']
    assert skip and skip[-1]['reason_code'] == 'RANK_INSUFFICIENT'
