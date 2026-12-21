"""投档引擎入口：完整运行与按批运行。纯函数式，不依赖数据库。"""
import hashlib
import json

from .bands import build_gradient_bands, calc_auto_g1
from .validation import (validate_data, reject_issues, ValidationError,
                         normalize_snapshot, CATEGORY_BY_BATCH)
from .batch1 import run_batch1
from .batch234 import run_batch234
from .rollover import apply_init_adjust, TransferError
from .invariants import check_invariants

DEFAULT_RULE_PARAMS = {
    'line_min': 492,
    'line_g1': 712,
    'line_delta': 40,
    'control_line_op': '>=',
    'g1_mode': 'MANUAL',
}


def _run_issue(field, code, message):
    return ValidationError([{'row': 0, 'entity': 'run', 'id': None, 'field': field,
                             'code': code, 'message': message}])


def _int_param(raw, field, default, code):
    value = raw.get(field, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise _run_issue(field, code, '%s 应为整数' % field)
    return value


def resolve_rule_params(snapshot, raw=None):
    raw = {} if raw is None else raw
    if not isinstance(raw, dict):
        raise _run_issue('rule_params', 'INVALID_RULE_PARAMS', '规则参数应为对象')

    line_min = _int_param(raw, 'line_min', 492, 'INVALID_L')
    line_delta = _int_param(raw, 'line_delta', 40, 'INVALID_DELTA')
    op = raw.get('control_line_op', '>=')
    if op not in ('>=', '>'):
        raise _run_issue('control_line_op', 'INVALID_OP', '控制线比较符无效')
    g1_mode = raw.get('g1_mode', 'MANUAL')
    if g1_mode not in ('MANUAL', 'AUTO_TOP10'):
        raise _run_issue('g1_mode', 'INVALID_MODE', '梯度模式无效')
    if g1_mode == 'AUTO_TOP10':
        line_g1 = calc_auto_g1(snapshot['candidates'], line_min)
    else:
        line_g1 = _int_param(raw, 'line_g1', 712, 'INVALID_G1')
    return {
        'line_min': line_min,
        'line_g1': line_g1,
        'line_delta': line_delta,
        'control_line_op': op,
        'g1_mode': g1_mode,
    }


def compute_data_version(snapshot):
    """业务数据规范化序列化后的 SHA-256。

    忽略调用方自带的顶层 data_version 字段，避免版本号被原样保留时
    掩盖成绩或志愿的修改。
    """
    business = snapshot
    if isinstance(snapshot, dict):
        business = dict(snapshot)
        business.pop('data_version', None)
    payload = json.dumps(business, sort_keys=True, ensure_ascii=False,
                         separators=(',', ':'))
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def snapshot_data_version(snapshot):
    return compute_data_version(snapshot)


class Sim:
    """一次投档运行的可变状态。"""

    def __init__(self, snapshot, rule_params, prev_state=None):
        self.snapshot = snapshot
        self.rule_params = rule_params
        self.line_min = rule_params['line_min']
        self.line_g1 = rule_params['line_g1']
        self.bands = build_gradient_bands(self.line_g1, rule_params['line_delta'], self.line_min)
        self.cand_map = {c['id']: c for c in snapshot['candidates']}
        self.school_map = {s['id']: s for s in snapshot['schools']}
        self._choices = {(v['candidate_id'], v['batch'], v['seq']): v
                         for v in snapshot['volunteers']}
        self.op = rule_params['control_line_op']

        if prev_state is not None:
            self.plan_states = [dict(p) for p in prev_state['plan_states']]
            self.admissions = [dict(a) for a in prev_state['admissions']]
            self.logs = [dict(x) for x in prev_state['logs']]
            self.transfers = [dict(x) for x in prev_state['transfers']]
            self.completed_batch = prev_state['completed_batch']
        else:
            self.plan_states = self._initial_plan_states()
            self.admissions = []
            self.logs = []
            self.transfers = []
            self.completed_batch = 0

        self.admitted = {a['candidate_id'] for a in self.admissions}
        transfer_keys = [(t['reason'], t['source_plan_scope'], t['source_plan_id'])
                         for t in self.transfers]
        if len(transfer_keys) != len(set(transfer_keys)):
            raise TransferError('结转流水存在重复记录: %r' % (transfer_keys,))
        self.transfer_keys = set(transfer_keys)
        self.step_seq = len(self.logs) + 1
        self.admit_order = len(self.admissions) + 1

    def _initial_plan_states(self):
        snapshot = self.snapshot
        states = []
        for p in snapshot['plans']:
            category = p.get('category')
            if category is None:
                category = CATEGORY_BY_BATCH.get(p.get('batch'), category)
            if category == 'QUOTA_POOL':
                continue
            control_line = p.get('control_line')
            if control_line is None:
                control_line = self.line_min
            states.append({
                'plan_scope': 'PLAN', 'ref_plan_id': p['id'], 'school_id': p['school_id'],
                'junior_id': None, 'batch': p['batch'], 'category': category,
                'control_line': control_line, 'initial': p['initial_quota'],
                'transferred_in': 0, 'transferred_out': 0,
                'effective': p['initial_quota'], 'admitted': 0,
                'remain': p['initial_quota'],
            })
        for q in snapshot['quota_allocations']:
            parent = next(p for p in snapshot['plans'] if p['id'] == q['plan_id'])
            parent_control_line = parent.get('control_line')
            if parent_control_line is None:
                parent_control_line = self.line_min
            states.append({
                'plan_scope': 'QUOTA_ALLOC', 'ref_plan_id': q['id'], 'school_id': q['school_id'],
                'junior_id': q['junior_id'], 'batch': 2, 'category': 'QUOTA_ALLOC',
                'control_line': parent_control_line, 'initial': q['initial_quota'],
                'transferred_in': 0, 'transferred_out': 0,
                'effective': q['initial_quota'], 'admitted': 0,
                'remain': q['initial_quota'],
            })
        return states

    def vol(self, candidate_id, batch, seq):
        return self._choices.get((candidate_id, batch, seq))

    def meets_control(self, score, line):
        return score > line if self.op == '>' else score >= line

    def next_step(self):
        s = self.step_seq
        self.step_seq += 1
        return s

    def log(self, batch, band_idx, vol_seq, ps, c, action, reason, before=None):
        if before is None:
            before = ps['remain']
        self.logs.append({
            'step_seq': self.next_step(), 'batch': batch, 'band_idx': band_idx,
            'vol_seq': vol_seq, 'school_id': ps['school_id'],
            'junior_id': c['junior_id'], 'candidate_id': c['id'],
            'action': action, 'reason_code': reason,
            'remain_before': before, 'remain_after': ps['remain'],
        })

    def admit(self, c, ps, batch, vol_seq, qual_id=None):
        ps['admitted'] += 1
        ps['remain'] -= 1
        self.admitted.add(c['id'])
        rec = {
            'candidate_id': c['id'], 'school_id': ps['school_id'], 'batch': batch,
            'plan_scope': ps['plan_scope'], 'ref_plan_id': ps['ref_plan_id'],
            'vol_seq': vol_seq, 'score': c['total_score'], 'tie_seq': c['tie_seq'],
            'admit_order': self.admit_order,
        }
        self.admit_order += 1
        self.admissions.append(rec)


def _check_batch_transition(prev_state, target_batch):
    """拦截越界、跳批、回退批次以及对已完成运行的续跑。"""
    if isinstance(target_batch, bool) or not isinstance(target_batch, int) or not 1 <= target_batch <= 4:
        raise _run_issue('target_batch', 'INVALID_BATCH', 'target_batch 须为 1~4 的整数')
    if prev_state is None:
        # 全新运行只允许「按批从第 1 批开始」或 FULL（target_batch=4 一次跑完）
        if target_batch not in (1, 4):
            raise _run_issue('target_batch', 'INVALID_BATCH', '首次运行只能从第 1 批开始，或 FULL 完整运行')
        return
    done = prev_state.get('completed_batch', 0)
    if done >= 4:
        raise _run_issue('target_batch', 'INVALID_BATCH', '该运行已完成第 4 批，不能续跑')
    if target_batch != done + 1:
        raise _run_issue('target_batch', 'INVALID_BATCH',
                         '续跑只能执行已完成批次的下一批（禁止跳批与回退）')


def _append_below_l_logs(sim, snapshot):
    below_l = {l['candidate_id'] for l in sim.logs
               if l.get('reason_code') == 'BELOW_L'}
    for c in snapshot['candidates']:
        if c['total_score'] < sim.line_min and c['id'] not in below_l:
            sim.logs.append({
                'step_seq': sim.next_step(), 'batch': 0, 'band_idx': None,
                'vol_seq': None, 'school_id': None, 'junior_id': c['junior_id'],
                'candidate_id': c['id'], 'action': 'SKIP', 'reason_code': 'BELOW_L',
                'remain_before': 0, 'remain_after': 0,
            })


def run_batches(snapshot, raw_rule_params=None, target_batch=4, prev_state=None):
    """执行投档：prev_state 为空时从第一批开始；否则从已完成批次的下一批续跑。

    续跑校验：
    - target_batch 只能等于父状态 completed_batch + 1，且父状态未完成；
    - 快照 data_version 必须与父状态一致，否则 DATA_VERSION_MISMATCH；
    - 续跑时如传了 raw_rule_params，解析后必须与父运行规则完全一致，否则 RULES_CHANGED。
    """
    _check_batch_transition(prev_state, target_batch)
    snapshot = normalize_snapshot(snapshot)
    data_version = snapshot_data_version(snapshot)

    if prev_state is not None:
        if prev_state.get('data_version') != data_version:
            raise _run_issue('data_version', 'DATA_VERSION_MISMATCH',
                             '续跑快照与父运行不一致')
        parent_rules = prev_state['rule_params']
        if raw_rule_params is not None:
            candidate = resolve_rule_params(snapshot, raw_rule_params)
            if candidate != parent_rules:
                raise _run_issue('rule_params', 'RULES_CHANGED',
                                 '续跑不得修改规则参数：与父运行不一致')
        rule_params = resolve_rule_params(snapshot, parent_rules)
    else:
        rule_params = resolve_rule_params(snapshot, raw_rule_params)

    report = validate_data(snapshot, rule_params)
    reject_issues(report['issues'])

    sim = Sim(snapshot, rule_params, prev_state)
    if prev_state is None:
        apply_init_adjust(sim)

    start = sim.completed_batch + 1
    for batch in range(start, target_batch + 1):
        if batch == 1:
            run_batch1(sim)
        else:
            run_batch234(sim, batch)
        sim.completed_batch = batch
        if batch == 1:
            _append_below_l_logs(sim, snapshot)

    invariants = check_invariants(sim)
    return {
        'completed_batch': sim.completed_batch,
        'data_version': data_version,
        'rule_params': rule_params,
        'bands': sim.bands,
        'plan_states': sim.plan_states,
        'admissions': sim.admissions,
        'logs': sim.logs,
        'transfers': sim.transfers,
        'invariants': invariants,
    }


def run_full(snapshot, raw_rule_params=None):
    return run_batches(snapshot, raw_rule_params, target_batch=4)
