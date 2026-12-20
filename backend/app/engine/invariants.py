"""五条系统不变量断言。

1. unique_admission  唯一录取：每名考生最多录取一次
2. no_over_capacity  不超计划：每条计划录取数 ≤ 有效名额
3. valid_admission   资格合规：每条录取都对应有效志愿、资格与分数要求
4. plan_conservation 名额守恒：initial + transferred_in − transferred_out == admitted + remain
5. stats_consistent  账实一致：各计划 admitted 之和 == 录取明细条数
"""


def check_invariants(sim):
    snapshot = sim.snapshot
    admissions = sim.admissions
    plan_states = sim.plan_states
    cand_map = sim.cand_map

    unique_ok = len({a['candidate_id'] for a in admissions}) == len(admissions)
    over_cap_ok = all(p['admitted'] <= p['effective'] for p in plan_states)

    state_by_key = {(p['plan_scope'], p['ref_plan_id']): p for p in plan_states}
    pass_quals = {(q['candidate_id'], q['school_id']) for q in snapshot['qualifications']
                  if q['status'] == 'PASS'}
    valid_ok = True
    for a in admissions:
        c = cand_map.get(a['candidate_id'])
        if not c or c['total_score'] < sim.line_min:
            valid_ok = False
            break
        ps = state_by_key.get((a['plan_scope'], a['ref_plan_id']))
        if not ps or not sim.meets_control(c['total_score'], ps['control_line']):
            valid_ok = False
            break
        vol = sim.vol(a['candidate_id'], a['batch'], a['vol_seq'])
        if not vol or vol['target_school_id'] != a['school_id']:
            valid_ok = False
            break
        if a['batch'] == 1 and (a['candidate_id'], a['school_id']) not in pass_quals:
            valid_ok = False
            break
        if a['batch'] == 2 and ps.get('junior_id') != c['junior_id']:
            valid_ok = False
            break

    school_balance = {}
    for p in snapshot['plans']:
        school_balance[p['school_id']] = school_balance.get(p['school_id'], 0) + p['initial_quota']
    for p in plan_states:
        school_balance[p['school_id']] = (school_balance.get(p['school_id'], 0)
                                          - p['admitted'] - p['remain'])
    conserve_ok = all(v == 0 for v in school_balance.values()) and all(
        p['initial'] + p['transferred_in'] - p['transferred_out'] == p['admitted'] + p['remain']
        for p in plan_states)

    # 第 5 条「账实一致」补全：汇总录取数 == 明细条数；
    # 余额（remain 合计）== 有效名额 − 转出 − 已录；未录取人数 == 考生总数 − 录取明细条数。
    total_admitted = sum(p['admitted'] for p in plan_states)
    total_remain = sum(p['remain'] for p in plan_states)
    total_effective = sum(p['effective'] for p in plan_states)
    total_out = sum(p['transferred_out'] for p in plan_states)
    admitted_ids = {a['candidate_id'] for a in admissions}
    unadmitted = sum(1 for c in snapshot['candidates'] if c['id'] not in admitted_ids)
    stats_ok = (total_admitted == len(admissions)
                and total_remain == total_effective - total_out - total_admitted
                and unadmitted == len(snapshot['candidates']) - len(admissions))

    return {
        'unique_admission': unique_ok,
        'no_over_capacity': over_cap_ok,
        'valid_admission': valid_ok,
        'plan_conservation': conserve_ok,
        'stats_consistent': stats_ok,
    }
