"""录取统计口径：最低录取分 与 末位考生（总分 / 志愿号 / 同分序号）。

- 最低录取分：该 scope 下所有录取记录的最低总分；
- 末位考生：该 scope 下 admit_order 最大的一条录取（最后一个被录取的考生），
  输出其总分、志愿号、同分序号；
- 无人录取：最低录取分返回字符串「无」（不是 0），末位考生为 None。

注意：最低录取分 ≠ 末位考生 的总分是可能的——末位考生是「最后录取」的人，
不一定是最低分的人（例：H1 最低录取分 711（第二批张敏），末位考生高远 718（第三批））。
"""

NO_ADMISSION = '无'


def _scope_stats(adms, admitted):
    if not adms:
        return {'admitted': admitted, 'lowest_admitted_score': NO_ADMISSION,
                'last_admitted': None}
    lowest = min(a['score'] for a in adms)
    last = max(adms, key=lambda a: a['admit_order'])
    return {
        'admitted': admitted,
        'lowest_admitted_score': lowest,
        'last_admitted': {
            'candidate_id': last['candidate_id'],
            'total_score': last['score'],
            'vol_seq': last['vol_seq'],
            'tie_seq': last['tie_seq'],
        },
    }


def plan_statistics(result):
    """每条计划状态的统计行（计划维度）。"""
    rows = []
    for ps in result['plan_states']:
        adms = [a for a in result['admissions']
                if a['plan_scope'] == ps['plan_scope'] and a['ref_plan_id'] == ps['ref_plan_id']]
        row = {'plan_scope': ps['plan_scope'], 'ref_plan_id': ps['ref_plan_id'],
               'school_id': ps['school_id'], 'batch': ps['batch']}
        row.update(_scope_stats(adms, ps['admitted']))
        rows.append(row)
    return rows


def school_statistics(result):
    """每所高中（按 school_id 汇总）的统计行。"""
    school_ids = sorted({ps['school_id'] for ps in result['plan_states']})
    rows = []
    for sid in school_ids:
        adms = [a for a in result['admissions'] if a['school_id'] == sid]
        row = {'school_id': sid}
        row.update(_scope_stats(adms, len(adms)))
        rows.append(row)
    return rows


def junior_statistics(result, snapshot):
    """每所初中的统计行（按录取考生的 junior_id 汇总）。"""
    cand = {c['id']: c for c in snapshot['candidates']}
    rows = []
    for sid in sorted({s['id'] for s in snapshot['schools'] if s.get('type') == 'JUNIOR'}):
        adms = [a for a in result['admissions'] if cand[a['candidate_id']]['junior_id'] == sid]
        row = {'junior_id': sid}
        row.update(_scope_stats(adms, len(adms)))
        rows.append(row)
    return rows
