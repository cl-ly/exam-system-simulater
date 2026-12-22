import test from 'node:test'
import assert from 'node:assert/strict'
import {
  fetchAllPages,
  normalizeAdmissionAsCandidate,
  normalizeCandidateList,
  normalizeCandidateTrace,
  normalizeCompareResult,
  normalizeInversionList,
  normalizeJuniorResults,
  normalizePlanItemList,
  normalizePlanResults,
  normalizePlanStateList,
  normalizeRun,
  normalizeSchoolResults,
  normalizeStats,
  normalizeTransferLogList,
  normalizeValidateReport,
  pickRuleParams
} from '../src/api/adapter.js'
import { mockRequest } from '../src/api/mock.js'

test('school_type 与 type 均可在演示模式筛选高中和初中', async () => {
  const high = await mockRequest({ url: '/schools', params: { school_type: 'HIGH', page: 1, page_size: 20 } })
  const junior = await mockRequest({ url: '/schools', params: { school_type: 'JUNIOR', page: 1, page_size: 20 } })
  assert.equal(high.total, 4)
  assert.equal(junior.total, 2)
  assert.ok(high.items.every((s) => s.type === 'HIGH'))
})

test('pickRuleParams 仅保留 5 个规范键并转换 AUTO_TOP_10', () => {
  const picked = pickRuleParams({
    L: 492,
    G1: 722,
    delta: 40,
    line_min: 500,
    line_g1: 730,
    line_delta: 30,
    g1_mode: 'AUTO_TOP_10',
    control_line_op: '>',
    band_lines: [730, 700]
  })
  assert.deepEqual(picked, {
    line_min: 500,
    line_g1: 730,
    line_delta: 30,
    control_line_op: '>',
    g1_mode: 'AUTO_TOP10'
  })
})

test('normalizeValidateReport 与 normalizeRun 对齐真实后端结构', () => {
  const report = normalizeValidateReport({
    valid: false,
    errors: [{ entity: 'candidate', record_id: 1, field: 'total_score', code: 'INVALID_SCORE', message: '越界' }],
    summary: { candidates: 16, plans: 7 }
  })
  assert.equal(report.checked_candidates, 16)
  assert.equal(report.checked_plans, 7)
  assert.equal(report.issues.length, 1)

  const run = normalizeRun({
    id: 3,
    status: 'COMPLETED',
    rule_params: { L: 492, G1: 712, delta: 40, g1_mode: 'FIXED', control_line_op: '>=' },
    plan_states: [
      { plan_id: 2, school_id: 3, junior_id: 1, junior_name: '华侨中学', batch: 2, initial_quota: 1, transferred_in: 0, transferred_out: 0, admitted_count: 1, remaining_quota: 0 }
    ],
    transfer_logs: [
      { school_id: 3, from_batch: 2, to_batch: 3, from_junior_id: 1, amount: 1, note: 'BATCH2_ROLLOVER' }
    ]
  })
  assert.equal(run.status, 'SUCCESS')
  assert.equal(run.plan_states[0].effective, 1)
  assert.equal(run.transfer_logs[0].junior_name, '华侨中学')
  assert.equal(run.transfer_logs[0].source_batch, 2)
  assert.equal(run.transfer_logs[0].reason, 'BATCH2_ROLLOVER')
})

test('normalizeStats 将比例转百分比并从 by_plan 推导倒挂清单', () => {
  const stats = normalizeStats({
    overview: {
      total_initial_quota: 12,
      total_effective_quota: 12,
      admitted_candidates: 11,
      unadmitted_candidates: 5,
      completion_rate: 0.9167
    },
    score_distribution: [
      { label: '>=712', min_score: 712, max_score: 810, total_candidates: 3, admitted_candidates: 2 }
    ],
    by_batch: [
      { batch: 1, effective_quota: 2, admitted_count: 1, completion_rate: 0.5 }
    ],
    by_plan: [
      {
        plan_id: 2,
        batch: 2,
        school_id: 3,
        school_name: '广雅示范高中',
        junior_allocations: [
          { junior_id: 1, junior_name: '华侨中学', min_score: 720 },
          { junior_id: 2, junior_name: '东风中学', min_score: '无' }
        ]
      },
      { plan_id: 3, batch: 3, school_id: 3, school_name: '广雅示范高中', min_score: 680 }
    ]
  })
  assert.equal(stats.overview.total_quota, 12)
  assert.equal(stats.overview.total_admitted, 11)
  assert.equal(stats.overview.completion_rate, 91.7)
  assert.equal(stats.overview.unadmitted_count, 5)
  assert.deepEqual(stats.score_distribution[0], { band: '>=712', min: 712, max: 810, total: 3, admitted: 2 })
  assert.deepEqual(stats.batch_summary[0], {
    batch: 1,
    name: '第1批',
    initial: 2,
    transferred_in: 0,
    transferred_out: 0,
    effective: 2,
    admitted: 1,
    remain: 0,
    rate: 50,
    min_score: null,
    last_admitted: null
  })
  assert.deepEqual(stats.inversions, [
    { school_name: '广雅示范高中', junior_name: '华侨中学', quota_min_score: 720, unified_min_score: 680, diff: 40 }
  ])
})

test('normalizeSchoolResults / Junior / Plan 展开第二批初中池并统一无值', () => {
  const schools = normalizeSchoolResults({
    items: [
      {
        school_id: 3,
        school_code: 'H1',
        school_name: '广雅示范高中',
        unified_batch: 3,
        initial_quota: 6,
        admitted_count: 5,
        remaining_quota: 1,
        completion_rate: 0.8333,
        min_score: '无',
        plans: [
          { batch: 1, admitted_count: 1 },
          { batch: 2, admitted_count: 2 },
          { batch: 3, admitted_count: 2 }
        ]
      }
    ],
    total: 1
  })
  assert.equal(schools.items[0].overall_min_score, null)
  assert.equal(schools.items[0].completion_rate, 83.3)
  assert.equal(schools.items[0].batch3_admitted, 2)

  const juniors = normalizeJuniorResults({
    items: [
      {
        junior_id: 1,
        junior_code: 'J1',
        junior_name: '华侨中学',
        candidate_count: 8,
        admitted_count: 6,
        unadmitted_count: 2,
        admission_rate: 0.75,
        batch2_quota_total: 2,
        batch2_admitted_count: 2
      }
    ],
    total: 1
  })
  assert.equal(juniors.items[0].admit_rate, 75)
  assert.equal(juniors.items[0].batch1_admitted, null)

  const plans = normalizePlanResults({
    items: [
      {
        plan_id: 2,
        school_id: 3,
        school_code: 'H1',
        school_name: '广雅示范高中',
        batch: 2,
        category: 'QUOTA',
        junior_allocations: [
          {
            quota_allocation_id: 11,
            junior_id: 1,
            junior_name: '华侨中学',
            initial_quota: 1,
            admitted_count: 1,
            remaining_quota: 0,
            completion_rate: 1,
            min_score: 720,
            last_admitted: { candidate_id: 2, exam_no: '20260002', name: '李二', total_score: 720, vol_order: 1, tie_rank: 1 }
          }
        ]
      }
    ],
    total: 1
  })
  assert.equal(plans.items[0].plan_scope, 'QUOTA_ALLOC')
  assert.equal(plans.items[0].ref_plan_id, 11)
  assert.equal(plans.items[0].plan_id, 2)
  assert.equal(plans.items[0].last_admitted.candidate_name, '李二')
})

test('normalizeCandidateList / Trace / Admission / Compare 对齐真实后端', () => {
  const list = normalizeCandidateList({
    items: [{ candidate_id: 7, exam_no: '20260007', name: '林乙', junior_id: 1, junior_name: '华侨中学', total_score: 710, tie_rank: 1, admitted: false, last_reason_code: 'QUOTA_FULL' }],
    total: 1
  })
  assert.equal(list.items[0].id, 7)
  assert.equal(list.items[0].reason_code, 'QUOTA_FULL')

  const admRow = normalizeAdmissionAsCandidate({
    candidate_id: 8,
    candidate_exam_no: '20260008',
    candidate_name: '陈甲',
    junior_id: 2,
    junior_name: '东风中学',
    candidate_score: 690,
    candidate_tie_rank: 1,
    batch: 3,
    school_id: 4,
    school_name: '执信实验高中',
    vol_order: 1
  })
  assert.equal(admRow.id, 8)
  assert.equal(admRow.admit_school_name, '执信实验高中')

  const trace = normalizeCandidateTrace({
    candidate_id: 7,
    exam_no: '20260007',
    name: '林乙',
    junior_id: 1,
    junior_name: '华侨中学',
    total_score: 710,
    tie_rank: 1,
    admitted: false,
    volunteers: [{ batch: 3, vol_order: 2, target_school_id: 4, target_school_name: '执信实验高中' }],
    traces: [{ seq: 1, batch: 3, band_index: 2, vol_order: 2, target_school_id: 4, target_school_name: '执信实验高中', action: 'SKIP', reason_code: 'QUOTA_FULL', remaining_before: 0, remaining_after: 0 }]
  })
  assert.equal(trace.candidate.id, 7)
  assert.equal(trace.admission, null)
  assert.equal(trace.volunteers[0].seq, 2)
  assert.equal(trace.logs[0].remain_before, 0)

  const cmp = normalizeCompareResult({
    base_run_id: 2,
    compare_run_id: null,
    target_candidate: {
      candidate_id: 7,
      exam_no: '20260007',
      name: '林乙',
      total_score: 710,
      before: { admitted: false },
      after: { admitted: true, batch: 3, school_id: 4, school_name: '执信实验高中', vol_order: 1 },
      change_type: 'UNADMITTED_TO_ADMITTED',
      before_traces: [{ seq: 1, batch: 3, vol_order: 2, target_school_id: 4, target_school_name: '执信实验高中', action: 'SKIP', reason_code: 'QUOTA_FULL' }],
      after_traces: [{ seq: 1, batch: 3, vol_order: 1, target_school_id: 4, target_school_name: '执信实验高中', action: 'ADMIT', reason_code: 'ADMITTED' }]
    },
    affected_candidates: [
      {
        candidate_id: 8,
        exam_no: '20260008',
        name: '陈甲',
        total_score: 690,
        before: { admitted: true, batch: 3, school_id: 4, school_name: '执信实验高中', vol_order: 1 },
        after: { admitted: false },
        change_type: 'ADMITTED_TO_UNADMITTED',
        before_traces: [],
        after_traces: []
      }
    ]
  })
  assert.equal(cmp.target_before.reason_code, 'QUOTA_FULL')
  assert.equal(cmp.target_after.school_name, '执信实验高中')
  assert.equal(cmp.affected_diffs.length, 2)
  assert.equal(cmp.affected_diffs[0].change_type, 'GAIN')
  assert.equal(cmp.affected_diffs[1].change_type, 'LOSS')
  assert.equal(cmp.affected_diffs[1].after.reason_code, null)
})

test('fetchAllPages 自动翻页拉全列表', async () => {
  const data = Array.from({ length: 5 }, (_, i) => ({ id: i + 1 }))
  const rows = await fetchAllPages(
    async ({ page, page_size }) => ({
      items: data.slice((page - 1) * page_size, page * page_size),
      total: data.length
    }),
    {},
    2
  )
  assert.equal(rows.length, 5)
})

test('normalizePlanItemList / Inversion / PlanState / TransferLog 分页适配', () => {
  const plans = normalizePlanItemList({
    items: [
      {
        plan_scope: 'QUOTA_ALLOC',
        ref_plan_id: 11,
        plan_id: 2,
        batch: 2,
        category: 'QUOTA_ALLOC',
        school_id: 3,
        school_code: 'H1',
        school_name: '广雅示范高中',
        junior_id: 1,
        junior_name: '华侨中学',
        initial_quota: 2,
        effective_quota: 2,
        admitted_count: 1,
        remaining_quota: 1,
        completion_rate: 0.5,
        min_score: 700,
        last_admitted: { candidate_id: 2, exam_no: '20260002', name: '李二', total_score: 700, vol_order: 1, tie_rank: 1 }
      }
    ],
    total: 57270,
    page: 1,
    page_size: 20
  })
  assert.equal(plans.total, 57270)
  assert.equal(plans.items[0].effective, 2)
  assert.equal(plans.items[0].completion_rate, 50)
  assert.equal(plans.items[0].last_admitted.candidate_name, '李二')

  const inv = normalizeInversionList({
    items: [{ school_name: '南沙示范高中', junior_name: '东风中学', quota_min_score: 672, unified_min_score: 632, diff: 40 }],
    total: 46039,
    page: 1,
    page_size: 20
  })
  assert.equal(inv.total, 46039)
  assert.equal(inv.items[0].diff, 40)

  const ps = normalizePlanStateList({
    items: [{ batch: 1, school_name: '广雅', initial_quota: 10, transferred_in: 0, transferred_out: 2, admitted_count: 8, remaining_quota: 0 }],
    total: 57270
  })
  assert.equal(ps.items[0].effective, 10)
  assert.equal(ps.items[0].junior_name, '-')

  const tl = normalizeTransferLogList({
    items: [{ from_batch: 2, to_batch: 3, school_name: '广雅', from_junior_id: 1, junior_name: '华侨中学', amount: 1, note: 'BATCH2_ROLLOVER' }],
    total: 7597
  })
  assert.equal(tl.items[0].source_batch, 2)
  assert.equal(tl.items[0].reason, 'BATCH2_ROLLOVER')
})
