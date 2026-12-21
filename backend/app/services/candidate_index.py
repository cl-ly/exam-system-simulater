"""Build the page index in the same transaction as the admission ledger."""
from sqlalchemy import insert

from app.models import CandidateResult


def index_candidates(db, run_id, dataset, admissions, logs):
    names = {s['id']: s['name'] for s in dataset.schools}
    admitted = {a['candidate_id']: a for a in admissions}
    last = {log['candidate_id']: log for log in logs}
    rows = []
    for c in dataset.candidates:
        cid = c['id']
        a = admitted.get(cid, {})
        log = last.get(cid, {})
        quota = a.get('quota_allocation_id')
        summary = dict(candidate_id=cid, exam_no=c['exam_no'], name=c['name'], junior_id=c['junior_id'],
                       junior_name=names.get(c['junior_id'], ''), total_score=c['total_score'], tie_rank=c['tie_rank'],
                       admitted=bool(a), admitted_batch=a.get('batch'), admitted_school_id=a.get('school_id'),
                       admitted_school_name=names.get(a.get('school_id')), admitted_plan_id=a.get('plan_id'),
                       admitted_vol_order=a.get('vol_order'), last_reason_code=log.get('reason_code'),
                       last_reason_detail=log.get('reason_detail'), ref_plan_id=quota or a.get('plan_id'),
                       plan_scope=('QUOTA_ALLOC' if quota else 'PLAN') if a else None)
        rows.append(dict(run_id=run_id, candidate_id=cid, score=c['total_score'], tie_rank=c['tie_rank'],
                         junior_id=c['junior_id'], admitted=bool(a), batch=a.get('batch'), school_id=a.get('school_id'),
                         name=c['name'], exam_no=c['exam_no'], summary=summary))
        if len(rows) == 1000:
            db.execute(insert(CandidateResult.__table__), rows)
            rows = []
    if rows:
        db.execute(insert(CandidateResult.__table__), rows)
