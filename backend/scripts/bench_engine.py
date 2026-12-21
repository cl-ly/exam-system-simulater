#!/usr/bin/env python3
"""Deterministic benchmark for the in-memory rule engine."""
import argparse
import random
import sys
import time
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.engine import run_full, split_total_quota


def build_dataset(n_candidates, n_junior, n_high, seed=2026):
    rng = random.Random(seed)
    schools = []
    for j in range(1, n_junior + 1):
        schools.append({'id': j, 'code': 'J%04d' % j, 'name': '初中%d' % j,
                        'type': 'JUNIOR', 'unified_batch': None,
                        'self_recruit_flag': False})
    third_ids, fourth_ids = [], []
    next_id = n_junior + 1
    for i in range(n_high):
        high = {'id': next_id, 'code': 'H%04d' % (i + 1), 'name': '高中%d' % (i + 1),
                'type': 'HIGH', 'unified_batch': 3 if i % 3 else 4,
                'self_recruit_flag': i % 3 != 0}
        schools.append(high)
        (third_ids if high['unified_batch'] == 3 else fourth_ids).append(high)
        next_id += 1

    plans, allocations = [], []
    plan_id = alloc_id = 0
    for school in third_ids:
        split = split_total_quota(4000, unified_batch=3, self_recruit=True)
        per_junior = max(1, split['quota'] // n_junior)
        quota_total = per_junior * n_junior
        split = {'self': split['self'], 'quota': quota_total,
                 'unified': 4000 - split['self'] - quota_total}
        plan_id += 1
        plans.append({'id': plan_id, 'year': 2026, 'school_id': school['id'],
                      'batch': 1, 'category': 'SELF', 'initial_quota': split['self'],
                      'control_line': 492})
        plan_id += 1
        pool_id = plan_id
        plans.append({'id': plan_id, 'year': 2026, 'school_id': school['id'],
                      'batch': 2, 'category': 'QUOTA_POOL',
                      'initial_quota': split['quota'], 'control_line': 492})
        plan_id += 1
        plans.append({'id': plan_id, 'year': 2026, 'school_id': school['id'],
                      'batch': 3, 'category': 'UNIFIED',
                      'initial_quota': split['unified'], 'control_line': 492})
        for junior_id in range(1, n_junior + 1):
            alloc_id += 1
            allocations.append({'id': alloc_id, 'year': 2026, 'plan_id': pool_id,
                                'school_id': school['id'], 'junior_id': junior_id,
                                'initial_quota': per_junior})
    for school in fourth_ids:
        plan_id += 1
        plans.append({'id': plan_id, 'year': 2026, 'school_id': school['id'],
                      'batch': 4, 'category': 'UNIFIED', 'initial_quota': 4000,
                      'control_line': 492})

    candidates = []
    for i in range(1, n_candidates + 1):
        candidates.append({'id': i, 'year': 2026, 'exam_no': '2026%06d' % i,
                           'name': '考生%d' % i,
                           'junior_id': rng.randint(1, n_junior),
                           'total_score': 450 + (i % 301),
                           'tie_seq': i // 301 + 1})

    volunteers = []
    vid = 0
    third_schools = [s['id'] for s in third_ids]
    fourth_schools = [s['id'] for s in fourth_ids]
    for i in range(1, n_candidates + 1):
        vid += 1
        volunteers.append({'id': vid, 'year': 2026, 'candidate_id': i, 'batch': 1,
                           'seq': 1, 'target_school_id': rng.choice(third_schools)})
        chosen = rng.sample(third_schools, min(3, len(third_schools)))
        for seq, sid in enumerate(chosen, 1):
            vid += 1
            volunteers.append({'id': vid, 'year': 2026, 'candidate_id': i, 'batch': 2,
                               'seq': seq, 'target_school_id': sid})
        chosen = rng.sample(third_schools, min(6, len(third_schools)))
        for seq, sid in enumerate(chosen, 1):
            vid += 1
            volunteers.append({'id': vid, 'year': 2026, 'candidate_id': i, 'batch': 3,
                               'seq': seq, 'target_school_id': sid})
        chosen = rng.sample(fourth_schools, min(2, len(fourth_schools)))
        for seq, sid in enumerate(chosen, 1):
            vid += 1
            volunteers.append({'id': vid, 'year': 2026, 'candidate_id': i, 'batch': 4,
                               'seq': seq, 'target_school_id': sid})

    qualifications = []
    rank_by_school = {}
    for v in volunteers:
        if v['batch'] != 1:
            continue
        sid = v['target_school_id']
        rank_by_school[sid] = rank_by_school.get(sid, 0) + 1
        qualifications.append({'id': len(qualifications) + 1, 'year': 2026,
                               'candidate_id': v['candidate_id'], 'school_id': sid,
                               'status': 'PASS', 'rank': rank_by_school[sid]})
    return {'schools': schools, 'candidates': candidates, 'plans': plans,
            'quota_allocations': allocations, 'qualifications': qualifications,
            'volunteers': volunteers}


def main():
    parser = argparse.ArgumentParser(description='Run the rule engine on deterministic synthetic data.')
    parser.add_argument('--candidates', type=int, default=2000)
    parser.add_argument('--juniors', type=int, default=50)
    parser.add_argument('--highs', type=int, default=20)
    parser.add_argument('--seed', type=int, default=2026)
    args = parser.parse_args()

    started = time.perf_counter()
    dataset = build_dataset(args.candidates, args.juniors, args.highs, args.seed)
    built = time.perf_counter()
    result = run_full(dataset)
    finished = time.perf_counter()
    print('candidates=%d juniors=%d highs=%d seed=%d volunteers=%d' % (
        args.candidates, args.juniors, args.highs, args.seed, len(dataset['volunteers'])))
    print('build=%.3fs run=%.3fs admitted=%d invariants=%s' % (
        built - started, finished - built, len(result['admissions']),
        all(result['invariants'].values())))


if __name__ == '__main__':
    main()
