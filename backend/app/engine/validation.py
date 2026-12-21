"""基础数据校验（移植自前端 src/api/validation.js）。

返回 issues 列表，每项 {row, entity, id, field, code, message}；issues 为空即校验通过。
测试 T11「异常拦截」用到的错误码均在此产生。
"""
from .bands import BATCH_VOL_LIMIT


class ValidationError(ValueError):
    """数据校验失败：携带全部 issues。"""

    def __init__(self, issues):
        self.issues = list(issues)
        super().__init__(issues[0]['message'] if issues else '数据校验失败')


def reject_issues(issues):
    if issues:
        raise ValidationError(issues)


def _is_int(v, lo=1, hi=float('inf')):
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def validate_data(data, rules=None):
    """校验快照数据。rules 为 None 时只校验字段与关联。

    每条 issue 的定位字段：
    - row：该记录在所属集合中的 1 基序号（规则级问题为 0）
    - entity：schools / candidates / plans / quota_allocations / qualifications / volunteers / rules
    - id：该记录的主键 id（规则级为 None）
    """
    issues = []
    seen = set()
    ctx = {'row': 0, 'entity': 'rules', 'id': None}

    def add(item, field, code, message):
        issues.append({'row': ctx['row'], 'entity': ctx['entity'], 'id': ctx['id'],
                       'field': field, 'code': code, 'message': message})

    def unique(item, key, field, code, message):
        ident = '%s:%s' % (code, key)
        if ident in seen:
            add(item, field, code, message)
        seen.add(ident)

    if rules is not None:
        if not _is_int(rules.get('line_min'), 0, 810):
            add(None, 'line_min', 'INVALID_L', '最低控制线应为 0 至 810 的整数')
        if not _is_int(rules.get('line_g1'), rules.get('line_min', 0), 810):
            add(None, 'line_g1', 'INVALID_G1', '第一梯度线须在最低控制线至 810 分之间')
        if not _is_int(rules.get('line_delta'), 1):
            add(None, 'line_delta', 'INVALID_DELTA', '梯度间隔应为正整数')
        if rules.get('control_line_op') not in ('>=', '>'):
            add(None, 'control_line_op', 'INVALID_OP', '控制线比较符无效')
        if rules.get('g1_mode') not in ('MANUAL', 'AUTO_TOP10'):
            add(None, 'g1_mode', 'INVALID_MODE', '梯度模式无效')

    schools = {s['id']: s for s in data['schools']}
    is_junior = lambda sid: schools.get(sid, {}).get('type') == 'JUNIOR'

    for i, s in enumerate(data['schools'], 1):
        ctx.update(row=i, entity='schools', id=s.get('id'))
        if not str(s.get('code', '')).strip():
            add(s, 'code', 'MISSING_CODE', '学校编号不能为空')
        if not str(s.get('name', '')).strip():
            add(s, 'name', 'MISSING_NAME', '学校名称不能为空')
        unique(s, s.get('code'), 'code', 'DUPLICATE_SCHOOL', '学校编号重复')
        if s.get('type') not in ('JUNIOR', 'HIGH'):
            add(s, 'type', 'INVALID_TYPE', '学校类型应为 HIGH 或 JUNIOR')
        if s.get('type') == 'HIGH' and s.get('unified_batch') not in (3, 4):
            add(s, 'unified_batch', 'INVALID_BATCH', '高中统招接收批次应为 3 或 4')
        if s.get('type') == 'JUNIOR' and s.get('unified_batch') is not None:
            add(s, 'unified_batch', 'INVALID_BATCH', '初中不能设置统招批次')
        if s.get('self_recruit_flag') and s.get('unified_batch') != 3:
            add(s, 'self_recruit_flag', 'INVALID_SELF', '只有第三批高中可设置自招')

    candidates = {c['id'] for c in data['candidates']}
    for i, c in enumerate(data['candidates'], 1):
        ctx.update(row=i, entity='candidates', id=c.get('id'))
        if not str(c.get('exam_no', '')).strip():
            add(c, 'exam_no', 'MISSING_EXAM_NO', '考生号不能为空')
        if not str(c.get('name', '')).strip():
            add(c, 'name', 'MISSING_NAME', '考生姓名不能为空')
        if not is_junior(c.get('junior_id')):
            add(c, 'junior_id', 'INVALID_JUNIOR', '所属初中不存在')
        if not _is_int(c.get('total_score'), 0, 810):
            add(c, 'total_score', 'INVALID_SCORE', '总分应为 0 至 810 的整数')
        if not _is_int(c.get('tie_seq'), 1):
            add(c, 'tie_seq', 'INVALID_TIE_SEQ', '同分序号应为正整数')
        unique(c, c.get('exam_no'), 'exam_no', 'DUPLICATE_EXAM_NO', '考生号重复')
        unique(c, (c.get('total_score'), c.get('tie_seq')), 'tie_seq',
               'DUPLICATE_TIE_SEQ', '同分序号重复')

    plans = {}
    for i, p in enumerate(data['plans'], 1):
        ctx.update(row=i, entity='plans', id=p.get('id'))
        school = schools.get(p.get('school_id'))
        batch = p.get('batch')
        category = {1: 'SELF', 2: 'QUOTA_POOL', 3: 'UNIFIED', 4: 'UNIFIED'}.get(batch)
        if (not _is_int(batch, 1, 4) or category != p.get('category')
                or (school or {}).get('type') != 'HIGH'
                or (school or {}).get('unified_batch') != (4 if batch == 4 else 3)
                or (batch == 1 and not (school or {}).get('self_recruit_flag'))):
            add(p, 'batch', 'INVALID_PLAN', '计划的学校、批次或类别不匹配')
        if not _is_int(p.get('initial_quota'), 0):
            add(p, 'initial_quota', 'INVALID_QUOTA', '初始名额应为非负整数')
        if not _is_int(p.get('control_line'), 0, 810):
            add(p, 'control_line', 'INVALID_LINE', '计划控制线应为 0 至 810 的整数')
        elif rules is not None and p.get('control_line') < rules.get('line_min', 0):
            add(p, 'control_line', 'BELOW_MIN',
                '第 %s 批控制线低于本次最低控制线 %s' % (batch, rules.get('line_min')))
        unique(p, '%s:%s' % (p.get('school_id'), p.get('batch')), 'batch',
               'DUPLICATE_PLAN', '同一高中同一批次只能有一条招生计划')
        plans['%s:%s' % (p.get('school_id'), p.get('batch'))] = p

    if rules is not None:
        for i, p in enumerate(data['plans'], 1):
            ctx.update(row=i, entity='plans', id=p.get('id'))
            if p.get('batch', 0) < 3 and '%s:3' % p.get('school_id') not in plans:
                add(p, 'school_id', 'NO_TARGET', '第一、二批须有本校第三批接收计划')

    allocated = {}
    for i, q in enumerate(data['quota_allocations'], 1):
        ctx.update(row=i, entity='quota_allocations', id=q.get('id'))
        pool = plans.get('%s:2' % q.get('school_id'))
        if not pool or pool.get('id') != q.get('plan_id'):
            add(q, 'plan_id', 'INVALID_POOL', '高中与名额分配池不匹配')
        if not is_junior(q.get('junior_id')):
            add(q, 'junior_id', 'INVALID_JUNIOR', '生源初中不存在')
        if not _is_int(q.get('initial_quota'), 1):
            add(q, 'initial_quota', 'INVALID_QUOTA', '分配名额应为正整数')
        unique(q, (q.get('school_id'), q.get('junior_id')), 'junior_id',
               'DUPLICATE_ALLOCATION', '该高中已向此初中分配名额')
        s = allocated.get(q.get('plan_id'), 0) + (q.get('initial_quota') or 0)
        allocated[q.get('plan_id')] = s
        if pool and s > pool.get('initial_quota', 0):
            add(q, 'initial_quota', 'QUOTA_OVERFLOW', '已分配人数超过第二批计划')

    for i, q in enumerate(data['qualifications'], 1):
        ctx.update(row=i, entity='qualifications', id=q.get('id'))
        if q.get('candidate_id') not in candidates:
            add(q, 'candidate_id', 'INVALID_CANDIDATE', '资格对应的考生不存在')
        if '%s:1' % q.get('school_id') not in plans:
            add(q, 'school_id', 'INVALID_PLAN', '该高中没有自主招生计划')
        if q.get('status') not in ('PASS', 'FAIL'):
            add(q, 'status', 'INVALID_STATUS', '资格状态应为 PASS 或 FAIL')
        unique(q, (q.get('school_id'), q.get('candidate_id')), 'candidate_id',
               'DUPLICATE_QUALIFICATION', '该考生的校内资格重复')
        if q.get('status') == 'PASS':
            if not _is_int(q.get('rank'), 1):
                add(q, 'rank', 'INVALID_RANK', '考核排名应为正整数')
            unique(q, (q.get('school_id'), q.get('rank')), 'rank',
                   'DUPLICATE_RANK', '校内考核排名重复')

    groups = {}
    vol_row = {}
    for i, v in enumerate(data['volunteers'], 1):
        ctx.update(row=i, entity='volunteers', id=v.get('id'))
        vol_row[id(v)] = (i, v.get('id'))
        if v.get('candidate_id') not in candidates:
            add(v, 'candidate_id', 'INVALID_CANDIDATE', '志愿对应的考生不存在')
        if not _is_int(v.get('batch'), 1, 4) or '%s:%s' % (v.get('target_school_id'), v.get('batch')) not in plans:
            add(v, 'target_school_id', 'INVALID_PLAN', '目标高中没有该批次招生计划')
        if not _is_int(v.get('seq'), 1, BATCH_VOL_LIMIT.get(v.get('batch'), 0)):
            add(v, 'seq', 'INVALID_SEQ', '志愿序号超出本批次范围')
        key = '%s:%s' % (v.get('candidate_id'), v.get('batch'))
        unique(v, (key, v.get('target_school_id')), 'target_school_id',
               'DUPLICATE_VOLUNTEER', '同一考生同批次不能重复填报同一高中')
        unique(v, (key, v.get('seq')), 'seq', 'DUPLICATE_SEQ', '同一考生同批次的志愿序号重复')
        groups.setdefault(key, []).append(v)

    for group in groups.values():
        ordered = sorted(group, key=lambda x: x.get('seq', 0))
        for i, v in enumerate(ordered):
            if v.get('seq', 0) > i + 1:
                ctx.update(row=vol_row[id(v)][0], entity='volunteers', id=vol_row[id(v)][1])
                add(v, 'seq', 'VOLUNTEER_GAP', '同一考生同批次的志愿序号应从 1 连续填写')
                break

    return {
        'issues': issues,
        'valid': len(issues) == 0,
        'checked_candidates': len(data['candidates']),
        'checked_plans': len(data['plans']),
    }
