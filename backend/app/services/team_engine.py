"""Translate database snapshots and engine ledgers without changing the team engine."""
from collections import Counter

from app.engine import ValidationError, run_batches, validate_data
from app.engine.runner import resolve_rule_params
from app.engine.validation import CATEGORY_ALIASES, CATEGORY_BY_BATCH
from app.schemas.common import ValidationIssue
from app.services.engine_port import EngineInput, EngineOutput, EngineRuleParams, SnapshotDataset
from app.services.exceptions import DomainValidationError


def prepare_engine_input(dataset: SnapshotDataset, params: EngineRuleParams):
    """Preflight and execution must use identical aliases, defaults and eligibility."""
    data = dataset.model_dump()
    rules = dict(line_min=params.L, line_g1=params.G1,
                 line_delta=params.delta, control_line_op=params.control_line_op,
                 g1_mode='AUTO_TOP10' if params.g1_mode == 'AUTO_TOP_10' else 'MANUAL')
    plans = {(p['school_id'], p['batch']): p['id'] for p in data['plans']}
    for school in data['schools']:
        school_type = school.get('school_type')
        if school_type is None:
            school_type = school.get('type')
        school.update(type=school_type, self_recruit_flag=(school['id'], 1) in plans if school.get('self_recruit_flag') is None else school['self_recruit_flag'])
    for plan in data['plans']:
        raw_category = plan.get('category')
        category = CATEGORY_ALIASES.get(raw_category, raw_category)
        if category is None:
            category = CATEGORY_BY_BATCH.get(plan['batch'])
        if category is not None:
            plan['category'] = category
        if plan.get('control_line') is None:
            plan['control_line'] = params.L
    for c in data['candidates']:
        tie_rank = c.get('tie_rank')
        c['tie_seq'] = tie_rank if tie_rank is not None else c.get('tie_seq')
    for q in data['qualifications']:
        qualified = q.get('qualified')
        if qualified is not None:
            status = ('PASS' if qualified else 'FAIL') if isinstance(qualified, bool) else 'INVALID'
        else:
            status = q.get('status')
        rank = q.get('assess_rank')
        if rank is None:
            rank = q.get('rank')
        q.update(status=status, rank=rank)
    for v in data['volunteers']:
        vol_order = v.get('vol_order')
        v['seq'] = vol_order if vol_order is not None else v.get('seq')

    if params.G1 is None:
        rules.pop('line_g1')
    return data, rules, plans


def engine_issues(dataset: SnapshotDataset, params: EngineRuleParams) -> list[ValidationIssue]:
    data, rules, _ = prepare_engine_input(dataset, params)
    try:
        resolved = resolve_rule_params(data, rules)
        issues = validate_data(data, resolved)['issues']
    except ValidationError as exc:
        issues = exc.issues
    return [ValidationIssue(**issue, record_id=issue.get('id')) for issue in issues]


def simulate(payload: EngineInput) -> EngineOutput:
    params = payload.rule_params
    data, rules, plans = prepare_engine_input(payload.dataset, params)
    target = payload.target_batch if payload.mode == 'BATCH' else 4
    prior = payload.prior_state
    previous = prior.checkpoint if prior else None
    try:
        if prior and previous is None:
            # Pre-checkpoint runs only: reconstruct the missing parent once.
            for batch in prior.completed_batches:
                previous = run_batches(data, rules, batch, previous)
        result = run_batches(data, rules, target, previous)
    except ValidationError as exc:
        issues = [ValidationIssue(**issue, record_id=issue.get('id')) for issue in exc.issues]
        raise DomainValidationError(str(exc), issues) from exc
    if not all(result['invariants'].values()):
        raise DomainValidationError('引擎录取约束校验失败')

    def ids(row):
        return dict(plan_id=plans[row['school_id'], row['batch']],
                    quota_allocation_id=row['ref_plan_id'] if row['plan_scope'] == 'QUOTA_ALLOC' else None)

    states = [dict(**ids(p), school_id=p['school_id'], junior_id=p['junior_id'], batch=p['batch'],
                   initial_quota=p['initial'], transferred_in=p['transferred_in'],
                   transferred_out=p['transferred_out'], admitted_count=p['admitted'],
                   remaining_quota=p['remain'], rolled_over=p['batch'] in (1, 2) and p['batch'] <= target and p['remain'] == 0)
              for p in result['plan_states']]
    logs = [dict(seq=l['step_seq'], candidate_id=l['candidate_id'], batch=l['batch'],
                 band_index=l['band_idx'], vol_order=l['vol_seq'], target_school_id=l['school_id'],
                 plan_id=plans.get((l['school_id'], l['batch'])), action=l['action'],
                 reason_code=l['reason_code'] or ('ADMITTED' if l['action'] == 'ADMIT' else l['action']), remaining_before=l['remain_before'],
                 remaining_after=l['remain_after']) for l in result['logs']]
    bands = {l['candidate_id']: l['band_index'] for l in logs if l['action'] == 'ADMIT'}
    juniors = {c['id']: c['junior_id'] for c in data['candidates']}
    ranks = {(q['candidate_id'], q['school_id']): q['rank'] for q in data['qualifications']}
    admissions = []
    order = Counter()
    for a in result['admissions']:
        cid, sid = a['candidate_id'], a['school_id']
        key = (a['plan_scope'], a['ref_plan_id'])
        order[key] += 1
        admissions.append(dict(**ids(a), candidate_id=cid, school_id=sid, junior_id=juniors[cid],
                               batch=a['batch'], vol_order=a['vol_seq'], band_index=bands.get(cid),
                               admit_order=a['admit_order'], plan_admit_order=order[key],
                               candidate_score=a['score'], candidate_tie_rank=a['tie_seq'],
                               assess_rank=ranks.get((cid, sid)) if a['batch'] == 1 else None))
    transfers = [dict(school_id=t['school_id'], from_batch=t['source_batch'], to_batch=3,
                      from_plan_id=plans[t['school_id'], t['source_batch']], to_plan_id=t['target_plan_id'],
                      from_junior_id=t['junior_id'], amount=t['amount'], note=t['reason'])
                 for t in result['transfers']]
    resolved = dict(params.model_dump(), G1=result['rule_params']['line_g1'],
                    band_lines=[b['min'] for b in result['bands']])
    return EngineOutput(checkpoint=result if target < 4 else None, invariants=result['invariants'], resolved_rule_params=resolved, executed_batches=list(range(1, target + 1)),
                        plan_states=states, admissions=admissions, admission_logs=logs, transfer_logs=transfers)
