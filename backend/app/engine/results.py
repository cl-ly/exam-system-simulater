"""从运行结果推导考生层面结果与原因码（移植自 mock.js 结果查询）。"""


def candidate_results(result, snapshot):
    """返回 [{candidate_id, admitted, admit_batch, admit_school_id, vol_seq, reason_code, ...}]。"""
    adm_by = {a['candidate_id']: a for a in result['admissions']}
    skipped = {}
    for log in result['logs']:
        if log['action'] == 'SKIP':
            skipped[log['candidate_id']] = log['reason_code']

    completed = result['completed_batch']
    pending = {v['candidate_id'] for v in snapshot['volunteers'] if v['batch'] > completed}

    rows = []
    for c in snapshot['candidates']:
        a = adm_by.get(c['id'])
        rows.append({
            'candidate_id': c['id'],
            'name': c.get('name'),
            'admitted': a is not None,
            'admit_batch': a['batch'] if a else None,
            'admit_school_id': a['school_id'] if a else None,
            'vol_seq': a['vol_seq'] if a else None,
            'reason_code': None if a else (skipped.get(c['id']) or ('PENDING' if c['id'] in pending else 'NO_VOLUNTEER')),
        })
    return rows


def candidate_reason(result, snapshot, candidate_id):
    for r in candidate_results(result, snapshot):
        if r['candidate_id'] == candidate_id:
            return r['reason_code']
    return None


def candidate_reasons_map(result, snapshot):
    return {r['candidate_id']: r['reason_code'] for r in candidate_results(result, snapshot)}
