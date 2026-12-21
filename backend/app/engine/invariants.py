"""五条系统不变量断言。

1. unique_admission  唯一录取：每名考生最多录取一次，录取流水号唯一
2. no_over_capacity  不超计划：每条计划录取数 ≤ 有效名额，余额非负
3. valid_admission   资格合规：每条录取均对应有效志愿、计划、资格与分数要求
4. plan_conservation 名额守恒：initial + transferred_in − transferred_out == admitted + remain，
                      且结转流水与计划状态互相印证
5. stats_consistent  账实一致：计划/学校/批次汇总与录取明细一致
"""


def _is_nonneg_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_positive_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def check_invariants(sim):
    snapshot = sim.snapshot
    admissions = sim.admissions
    plan_states = sim.plan_states
    transfers = sim.transfers
    cand_map = sim.cand_map

    state_by_key = {(p.get('plan_scope'), p.get('ref_plan_id')): p for p in plan_states}
    detail_by_plan = {}
    detail_by_school = {}
    detail_by_batch = {}
    for a in admissions:
        plan_key = (a.get('plan_scope'), a.get('ref_plan_id'))
        detail_by_plan[plan_key] = detail_by_plan.get(plan_key, 0) + 1
        school_id = a.get('school_id')
        detail_by_school[school_id] = detail_by_school.get(school_id, 0) + 1
        batch = a.get('batch')
        detail_by_batch[batch] = detail_by_batch.get(batch, 0) + 1

    # 1. 唯一录取：考生唯一、录取流水号唯一且为正整数
    candidate_ids = [a.get('candidate_id') for a in admissions]
    admit_orders = [a.get('admit_order') for a in admissions]
    unique_ok = (
        len(candidate_ids) == len(set(candidate_ids))
        and len(admit_orders) == len(set(admit_orders))
        and all(_is_positive_int(order) for order in admit_orders)
    )

    # 2. 不超有效名额：计划账本与实际录取明细均不超过有效名额，且余额非负
    over_cap_ok = (
        set(detail_by_plan.keys()) <= set(state_by_key.keys())
        and all(
            _is_nonneg_int(p.get('admitted'))
            and _is_nonneg_int(p.get('remain'))
            and _is_nonneg_int(p.get('effective'))
            and p.get('admitted') <= p.get('effective')
            and detail_by_plan.get((p.get('plan_scope'), p.get('ref_plan_id')), 0)
            <= p.get('effective')
            for p in plan_states
        )
    )

    # 3. 录取记录对应有效志愿、计划、资格与分数要求
    pass_quals = {(q['candidate_id'], q['school_id']) for q in snapshot['qualifications']
                  if q.get('status') == 'PASS'}
    expected_category = {1: 'SELF', 2: 'QUOTA_ALLOC', 3: 'UNIFIED', 4: 'UNIFIED'}
    valid_ok = True
    for a in admissions:
        cid = a.get('candidate_id')
        c = cand_map.get(cid)
        batch = a.get('batch')
        if not c or batch not in expected_category:
            valid_ok = False
            break
        score = c.get('total_score')
        if (not _is_nonneg_int(score)
                or score < sim.line_min
                or a.get('score') != score
                or a.get('tie_seq') != c.get('tie_seq')):
            valid_ok = False
            break
        ps = state_by_key.get((a.get('plan_scope'), a.get('ref_plan_id')))
        if not ps or ps.get('batch') != batch or ps.get('school_id') != a.get('school_id'):
            valid_ok = False
            break
        if ps.get('category') != expected_category[batch]:
            valid_ok = False
            break
        if batch == 2:
            if ps.get('junior_id') != c.get('junior_id'):
                valid_ok = False
                break
        control_line = ps.get('control_line')
        if not _is_nonneg_int(control_line) or not sim.meets_control(score, control_line):
            valid_ok = False
            break
        vol = sim.vol(cid, batch, a.get('vol_seq'))
        if not vol or vol.get('target_school_id') != a.get('school_id'):
            valid_ok = False
            break
        if batch == 1 and (cid, a.get('school_id')) not in pass_quals:
            valid_ok = False
            break

    # 4. 名额守恒：计划逐条守恒、学校层面平衡、结转流水可核对
    snapshot_plan_initial = {p.get('id'): p.get('initial_quota') for p in snapshot['plans']}
    snapshot_plans_by_id = {p.get('id'): p for p in snapshot['plans']}
    snapshot_alloc_initial = {q.get('id'): q.get('initial_quota')
                              for q in snapshot['quota_allocations']}
    transfer_source = {}
    transfer_target = {}
    init_adjust_target = {}
    transfer_keys = set()
    transfer_ok = True
    for t in transfers:
        amount = t.get('amount')
        reason = t.get('reason')
        source_scope = t.get('source_plan_scope')
        source_id = t.get('source_plan_id')
        target_id = t.get('target_plan_id')
        key = (reason, source_scope, source_id)
        if (not _is_positive_int(amount) or key in transfer_keys
                or t.get('target_batch') != 3 or not isinstance(source_id, int)
                or not isinstance(target_id, int)):
            transfer_ok = False
            break
        transfer_keys.add(key)
        if reason in ('BATCH1_ROLLOVER', 'BATCH2_ROLLOVER'):
            expected_source_batch = 1 if reason == 'BATCH1_ROLLOVER' else 2
            expected_source_scope = 'PLAN' if expected_source_batch == 1 else 'QUOTA_ALLOC'
            source_key = (source_scope, source_id)
            transfer_source[source_key] = transfer_source.get(source_key, 0) + amount
            transfer_target[target_id] = transfer_target.get(target_id, 0) + amount
            source_state = state_by_key.get(source_key)
            target_state = state_by_key.get(('PLAN', target_id))
            if (not source_state or not target_state
                    or source_scope != expected_source_scope
                    or t.get('source_batch') != expected_source_batch
                    or source_state.get('school_id') != t.get('school_id')
                    or target_state.get('school_id') != t.get('school_id')
                    or source_state.get('junior_id') != t.get('junior_id')
                    or source_state.get('batch') != expected_source_batch
                    or target_state.get('batch') != 3):
                transfer_ok = False
                break
        elif reason == 'INIT_ADJUST':
            source_plan = snapshot_plans_by_id.get(source_id)
            if (source_scope != 'PLAN' or t.get('source_batch') != 2
                    or t.get('junior_id') is not None
                    or not source_plan or source_plan.get('batch') != 2
                    or source_plan.get('category') not in ('QUOTA_POOL', 'QUOTA')
                    or source_plan.get('school_id') != t.get('school_id')):
                transfer_ok = False
                break
            init_adjust_target[target_id] = init_adjust_target.get(target_id, 0) + amount
            target_state = state_by_key.get(('PLAN', target_id))
            if (not target_state or target_state.get('school_id') != t.get('school_id')
                    or target_state.get('batch') != 3):
                transfer_ok = False
                break
        else:
            transfer_ok = False
            break

    for source_key, amount in transfer_source.items():
        source_state = state_by_key.get(source_key)
        if not source_state or source_state.get('transferred_out') != amount:
            transfer_ok = False
            break
    for target_id, amount in transfer_target.items():
        target_state = state_by_key.get(('PLAN', target_id))
        if not target_state or target_state.get('transferred_in') != amount:
            transfer_ok = False
            break
    for target_id, amount in init_adjust_target.items():
        target_state = state_by_key.get(('PLAN', target_id))
        if (not target_state
                or target_state.get('initial') != snapshot_plan_initial.get(target_id, 0) + amount):
            transfer_ok = False
            break

    # 逐计划守恒与状态字段非负校验
    basic_conserve_ok = True
    for p in plan_states:
        fields_ok = all(_is_nonneg_int(p.get(field)) for field in (
            'initial', 'transferred_in', 'transferred_out', 'effective', 'admitted', 'remain'))
        if (not fields_ok
                or p.get('effective') != p.get('initial') + p.get('transferred_in')
                or p.get('initial') + p.get('transferred_in') - p.get('transferred_out')
                != p.get('admitted') + p.get('remain')):
            basic_conserve_ok = False
            break
        scope = p.get('plan_scope')
        batch = p.get('batch')
        ref = p.get('ref_plan_id')
        if batch in (1, 2):
            if p.get('transferred_out') != transfer_source.get((scope, ref), 0):
                basic_conserve_ok = False
                break
            if p.get('transferred_out') and p.get('remain') != 0:
                basic_conserve_ok = False
                break
            baseline = (snapshot_plan_initial.get(ref) if batch == 1
                        else snapshot_alloc_initial.get(ref))
            if baseline is None or p.get('initial') != baseline:
                basic_conserve_ok = False
                break
        elif batch == 3:
            if p.get('transferred_in') != transfer_target.get(ref, 0):
                basic_conserve_ok = False
                break
            baseline = snapshot_plan_initial.get(ref)
            if baseline is None or p.get('initial') != baseline + init_adjust_target.get(ref, 0):
                basic_conserve_ok = False
                break
        elif batch == 4:
            if p.get('transferred_in') or p.get('transferred_out'):
                basic_conserve_ok = False
                break
            baseline = snapshot_plan_initial.get(ref)
            if baseline is None or p.get('initial') != baseline:
                basic_conserve_ok = False
                break
        else:
            basic_conserve_ok = False
            break

    school_balance_ok = False
    if basic_conserve_ok and all(_is_nonneg_int(p.get('initial_quota')) for p in snapshot['plans']):
        school_balance = {}
        for p in snapshot['plans']:
            sid = p.get('school_id')
            school_balance[sid] = school_balance.get(sid, 0) + p['initial_quota']
        for p in plan_states:
            sid = p.get('school_id')
            school_balance[sid] = school_balance.get(sid, 0) - p['admitted'] - p['remain']
        school_balance_ok = all(value == 0 for value in school_balance.values())
    conserve_ok = transfer_ok and basic_conserve_ok and school_balance_ok

    # 5. 账实一致：计划、学校、批次汇总均与录取明细一致
    plan_nums_ok = all(
        _is_nonneg_int(p.get(f))
        for p in plan_states
        for f in ('admitted', 'remain', 'effective', 'transferred_out')
    )
    if plan_nums_ok:
        total_admitted = sum(p['admitted'] for p in plan_states)
        total_remain = sum(p['remain'] for p in plan_states)
        total_effective = sum(p['effective'] for p in plan_states)
        total_out = sum(p['transferred_out'] for p in plan_states)
        admitted_ids = {a.get('candidate_id') for a in admissions}
        unadmitted = sum(1 for c in snapshot['candidates'] if c.get('id') not in admitted_ids)
        plan_schools = {p.get('school_id') for p in plan_states}
        stats_ok = (
            total_admitted == len(admissions)
            and set(detail_by_plan.keys()) <= set(state_by_key.keys())
            and set(detail_by_school.keys()) <= plan_schools
            and all(p['admitted'] == detail_by_plan.get(
                (p.get('plan_scope'), p.get('ref_plan_id')), 0) for p in plan_states)
            and all(sum(p['admitted'] for p in plan_states
                        if p.get('school_id') == school_id) == detail_by_school.get(school_id, 0)
                    for school_id in plan_schools)
            and all(sum(p['admitted'] for p in plan_states
                        if p.get('batch') == batch) == detail_by_batch.get(batch, 0)
                    for batch in (1, 2, 3, 4))
            and total_remain == total_effective - total_out - total_admitted
            and unadmitted == len(snapshot['candidates']) - len(admissions)
        )
    else:
        stats_ok = False

    return {
        'unique_admission': unique_ok,
        'no_over_capacity': over_cap_ok,
        'valid_admission': valid_ok,
        'plan_conservation': conserve_ok,
        'stats_consistent': stats_ok,
    }
