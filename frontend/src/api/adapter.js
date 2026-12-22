const CHANGE_TYPE_MAP = {
  UNCHANGED: 'SAME',
  SAME: 'SAME',
  UNADMITTED_TO_ADMITTED: 'GAIN',
  GAIN: 'GAIN',
  ADMITTED_TO_UNADMITTED: 'LOSS',
  LOSS: 'LOSS',
  BATCH_UPGRADED: 'SHIFT',
  BATCH_DOWNGRADED: 'SHIFT',
  SCHOOL_CHANGED: 'SHIFT',
  VOL_ORDER_CHANGED: 'SHIFT',
  SHIFT: 'SHIFT'
}

const toPercent = (value) => (value == null ? 0 : Number((Number(value) * 100).toFixed(1)))
const toNullableScore = (value) => (value === '无' || value == null ? null : Number(value))

export function pickRuleParams(raw) {
  if (!raw || typeof raw !== 'object') return null
  const rawMode = raw.g1_mode
  const g1Mode = rawMode === 'AUTO_TOP_10' || rawMode === 'AUTO_TOP10' ? 'AUTO_TOP10' : 'MANUAL'
  const rawG1 = raw.line_g1 ?? raw.G1
  return {
    line_min: Number(raw.line_min ?? raw.L ?? 492),
    line_g1: rawG1 === null || rawG1 === undefined ? null : Number(rawG1),
    line_delta: Number(raw.line_delta ?? raw.delta ?? 40),
    control_line_op: raw.control_line_op || '>=',
    g1_mode: g1Mode
  }
}

export function normalizeValidateReport(data) {
  if (!data) return data
  const issues = Array.isArray(data.issues) ? data.issues : Array.isArray(data.errors) ? data.errors : []
  return {
    ...data,
    issues,
    checked_candidates: data.checked_candidates ?? data.summary?.candidates ?? 0,
    checked_plans: data.checked_plans ?? data.summary?.plans ?? 0
  }
}

export function normalizeRun(run) {
  if (!run) return run
  const planStates = Array.isArray(run.plan_states)
    ? run.plan_states.map((ps) => {
        const initial = ps.initial ?? ps.initial_quota ?? 0
        const transferredIn = ps.transferred_in ?? 0
        const transferredOut = ps.transferred_out ?? 0
        return {
          ...ps,
          junior_name: ps.junior_name || (ps.junior_id ? `#${ps.junior_id}` : '-'),
          initial,
          transferred_in: transferredIn,
          transferred_out: transferredOut,
          effective: ps.effective ?? initial + transferredIn,
          admitted: ps.admitted ?? ps.admitted_count ?? 0,
          remain: ps.remain ?? ps.remaining_quota ?? 0
        }
      })
    : undefined
  const juniorNames = new Map(
    (planStates || []).filter((ps) => ps.junior_id != null && ps.junior_name).map((ps) => [ps.junior_id, ps.junior_name])
  )
  const transferLogs = Array.isArray(run.transfer_logs)
    ? run.transfer_logs.map((t) => {
        const juniorId = t.junior_id ?? t.from_junior_id ?? null
        return {
          ...t,
          source_batch: t.source_batch ?? t.from_batch,
          target_batch: t.target_batch ?? t.to_batch,
          junior_id: juniorId,
          junior_name: t.junior_name || t.from_junior_name || (juniorId != null ? juniorNames.get(juniorId) || `#${juniorId}` : '-'),
          reason: t.reason ?? t.note ?? ''
        }
      })
    : undefined
  return {
    ...run,
    status: run.status === 'COMPLETED' ? 'SUCCESS' : run.status,
    rule_params: pickRuleParams(run.rule_params),
    ...(planStates ? { plan_states: planStates } : {}),
    ...(transferLogs ? { transfer_logs: transferLogs } : {})
  }
}

export function normalizeRunList(data) {
  return {
    ...data,
    items: (data?.items || []).map(normalizeRun)
  }
}

function normalizeLastAdmitted(last) {
  if (!last || last === '无') return null
  return {
    candidate_id: last.candidate_id,
    exam_no: last.exam_no,
    candidate_name: last.candidate_name ?? last.name,
    score: last.score ?? last.total_score,
    vol_seq: last.vol_seq ?? last.vol_order,
    tie_seq: last.tie_seq ?? last.tie_rank
  }
}

function expandPlanItem(plan) {
  if (plan.plan_scope) {
    return [{ ...plan, min_score: toNullableScore(plan.min_score), last_admitted: normalizeLastAdmitted(plan.last_admitted) }]
  }
  if (plan.batch === 2 && Array.isArray(plan.junior_allocations) && plan.junior_allocations.length) {
    return plan.junior_allocations.map((alloc) => ({
      plan_scope: 'QUOTA_ALLOC',
      ref_plan_id: alloc.quota_allocation_id ?? `${plan.plan_id}:${alloc.junior_id}`,
      plan_id: plan.plan_id,
      batch: 2,
      category: 'QUOTA_ALLOC',
      school_id: plan.school_id,
      school_code: plan.school_code,
      school_name: plan.school_name,
      junior_id: alloc.junior_id,
      junior_name: alloc.junior_name || '-',
      initial: alloc.initial_quota,
      effective: alloc.initial_quota,
      admitted: alloc.admitted_count,
      remain: alloc.remaining_quota,
      completion_rate: toPercent(alloc.completion_rate),
      min_score: toNullableScore(alloc.min_score),
      last_admitted: normalizeLastAdmitted(alloc.last_admitted)
    }))
  }
  return [
    {
      plan_scope: 'PLAN',
      ref_plan_id: plan.plan_id,
      plan_id: plan.plan_id,
      batch: plan.batch,
      category: plan.category,
      school_id: plan.school_id,
      school_code: plan.school_code,
      school_name: plan.school_name,
      junior_id: null,
      junior_name: '-',
      initial: plan.initial_quota,
      effective: plan.effective_quota,
      admitted: plan.admitted_count,
      remain: plan.remaining_quota,
      completion_rate: toPercent(plan.completion_rate),
      min_score: toNullableScore(plan.min_score),
      last_admitted: normalizeLastAdmitted(plan.last_admitted)
    }
  ]
}

export function normalizePlanResults(data) {
  const items = (data?.items || []).flatMap(expandPlanItem)
  return {
    items,
    total: data?.total ?? items.length,
    page: data?.page ?? 1,
    page_size: data?.page_size ?? items.length
  }
}

export function normalizePlanItemList(data) {
  const items = (data?.items || []).map((item) => {
    if (item.effective !== undefined && item.effective_quota === undefined) {
      return {
        ...item,
        min_score: toNullableScore(item.min_score),
        last_admitted: normalizeLastAdmitted(item.last_admitted)
      }
    }
    return {
      plan_scope: item.plan_scope,
      ref_plan_id: item.ref_plan_id,
      plan_id: item.plan_id,
      batch: item.batch,
      category: item.category,
      school_id: item.school_id,
      school_code: item.school_code,
      school_name: item.school_name,
      junior_id: item.junior_id ?? null,
      junior_name: item.junior_name || '-',
      initial: item.initial_quota ?? 0,
      transferred_in: item.transferred_in ?? 0,
      transferred_out: item.transferred_out ?? 0,
      effective: item.effective_quota ?? item.initial_quota ?? 0,
      admitted: item.admitted_count ?? 0,
      remain: item.remaining_quota ?? 0,
      completion_rate: toPercent(item.completion_rate),
      min_score: toNullableScore(item.min_score),
      last_admitted: normalizeLastAdmitted(item.last_admitted)
    }
  })
  return {
    items,
    total: data?.total ?? items.length,
    page: data?.page ?? 1,
    page_size: data?.page_size ?? items.length
  }
}

export function normalizeInversionList(data) {
  const items = data?.items || []
  return {
    items,
    total: data?.total ?? items.length,
    page: data?.page ?? 1,
    page_size: data?.page_size ?? items.length
  }
}

export function normalizePlanStateList(data) {
  const items = (data?.items || []).map((ps) => {
    const initial = ps.initial ?? ps.initial_quota ?? 0
    const transferredIn = ps.transferred_in ?? 0
    const transferredOut = ps.transferred_out ?? 0
    return {
      ...ps,
      junior_name: ps.junior_name || (ps.junior_id ? `#${ps.junior_id}` : '-'),
      initial,
      transferred_in: transferredIn,
      transferred_out: transferredOut,
      effective: ps.effective ?? initial + transferredIn,
      admitted: ps.admitted ?? ps.admitted_count ?? 0,
      remain: ps.remain ?? ps.remaining_quota ?? 0
    }
  })
  return {
    items,
    total: data?.total ?? items.length,
    page: data?.page ?? 1,
    page_size: data?.page_size ?? items.length
  }
}

export function normalizeTransferLogList(data) {
  const items = (data?.items || []).map((t) => {
    const juniorId = t.junior_id ?? t.from_junior_id ?? null
    return {
      ...t,
      source_batch: t.source_batch ?? t.from_batch,
      target_batch: t.target_batch ?? t.to_batch,
      junior_id: juniorId,
      junior_name: t.junior_name || t.from_junior_name || (juniorId != null ? `#${juniorId}` : '-'),
      reason: t.reason ?? t.note ?? ''
    }
  })
  return {
    items,
    total: data?.total ?? items.length,
    page: data?.page ?? 1,
    page_size: data?.page_size ?? items.length
  }
}

export function normalizeSchoolResults(data) {
  const items = (data?.items || []).map((row) => {
    if (row.total_quota !== undefined && row.overall_min_score !== undefined) return row
    const byBatch = { 1: 0, 2: 0, 3: 0, 4: 0 }
    for (const plan of row.plans || []) {
      byBatch[plan.batch] = (byBatch[plan.batch] || 0) + (plan.admitted_count ?? 0)
    }
    return {
      school_id: row.school_id,
      school_code: row.school_code,
      school_name: row.school_name,
      unified_batch: row.unified_batch,
      total_quota: row.initial_quota,
      admitted: row.admitted_count,
      remain: row.remaining_quota,
      completion_rate: toPercent(row.completion_rate),
      overall_min_score: toNullableScore(row.min_score),
      batch1_admitted: byBatch[1],
      batch2_admitted: byBatch[2],
      batch3_admitted: byBatch[3],
      batch4_admitted: byBatch[4],
      batches: [...new Set((row.plans || []).map((plan) => plan.batch))]
    }
  })
  return {
    items,
    total: data?.total ?? items.length,
    page: data?.page ?? 1,
    page_size: data?.page_size ?? items.length
  }
}

export function normalizeJuniorResults(data) {
  const items = (data?.items || []).map((row) => {
    if (row.admit_rate !== undefined) return row
    return {
      junior_id: row.junior_id,
      junior_code: row.junior_code,
      junior_name: row.junior_name,
      candidate_count: row.candidate_count,
      admitted_count: row.admitted_count,
      unadmitted_count: row.unadmitted_count,
      admit_rate: toPercent(row.admission_rate),
      batch1_admitted: null,
      batch2_admitted: null,
      batch3_admitted: null,
      batch4_admitted: null,
      batch2_quota_total: row.batch2_quota_total ?? 0,
      batch2_admitted_count: row.batch2_admitted_count ?? 0
    }
  })
  return {
    items,
    total: data?.total ?? items.length,
    page: data?.page ?? 1,
    page_size: data?.page_size ?? items.length
  }
}

function deriveInversions(byPlan) {
  const unifiedMin = new Map()
  for (const plan of byPlan || []) {
    if (plan.batch === 3) {
      const score = toNullableScore(plan.min_score)
      if (score !== null) unifiedMin.set(plan.school_id, score)
    }
  }
  const inversions = []
  for (const plan of byPlan || []) {
    if (plan.batch !== 2) continue
    const thirdMin = unifiedMin.get(plan.school_id)
    if (thirdMin === undefined) continue
    for (const alloc of plan.junior_allocations || []) {
      const quotaMin = toNullableScore(alloc.min_score)
      if (quotaMin !== null && quotaMin > thirdMin) {
        inversions.push({
          school_name: plan.school_name,
          junior_name: alloc.junior_name,
          quota_min_score: quotaMin,
          unified_min_score: thirdMin,
          diff: quotaMin - thirdMin
        })
      }
    }
  }
  return inversions
}

export function normalizeStats(data) {
  if (!data) return data
  const ov = data.overview || {}
  const totalQuota = ov.total_quota ?? ov.total_initial_quota ?? 0
  const totalAdmitted = ov.total_admitted ?? ov.admitted_candidates ?? 0
  const completionRate =
    ov.total_quota !== undefined
      ? ov.completion_rate
      : totalQuota
        ? Number(((totalAdmitted / totalQuota) * 100).toFixed(1))
        : 0

  const scoreDistribution = (data.score_distribution || []).map((item) => ({
    band: item.band ?? item.label,
    min: item.min ?? item.min_score,
    max: item.max ?? item.max_score,
    total: item.total ?? item.total_candidates ?? 0,
    admitted: item.admitted ?? item.admitted_candidates ?? 0
  }))

  const batchSummary = Array.isArray(data.batch_summary)
    ? data.batch_summary
    : (data.by_batch || []).map((b) => ({
        batch: b.batch,
        name: `第${b.batch}批`,
        initial: b.initial_quota ?? b.effective_quota ?? 0,
        transferred_in: b.transferred_in ?? 0,
        transferred_out: b.transferred_out ?? 0,
        effective: b.effective_quota,
        admitted: b.admitted_count,
        remain: b.remaining_quota ?? 0,
        rate: toPercent(b.completion_rate),
        min_score: toNullableScore(b.min_score),
        last_admitted: normalizeLastAdmitted(b.last_admitted)
      }))

  return {
    ...data,
    rule_params: pickRuleParams(data.rule_params),
    overview: {
      total_quota: totalQuota,
      total_effective: ov.total_effective ?? ov.total_effective_quota ?? totalQuota,
      total_admitted: totalAdmitted,
      completion_rate: completionRate,
      unadmitted_count: ov.unadmitted_count ?? ov.unadmitted_candidates ?? 0
    },
    score_distribution: scoreDistribution,
    batch_summary: batchSummary,
    inversions: Array.isArray(data.inversions) ? data.inversions : deriveInversions(data.by_plan)
  }
}

export function normalizeCandidateRow(row) {
  return {
    id: row.id ?? row.candidate_id,
    exam_no: row.exam_no,
    name: row.name,
    junior_id: row.junior_id,
    junior_name: row.junior_name,
    total_score: row.total_score,
    tie_seq: row.tie_seq ?? row.tie_rank,
    admitted: Boolean(row.admitted),
    admit_batch: row.admit_batch ?? row.admitted_batch ?? null,
    admit_school_id: row.admit_school_id ?? row.admitted_school_id ?? null,
    admit_school_name: row.admit_school_name ?? row.admitted_school_name ?? null,
    admit_vol_seq: row.admit_vol_seq ?? row.admitted_vol_order ?? null,
    reason_code: row.reason_code ?? row.last_reason_code ?? null
  }
}

export function normalizeCandidateList(data) {
  return {
    ...data,
    items: (data?.items || []).map(normalizeCandidateRow)
  }
}

export function normalizeAdmissionAsCandidate(row) {
  return {
    id: row.candidate_id,
    exam_no: row.candidate_exam_no || '',
    name: row.candidate_name || `#${row.candidate_id}`,
    junior_id: row.junior_id,
    junior_name: row.junior_name || '',
    total_score: row.candidate_score,
    tie_seq: row.candidate_tie_rank,
    admitted: true,
    admit_batch: row.batch,
    admit_school_id: row.school_id,
    admit_school_name: row.school_name || '',
    admit_vol_seq: row.vol_order,
    reason_code: null
  }
}

function normalizeTraceLog(log) {
  return {
    step_seq: log.step_seq ?? log.seq,
    batch: log.batch,
    band_idx: log.band_idx ?? log.band_index ?? null,
    vol_seq: log.vol_seq ?? log.vol_order ?? null,
    school_id: log.school_id ?? log.target_school_id ?? null,
    school_name: log.school_name ?? log.target_school_name ?? '-',
    plan_id: log.plan_id ?? null,
    junior_id: log.junior_id ?? null,
    action: log.action,
    reason_code: log.reason_code ?? null,
    reason_detail: log.reason_detail ?? null,
    remain_before: log.remain_before ?? log.remaining_before ?? null,
    remain_after: log.remain_after ?? log.remaining_after ?? null
  }
}

export function normalizeCandidateTrace(data) {
  if (!data) return data
  if (data.candidate) return data
  const admitted = Boolean(data.admitted)
  return {
    candidate: {
      id: data.candidate_id,
      exam_no: data.exam_no,
      name: data.name,
      junior_id: data.junior_id,
      junior_name: data.junior_name,
      total_score: data.total_score,
      tie_seq: data.tie_seq ?? data.tie_rank
    },
    admission: admitted
      ? {
          batch: data.admitted_batch,
          vol_seq: data.admitted_vol_order,
          school_id: data.admitted_school_id,
          school_name: data.admitted_school_name,
          plan_id: data.admitted_plan_id
        }
      : null,
    volunteers: (data.volunteers || []).map((v) => ({
      batch: v.batch,
      seq: v.seq ?? v.vol_order,
      target_school_id: v.target_school_id,
      school_name: v.school_name ?? v.target_school_name ?? ''
    })),
    logs: (data.traces || []).map(normalizeTraceLog)
  }
}

function outcomeReason(outcome, traces, hasTraces) {
  if (outcome.admitted) return null
  if (!hasTraces) return null
  const lastSkip = [...traces].reverse().find((t) => t.action === 'SKIP' && t.reason_code)
  return lastSkip?.reason_code || 'NO_VOLUNTEER'
}

function normalizeOutcome(outcome, traces, hasTraces) {
  const admitted = Boolean(outcome?.admitted)
  return {
    admitted,
    batch: outcome?.batch ?? null,
    school_id: outcome?.school_id ?? null,
    school_name: admitted ? outcome?.school_name || '' : '未录取',
    vol_seq: outcome?.vol_seq ?? outcome?.vol_order ?? null,
    reason_code: outcome?.reason_code ?? outcomeReason(outcome || {}, traces, hasTraces)
  }
}

export function normalizeCompareResult(data) {
  if (!data || data.target_before) return data
  const target = data.target_candidate
  const mapDiff = (row, hasTraces) => {
    const logsBefore = (row.before_traces || []).map(normalizeTraceLog)
    const logsAfter = (row.after_traces || []).map(normalizeTraceLog)
    const changeType = CHANGE_TYPE_MAP[row.change_type] || 'SAME'
    return {
      candidate_id: row.candidate_id,
      exam_no: row.exam_no,
      name: row.name,
      total_score: row.total_score,
      before: normalizeOutcome(row.before, logsBefore, hasTraces),
      after: normalizeOutcome(row.after, logsAfter, hasTraces),
      changed: changeType !== 'SAME',
      change_type: changeType,
      logs_before: logsBefore,
      logs_after: logsAfter
    }
  }
  const targetDiff = mapDiff(target, true)
  const affected = (data.affected_candidates || []).map((row) => mapDiff(row, false))
  return {
    run_id: data.base_run_id,
    compare_run_id: data.compare_run_id,
    rule_params: pickRuleParams(data.rule_params),
    target_before: targetDiff.before,
    target_after: targetDiff.after,
    target_logs_before: targetDiff.logs_before,
    target_logs_after: targetDiff.logs_after,
    affected_diffs: [targetDiff, ...affected]
  }
}

export async function fetchAllPages(fetchPage, baseParams = {}, pageSize = 500) {
  const items = []
  for (let page = 1; ; page++) {
    const res = await fetchPage({ ...baseParams, page, page_size: pageSize })
    const batch = res?.items || []
    if (!batch.length) break
    items.push(...batch)
    const total = res?.total
    if (total !== undefined && items.length >= total) break
    if (batch.length < pageSize) break
  }
  return items
}
