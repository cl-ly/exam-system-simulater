"""第二～四批投档。

严格顺序：梯度高→低 → 志愿 1→n → 计划池内 总分↓、同分序号↑。
第二批按 (target_school_id, candidate.junior_id) 隔离初中名额，无名额记 NOT_IN_POOL。
禁止按考生逐人扫描全部志愿：扫描方向是「梯度 → 志愿序 → 计划池」。

实现先把本批志愿按「梯度、志愿序、计划池」分桶并排序，再按同一三重循环顺序
处理；分桶不改变投档顺序与日志语义，只去掉每个计划对全体考生的重复扫描。
"""
from collections import defaultdict

from .bands import band_of
from .rollover import rollover_batch2


def run_batch234(sim, batch):
    snapshot = sim.snapshot
    max_vol = 3 if batch == 2 else 6
    batch_plans = [ps for ps in sim.plan_states if ps['batch'] == batch]
    plan_index = {id(ps): i for i, ps in enumerate(batch_plans)}
    if batch == 2:
        plan_by_key = {(ps['school_id'], ps['junior_id']): ps for ps in batch_plans}
    else:
        plan_by_key = {ps['school_id']: ps for ps in batch_plans}

    # 前序批次已录取、但填了本批志愿的考生：先记 ALREADY_ADMITTED（按考生号、志愿序）
    prev_admitted_vols = sorted(
        (v for v in snapshot['volunteers']
         if v['batch'] == batch and v['candidate_id'] in sim.admitted),
        key=lambda v: (v['candidate_id'], v['seq']))
    for v in prev_admitted_vols:
        c = sim.cand_map[v['candidate_id']]
        if batch == 2:
            ps = plan_by_key.get((v['target_school_id'], c['junior_id']))
        else:
            ps = plan_by_key.get(v['target_school_id'])
        remain = ps['remain'] if ps else 0
        sim.logs.append({
            'step_seq': sim.next_step(), 'batch': batch, 'band_idx': None,
            'vol_seq': v['seq'], 'school_id': v['target_school_id'],
            'junior_id': c['junior_id'], 'candidate_id': c['id'],
            'action': 'SKIP', 'reason_code': 'ALREADY_ADMITTED',
            'remain_before': remain, 'remain_after': remain,
        })

    band_by_candidate = {}
    for c in snapshot['candidates']:
        if c['id'] in sim.admitted:
            continue
        band_idx = band_of(c['total_score'], sim.bands, sim.line_min)
        if band_idx is not None:
            band_by_candidate[c['id']] = band_idx

    groups = defaultdict(list)
    missing_pools = defaultdict(list)
    candidate_pos = {c['id']: i for i, c in enumerate(snapshot['candidates'])}
    for v in snapshot['volunteers']:
        if v['batch'] != batch:
            continue
        cid = v['candidate_id']
        band_idx = band_by_candidate.get(cid)
        if band_idx is None:
            continue
        c = sim.cand_map[cid]
        target = v['target_school_id']
        if batch == 2:
            ps = plan_by_key.get((target, c['junior_id']))
            if ps is None:
                missing_pools[(v['seq'], band_idx)].append(c)
                continue
        else:
            ps = plan_by_key.get(target)
            if ps is None:
                continue
        groups[(plan_index[id(ps)], v['seq'], band_idx)].append(c)

    for group in groups.values():
        group.sort(key=lambda c: (-c['total_score'], c['tie_seq']))
    for group in missing_pools.values():
        group.sort(key=lambda c: candidate_pos[c['id']])

    for band in sim.bands:
        for vol_seq in range(1, max_vol + 1):
            if batch == 2:
                for c in missing_pools.get((vol_seq, band['idx']), []):
                    if c['id'] in sim.admitted:
                        continue
                    sim.logs.append({
                        'step_seq': sim.next_step(), 'batch': batch,
                        'band_idx': band['idx'], 'vol_seq': vol_seq,
                        'school_id': sim.vol(c['id'], 2, vol_seq)['target_school_id'],
                        'junior_id': c['junior_id'], 'candidate_id': c['id'],
                        'action': 'SKIP', 'reason_code': 'NOT_IN_POOL',
                        'remain_before': 0, 'remain_after': 0,
                    })

            for idx, ps in enumerate(batch_plans):
                for c in groups.get((idx, vol_seq, band['idx']), []):
                    if c['id'] in sim.admitted:
                        continue
                    before = ps['remain']
                    if not sim.meets_control(c['total_score'], ps['control_line']):
                        sim.logs.append({
                            'step_seq': sim.next_step(), 'batch': batch,
                            'band_idx': band['idx'], 'vol_seq': vol_seq,
                            'school_id': ps['school_id'], 'junior_id': c['junior_id'],
                            'candidate_id': c['id'], 'action': 'SKIP',
                            'reason_code': 'BELOW_CONTROL',
                            'remain_before': before, 'remain_after': before,
                        })
                        continue
                    if ps['remain'] > 0:
                        sim.admit(c, ps, batch, vol_seq)
                        sim.logs.append({
                            'step_seq': sim.next_step(), 'batch': batch,
                            'band_idx': band['idx'], 'vol_seq': vol_seq,
                            'school_id': ps['school_id'], 'junior_id': c['junior_id'],
                            'candidate_id': c['id'], 'action': 'ADMIT',
                            'reason_code': None,
                            'remain_before': before, 'remain_after': ps['remain'],
                        })
                    else:
                        sim.logs.append({
                            'step_seq': sim.next_step(), 'batch': batch,
                            'band_idx': band['idx'], 'vol_seq': vol_seq,
                            'school_id': ps['school_id'], 'junior_id': c['junior_id'],
                            'candidate_id': c['id'], 'action': 'SKIP',
                            'reason_code': 'QUOTA_FULL',
                            'remain_before': before, 'remain_after': before,
                        })

    if batch == 2:
        rollover_batch2(sim)
