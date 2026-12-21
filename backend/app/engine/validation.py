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


def _school_type(school):
    school_type = school.get('school_type')
    return school_type if school_type is not None else school.get('type')


CATEGORY_ALIASES = {'SELF_ENROLL': 'SELF', 'QUOTA': 'QUOTA_POOL'}
CATEGORY_BY_BATCH = {1: 'SELF', 2: 'QUOTA_POOL', 3: 'UNIFIED', 4: 'UNIFIED'}


def _row_with(row, updates):
    if all(key in row and row.get(key) == value for key, value in updates.items()):
        return row
    new_row = dict(row)
    new_row.update(updates)
    return new_row


def normalize_snapshot(snapshot):
    """接受 API 别名并补齐可由批次推导的默认值，不修改调用方数据。

    已符合引擎快照格式的数据会原样返回，不做整表复制。
    """
    changed = False

    plans = []
    for plan in snapshot.get('plans', []):
        raw_category = plan.get('category')
        category = CATEGORY_ALIASES.get(raw_category, raw_category)
        if category is None:
            category = CATEGORY_BY_BATCH.get(plan.get('batch'))
        updates = {}
        if category is not None and category != raw_category:
            updates['category'] = category
        new_plan = _row_with(plan, updates)
        changed = changed or new_plan is not plan
        plans.append(new_plan)
    normalized_plans = plans
    batch1_schools = {p.get('school_id') for p in normalized_plans if p.get('batch') == 1}

    schools = []
    for school in snapshot.get('schools', []):
        school_type = _school_type(school)
        updates = {}
        if school_type is not None and school.get('type') != school_type:
            updates['type'] = school_type
        if school.get('self_recruit_flag') is None:
            updates['self_recruit_flag'] = school.get('id') in batch1_schools
        new_school = _row_with(school, updates)
        changed = changed or new_school is not school
        schools.append(new_school)

    candidates = []
    for candidate in snapshot.get('candidates', []):
        tie_seq = candidate.get('tie_rank')
        if tie_seq is None:
            tie_seq = candidate.get('tie_seq')
        updates = {}
        if tie_seq is not None and candidate.get('tie_seq') != tie_seq:
            updates['tie_seq'] = tie_seq
        new_candidate = _row_with(candidate, updates)
        changed = changed or new_candidate is not candidate
        candidates.append(new_candidate)

    qualifications = []
    for qualification in snapshot.get('qualifications', []):
        updates = {}
        qualified = qualification.get('qualified')
        if qualified is not None:
            updates['status'] = (('PASS' if qualified else 'FAIL')
                                 if isinstance(qualified, bool) else 'INVALID')
        elif qualification.get('status') is None:
            # 没有 API 字段时保持原引擎字段；缺失状态由 validate_data 拦截。
            pass
        rank = qualification.get('assess_rank')
        if rank is None:
            rank = qualification.get('rank')
        if rank is not None and qualification.get('rank') != rank:
            updates['rank'] = rank
        new_qualification = _row_with(qualification, updates)
        changed = changed or new_qualification is not qualification
        qualifications.append(new_qualification)

    volunteers = []
    for volunteer in snapshot.get('volunteers', []):
        seq = volunteer.get('vol_order')
        if seq is None:
            seq = volunteer.get('seq')
        updates = {}
        if seq is not None and volunteer.get('seq') != seq:
            updates['seq'] = seq
        new_volunteer = _row_with(volunteer, updates)
        changed = changed or new_volunteer is not volunteer
        volunteers.append(new_volunteer)

    if not changed:
        return snapshot
    data = dict(snapshot)
    data.update(plans=normalized_plans, schools=schools, candidates=candidates,
                qualifications=qualifications, volunteers=volunteers)
    return data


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

    for entity in ('schools', 'candidates', 'plans'):
        if not data.get(entity):
            ctx.update(row=0, entity=entity, id=None)
            add(None, entity, 'EMPTY_DATASET', '运行所需数据为空: %s' % entity)
    for entity in ('schools', 'candidates', 'plans', 'quota_allocations',
                   'qualifications', 'volunteers'):
        seen_ids = set()
        for i, row in enumerate(data.get(entity, []), 1):
            rid = row.get('id')
            if not _is_int(rid, 1) or rid in seen_ids:
                ctx.update(row=i, entity=entity, id=rid)
                add(row, 'id', 'INVALID_ID', '主键必须是唯一正整数')
            else:
                seen_ids.add(rid)
    ctx.update(row=0, entity='rules', id=None)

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

    schools = {s['id']: s for s in data.get('schools', []) if _is_int(s.get('id'), 1)}
    is_junior = lambda sid: _school_type(schools.get(sid, {})) == 'JUNIOR'

    for i, s in enumerate(data['schools'], 1):
        ctx.update(row=i, entity='schools', id=s.get('id'))
        if not str(s.get('code', '')).strip():
            add(s, 'code', 'MISSING_CODE', '学校编号不能为空')
        if not str(s.get('name', '')).strip():
            add(s, 'name', 'MISSING_NAME', '学校名称不能为空')
        unique(s, s.get('code'), 'code', 'DUPLICATE_SCHOOL', '学校编号重复')
        if _school_type(s) not in ('JUNIOR', 'HIGH'):
            add(s, 'type', 'INVALID_TYPE', '学校类型应为 HIGH 或 JUNIOR')
        if _school_type(s) == 'HIGH' and s.get('unified_batch') not in (3, 4):
            add(s, 'unified_batch', 'INVALID_BATCH', '高中统招接收批次应为 3 或 4')
        if _school_type(s) == 'JUNIOR' and s.get('unified_batch') is not None:
            add(s, 'unified_batch', 'INVALID_BATCH', '初中不能设置统招批次')
        if s.get('self_recruit_flag') and s.get('unified_batch') != 3:
            add(s, 'self_recruit_flag', 'INVALID_SELF', '只有第三批高中可设置自招')
        if s.get('self_recruit_flag') not in (True, False, None):
            add(s, 'self_recruit_flag', 'INVALID_SELF', '自招标记必须为布尔值')

    candidates = {c['id'] for c in data.get('candidates', []) if _is_int(c.get('id'), 1)}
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
        tie_seq = c.get('tie_rank')
        if tie_seq is None:
            tie_seq = c.get('tie_seq')
        if not _is_int(tie_seq, 1):
            add(c, 'tie_seq', 'INVALID_TIE_SEQ', '同分序号应为正整数')
        unique(c, c.get('exam_no'), 'exam_no', 'DUPLICATE_EXAM_NO', '考生号重复')
        unique(c, (c.get('total_score'), tie_seq), 'tie_seq',
               'DUPLICATE_TIE_SEQ', '同分序号重复')

    plans = {}
    for i, p in enumerate(data['plans'], 1):
        ctx.update(row=i, entity='plans', id=p.get('id'))
        school = schools.get(p.get('school_id'))
        batch = p.get('batch')
        expected_category = {1: 'SELF', 2: 'QUOTA_POOL', 3: 'UNIFIED', 4: 'UNIFIED'}.get(batch)
        raw_category = p.get('category')
        category = CATEGORY_ALIASES.get(raw_category, raw_category)
        category_ok = raw_category is None or category == expected_category
        school_total_batch = 4 if batch == 4 else 3
        if (not _is_int(batch, 1, 4) or not category_ok
                or _school_type(school or {}) != 'HIGH'
                or (school or {}).get('unified_batch') != school_total_batch
                or (batch == 1 and (school or {}).get('self_recruit_flag') is False)):
            add(p, 'batch', 'INVALID_PLAN', '计划的学校、批次或类别不匹配')
        if not _is_int(p.get('initial_quota'), 0):
            add(p, 'initial_quota', 'INVALID_QUOTA', '初始名额应为非负整数')
        control_line = p.get('control_line')
        if control_line is not None:
            if not _is_int(control_line, 0, 810):
                add(p, 'control_line', 'INVALID_LINE', '计划控制线应为 0 至 810 的整数')
            elif rules is not None and control_line < rules.get('line_min', 0):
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
        qualified = q.get('qualified')
        if qualified is not None:
            if isinstance(qualified, bool):
                status = 'PASS' if qualified else 'FAIL'
            else:
                status = 'INVALID'
                add(q, 'qualified', 'INVALID_STATUS', '资格状态应为 PASS 或 FAIL')
        else:
            status = q.get('status')
            if status not in ('PASS', 'FAIL'):
                add(q, 'status', 'INVALID_STATUS', '资格状态应为 PASS 或 FAIL')
        unique(q, (q.get('school_id'), q.get('candidate_id')), 'candidate_id',
               'DUPLICATE_QUALIFICATION', '该考生的校内资格重复')
        rank = q.get('assess_rank')
        if rank is None:
            rank = q.get('rank')
        if status == 'PASS':
            if not _is_int(rank, 1):
                add(q, 'rank', 'INVALID_RANK', '考核排名应为正整数')
            unique(q, (q.get('school_id'), rank), 'rank',
                   'DUPLICATE_RANK', '校内考核排名重复')
        elif rank is not None and not _is_int(rank, 1):
            add(q, 'rank', 'INVALID_RANK', '考核排名应为正整数')

    groups = {}
    vol_row = {}
    for i, v in enumerate(data['volunteers'], 1):
        ctx.update(row=i, entity='volunteers', id=v.get('id'))
        vol_row[id(v)] = (i, v.get('id'))
        if v.get('candidate_id') not in candidates:
            add(v, 'candidate_id', 'INVALID_CANDIDATE', '志愿对应的考生不存在')
        seq = v.get('vol_order')
        if seq is None:
            seq = v.get('seq')
        if not _is_int(v.get('batch'), 1, 4) or '%s:%s' % (v.get('target_school_id'), v.get('batch')) not in plans:
            add(v, 'target_school_id', 'INVALID_PLAN', '目标高中没有该批次招生计划')
        if not _is_int(seq, 1, BATCH_VOL_LIMIT.get(v.get('batch'), 0)):
            add(v, 'seq', 'INVALID_SEQ', '志愿序号超出本批次范围')
        key = '%s:%s' % (v.get('candidate_id'), v.get('batch'))
        unique(v, (key, v.get('target_school_id')), 'target_school_id',
               'DUPLICATE_VOLUNTEER', '同一考生同批次不能重复填报同一高中')
        unique(v, (key, seq), 'seq', 'DUPLICATE_SEQ', '同一考生同批次的志愿序号重复')
        groups.setdefault(key, []).append((seq, v, i))

    for group in groups.values():
        ordered = sorted(group, key=lambda x: x[0] if _is_int(x[0], 1) else 0)
        for i, (seq, v, row_index) in enumerate(ordered):
            if _is_int(seq, 1) and seq > i + 1:
                ctx.update(row=row_index, entity='volunteers', id=v.get('id'))
                add(v, 'seq', 'VOLUNTEER_GAP', '同一考生同批次的志愿序号应从 1 连续填写')
                break

    return {
        'issues': issues,
        'valid': len(issues) == 0,
        'checked_candidates': len(data['candidates']),
        'checked_plans': len(data['plans']),
    }
