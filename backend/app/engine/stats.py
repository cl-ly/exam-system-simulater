"""录取统计口径：最低录取分 与 末位考生（总分 / 志愿号 / 同分序号）。

- 最低录取分：该 scope 下所有录取记录的最低总分；
- 末位考生：该 scope 下 admit_order 最大的一条录取（最后一个被录取的考生），
  输出其总分、志愿号、同分序号；
- 无人录取：统计字段返回 null（None），展示层再显示「无」，不得用 0 代替。

字段与 API 统计接口对齐：`admitted_count`、`min_score`、`min_score_tie_rank`、
`last_admitted`（含 `vol_order`、`tie_rank`、`admit_order`、`plan_admit_order`）。
注意：最低录取分 ≠ 末位考生 的总分是可能的——末位考生是「最后录取」的人，
不一定是最低分的人（例：H1 最低录取分 711（第二批张敏），末位考生高远 718（第三批））。
"""

NO_ADMISSION = None


def _plan_order_map(admissions):
    grouped = {}
    for a in admissions:
        grouped.setdefault((a['plan_scope'], a['ref_plan_id']), []).append(a)
    order = {}
    for items in grouped.values():
        for i, a in enumerate(sorted(items, key=lambda x: x['admit_order']), 1):
            order[id(a)] = i
    return order


def _scope_stats(adms, admitted, plan_order):
    if not adms:
        return {'admitted_count': admitted, 'min_score': NO_ADMISSION,
                'min_score_tie_rank': NO_ADMISSION, 'last_admitted': None}
    min_score = min(a['score'] for a in adms)
    min_score_tie_rank = max(
        a['tie_seq'] for a in adms if a['score'] == min_score)
    last = max(adms, key=lambda a: a['admit_order'])
    return {
        'admitted_count': admitted,
        'min_score': min_score,
        'min_score_tie_rank': min_score_tie_rank,
        'last_admitted': {
            'candidate_id': last['candidate_id'],
            'total_score': last['score'],
            'vol_order': last['vol_seq'],
            'tie_rank': last['tie_seq'],
            'admit_order': last['admit_order'],
            'plan_admit_order': plan_order.get(id(last)),
        },
    }


def plan_statistics(result):
    """每条计划状态的统计行（计划维度）。"""
    admissions = result['admissions']
    plan_order = _plan_order_map(admissions)
    rows = []
    for ps in result['plan_states']:
        adms = [a for a in admissions
                if a['plan_scope'] == ps['plan_scope'] and a['ref_plan_id'] == ps['ref_plan_id']]
        row = {'plan_scope': ps['plan_scope'], 'ref_plan_id': ps['ref_plan_id'],
               'school_id': ps['school_id'], 'batch': ps['batch']}
        row.update(_scope_stats(adms, ps['admitted'], plan_order))
        rows.append(row)
    return rows


def school_statistics(result):
    """每所高中（按 school_id 汇总）的统计行。"""
    admissions = result['admissions']
    plan_order = _plan_order_map(admissions)
    school_ids = sorted({ps['school_id'] for ps in result['plan_states']})
    rows = []
    for sid in school_ids:
        adms = [a for a in admissions if a['school_id'] == sid]
        row = {'school_id': sid}
        row.update(_scope_stats(adms, len(adms), plan_order))
        rows.append(row)
    return rows


def junior_statistics(result, snapshot):
    """每所初中的统计行（按录取考生的 junior_id 汇总）。"""
    admissions = result['admissions']
    plan_order = _plan_order_map(admissions)
    cand = {c['id']: c for c in snapshot['candidates']}
    rows = []
    for sid in sorted({s['id'] for s in snapshot['schools'] if s.get('type') == 'JUNIOR'}):
        adms = [a for a in admissions if cand[a['candidate_id']]['junior_id'] == sid]
        row = {'junior_id': sid}
        row.update(_scope_stats(adms, len(adms), plan_order))
        rows.append(row)
    return rows
