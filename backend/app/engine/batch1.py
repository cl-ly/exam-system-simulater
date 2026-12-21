"""第一批（自主招生）：资格通过且达计划控制线，按校内唯一考核排名录取至满额。

规则：
1. 只处理 batch==1 的计划（category SELF）；考生须有该批次第 1 志愿指向该校。
2. 依次过滤：前序批次已录 → ALREADY_ADMITTED；低于最低控制线 L → BELOW_L；
   无 PASS 资格 → NO_QUALIFICATION；未达计划控制线 → BELOW_CONTROL。
3. 通过者按校内考核排名 rank 升序，排名靠前者优先，录满即止；名额已满记 RANK_INSUFFICIENT。
4. 本批未用完的名额一次性结转至本校第三批（BATCH1_ROLLOVER）。
"""
from collections import defaultdict

from .rollover import rollover_batch1


def run_batch1(sim):
    b1_plans = [ps for ps in sim.plan_states if ps['batch'] == 1]
    choice_by_candidate = {v['candidate_id']: v for v in sim.snapshot['volunteers']
                           if v['batch'] == 1 and v['seq'] == 1}
    applicants_by_school = defaultdict(list)
    for c in sim.snapshot['candidates']:
        v = choice_by_candidate.get(c['id'])
        if v:
            applicants_by_school[v['target_school_id']].append(c)
    pass_quals = {(q['candidate_id'], q['school_id']): q
                  for q in sim.snapshot['qualifications'] if q['status'] == 'PASS'}

    for ps in b1_plans:
        applicants = applicants_by_school.get(ps['school_id'], [])

        eligible = []
        for c in applicants:
            if c['id'] in sim.admitted:
                sim.log(1, None, 1, ps, c, 'SKIP', 'ALREADY_ADMITTED')
                continue
            if c['total_score'] < sim.line_min:
                sim.log(1, None, 1, ps, c, 'SKIP', 'BELOW_L')
                continue
            qual = pass_quals.get((c['id'], ps['school_id']))
            if not qual:
                sim.log(1, None, 1, ps, c, 'SKIP', 'NO_QUALIFICATION')
                continue
            if not sim.meets_control(c['total_score'], ps['control_line']):
                sim.log(1, None, 1, ps, c, 'SKIP', 'BELOW_CONTROL')
                continue
            eligible.append((c, qual['rank'], qual['id']))

        eligible.sort(key=lambda x: x[1])

        for c, rank, qual_id in eligible:
            before = ps['remain']
            if ps['remain'] > 0:
                sim.admit(c, ps, 1, 1, qual_id)
                sim.log(1, None, 1, ps, c, 'ADMIT', None, before)
            else:
                sim.log(1, None, 1, ps, c, 'SKIP', 'RANK_INSUFFICIENT', before)

    rollover_batch1(sim)
