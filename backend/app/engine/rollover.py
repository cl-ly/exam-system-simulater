"""余额结转：保证每个名额只结转一次。

- 第一批剩余 → 本校第三批（BATCH1_ROLLOVER），源计划 transferred_out 置为剩余归零；
- 第二批（按高中汇总各初中名额分配池剩余）→ 本校第三批（BATCH2_ROLLOVER）；
- 初始化时「第二批计划总额 − 已分配到初中」的未分配部分 → 本校第三批（INIT_ADJUST）；
- 三、四批之间不互转。
"""


class TransferError(ValueError):
    """结转防重校验失败。"""


def _assert_transfer_allowed(sim, ps, amount, reason):
    """显式防重：源计划未结转、金额为源剩余、同源同因无历史记录。"""
    if amount <= 0 or amount != ps['remain']:
        raise TransferError('结转金额必须等于源计划剩余名额（amount=%s remain=%s）'
                            % (amount, ps['remain']))
    if ps['transferred_out'] != 0:
        raise TransferError('源计划已结转（transferred_out=%s），禁止重复结转'
                            % ps['transferred_out'])
    key = (reason, ps['plan_scope'], ps['ref_plan_id'])
    if key in sim.transfer_keys:
        raise TransferError('已有同源同因结转记录: %s source=%s'
                            % (reason, ps['ref_plan_id']))


def assert_transfer_uniqueness(sim):
    """每次结转后复查：同 (reason, source_plan_scope, source_plan_id) 只允许一条。"""
    keys = [(t['reason'], t['source_plan_scope'], t['source_plan_id']) for t in sim.transfers]
    if len(keys) != len(set(keys)):
        raise TransferError('结转流水存在重复记录: %r' % keys)


def _transfer(sim, ps, target, amount, reason):
    _assert_transfer_allowed(sim, ps, amount, reason)
    ps['transferred_out'] += amount
    ps['remain'] = 0
    target['transferred_in'] += amount
    target['effective'] = target['initial'] + target['transferred_in']
    target['remain'] += amount
    sim.transfers.append({
        'source_plan_scope': ps['plan_scope'],
        'source_plan_id': ps['ref_plan_id'],
        'source_batch': ps['batch'],
        'school_id': ps['school_id'],
        'junior_id': ps.get('junior_id'),
        'target_plan_id': target['ref_plan_id'],
        'target_batch': 3,
        'amount': amount,
        'reason': reason,
    })
    sim.transfer_keys.add((reason, ps['plan_scope'], ps['ref_plan_id']))


def apply_init_adjust(sim):
    """未分配到初中的名额只在初始化时回补本校统招一次（批前执行）。"""
    for pool in [p for p in sim.snapshot['plans'] if p['batch'] == 2]:
        assigned = sum(q['initial_quota'] for q in sim.snapshot['quota_allocations']
                       if q['plan_id'] == pool['id'])
        amount = pool['initial_quota'] - assigned
        if not amount:
            continue
        target = next((p for p in sim.plan_states
                       if p['batch'] == 3 and p['school_id'] == pool['school_id']), None)
        if target is None:
            continue
        key = ('INIT_ADJUST', 'PLAN', pool['id'])
        if key in sim.transfer_keys:
            raise TransferError('INIT_ADJUST 重复: plan %s' % pool['id'])
        target['initial'] += amount
        target['effective'] += amount
        target['remain'] += amount
        sim.transfers.append({
            'source_plan_scope': 'PLAN',
            'source_plan_id': pool['id'],
            'source_batch': 2,
            'school_id': pool['school_id'],
            'junior_id': None,
            'target_plan_id': target['ref_plan_id'],
            'target_batch': 3,
            'amount': amount,
            'reason': 'INIT_ADJUST',
        })
        sim.transfer_keys.add(key)


def rollover_batch1(sim):
    for ps in [p for p in sim.plan_states if p['batch'] == 1]:
        if ps['remain'] > 0:
            target = next((t for t in sim.plan_states
                           if t['batch'] == 3 and t['school_id'] == ps['school_id']), None)
            if target is not None:
                _transfer(sim, ps, target, ps['remain'], 'BATCH1_ROLLOVER')


def rollover_batch2(sim):
    for ps in [p for p in sim.plan_states if p['batch'] == 2 and p['remain'] > 0]:
        target = next((t for t in sim.plan_states
                       if t['batch'] == 3 and t['school_id'] == ps['school_id']), None)
        if target is not None:
            _transfer(sim, ps, target, ps['remain'], 'BATCH2_ROLLOVER')
