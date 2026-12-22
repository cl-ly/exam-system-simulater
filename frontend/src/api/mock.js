import { buildGradientBands, calcAutoG1 } from '../utils/bands.js'
import { fail, rejectIssues, validateData } from './validation.js'
import { appendImport, readImport, template } from './importData.js'
import { extendDemo } from './demo.js'

const STORAGE_KEY = 'gz_sim_mock_mode'

export function isMockEnabled() {
  const stored = sessionStorage.getItem(STORAGE_KEY)
  if (stored !== null) return stored === 'true'
  return import.meta.env.VITE_USE_MOCK !== 'false'
}

export function setMockEnabled(val) {
  sessionStorage.setItem(STORAGE_KEY, val ? 'true' : 'false')
}

function meetsControl(score, line, op = '>=') {
  return op === '>' ? score > line : score >= line
}

function createInitialState() {
  const schools = [
    { id: 1, code: 'J1', name: '越秀第一中学（初中）', type: 'JUNIOR', unified_batch: null, self_recruit_flag: false },
    { id: 2, code: 'J2', name: '海珠第二中学（初中）', type: 'JUNIOR', unified_batch: null, self_recruit_flag: false },
    { id: 3, code: 'H1', name: '广雅示范高中', type: 'HIGH', unified_batch: 3, self_recruit_flag: true },
    { id: 4, code: 'H2', name: '执信实验高中', type: 'HIGH', unified_batch: 3, self_recruit_flag: false },
    { id: 5, code: 'H3', name: '东山公办高中', type: 'HIGH', unified_batch: 4, self_recruit_flag: false },
    { id: 6, code: 'H4', name: '南沙示范高中', type: 'HIGH', unified_batch: 3, self_recruit_flag: false }
  ]

  const candidates = [
    { id: 1, year: 2026, exam_no: '20260001', name: '林晨', junior_id: 1, total_score: 730, tie_seq: 1 },
    { id: 2, year: 2026, exam_no: '20260002', name: '陈思', junior_id: 1, total_score: 722, tie_seq: 1 },
    { id: 3, year: 2026, exam_no: '20260003', name: '高远', junior_id: 2, total_score: 718, tie_seq: 1 },
    { id: 4, year: 2026, exam_no: '20260004', name: '周悦', junior_id: 2, total_score: 715, tie_seq: 1 },
    { id: 5, year: 2026, exam_no: '20260005', name: '王宇', junior_id: 1, total_score: 712, tie_seq: 1 },
    { id: 6, year: 2026, exam_no: '20260006', name: '张敏', junior_id: 2, total_score: 711, tie_seq: 1 },
    { id: 7, year: 2026, exam_no: '20260007', name: '林乙', junior_id: 2, total_score: 710, tie_seq: 1 },
    { id: 8, year: 2026, exam_no: '20260008', name: '陈甲', junior_id: 1, total_score: 690, tie_seq: 1 },
    { id: 9, year: 2026, exam_no: '20260009', name: '吴浩', junior_id: 2, total_score: 690, tie_seq: 2 },
    { id: 10, year: 2026, exam_no: '20260010', name: '郑琪', junior_id: 1, total_score: 672, tie_seq: 1 },
    { id: 11, year: 2026, exam_no: '20260011', name: '黄涛', junior_id: 2, total_score: 671, tie_seq: 1 },
    { id: 12, year: 2026, exam_no: '20260012', name: '刘晴', junior_id: 1, total_score: 632, tie_seq: 1 },
    { id: 13, year: 2026, exam_no: '20260013', name: '何俊', junior_id: 2, total_score: 592, tie_seq: 1 },
    { id: 14, year: 2026, exam_no: '20260014', name: '徐畅', junior_id: 1, total_score: 552, tie_seq: 1 },
    { id: 15, year: 2026, exam_no: '20260015', name: '马宁', junior_id: 2, total_score: 492, tie_seq: 1 },
    { id: 16, year: 2026, exam_no: '20260016', name: '赵阳', junior_id: 1, total_score: 491, tie_seq: 1 }
  ]

  const plans = [
    { id: 1, year: 2026, school_id: 3, batch: 1, category: 'SELF', initial_quota: 2, control_line: 632 },
    { id: 2, year: 2026, school_id: 3, batch: 2, category: 'QUOTA_POOL', initial_quota: 2, control_line: 492 },
    { id: 3, year: 2026, school_id: 3, batch: 3, category: 'UNIFIED', initial_quota: 1, control_line: 492 },
    { id: 4, year: 2026, school_id: 4, batch: 3, category: 'UNIFIED', initial_quota: 1, control_line: 492 },
    { id: 5, year: 2026, school_id: 6, batch: 2, category: 'QUOTA_POOL', initial_quota: 2, control_line: 492 },
    { id: 6, year: 2026, school_id: 6, batch: 3, category: 'UNIFIED', initial_quota: 1, control_line: 492 },
    { id: 7, year: 2026, school_id: 5, batch: 4, category: 'UNIFIED', initial_quota: 3, control_line: 492 }
  ]

  const quotaAllocations = [
    { id: 1, year: 2026, plan_id: 2, school_id: 3, junior_id: 1, initial_quota: 1 },
    { id: 2, year: 2026, plan_id: 2, school_id: 3, junior_id: 2, initial_quota: 1 },
    { id: 3, year: 2026, plan_id: 5, school_id: 6, junior_id: 1, initial_quota: 1 },
    { id: 4, year: 2026, plan_id: 5, school_id: 6, junior_id: 2, initial_quota: 1 }
  ]

  const qualifications = [
    { id: 1, year: 2026, candidate_id: 1, school_id: 3, status: 'PASS', rank: 1 },
    { id: 2, year: 2026, candidate_id: 2, school_id: 3, status: 'PASS', rank: 2 },
    { id: 3, year: 2026, candidate_id: 16, school_id: 3, status: 'PASS', rank: 3 }
  ]

  const volunteers = [
    { id: 1, year: 2026, candidate_id: 1, batch: 1, seq: 1, target_school_id: 3 },
    { id: 2, year: 2026, candidate_id: 16, batch: 1, seq: 1, target_school_id: 3 },
    { id: 3, year: 2026, candidate_id: 5, batch: 2, seq: 1, target_school_id: 3 },
    { id: 4, year: 2026, candidate_id: 6, batch: 2, seq: 1, target_school_id: 3 },
    { id: 5, year: 2026, candidate_id: 10, batch: 2, seq: 1, target_school_id: 6 },
    { id: 6, year: 2026, candidate_id: 1, batch: 3, seq: 1, target_school_id: 3 },
    { id: 7, year: 2026, candidate_id: 2, batch: 3, seq: 1, target_school_id: 3 },
    { id: 8, year: 2026, candidate_id: 3, batch: 3, seq: 1, target_school_id: 3 },
    { id: 9, year: 2026, candidate_id: 4, batch: 3, seq: 1, target_school_id: 3 },
    { id: 10, year: 2026, candidate_id: 5, batch: 3, seq: 1, target_school_id: 3 },
    { id: 11, year: 2026, candidate_id: 7, batch: 3, seq: 1, target_school_id: 3 },
    { id: 12, year: 2026, candidate_id: 7, batch: 3, seq: 2, target_school_id: 4 },
    { id: 13, year: 2026, candidate_id: 8, batch: 3, seq: 1, target_school_id: 4 },
    { id: 14, year: 2026, candidate_id: 9, batch: 3, seq: 1, target_school_id: 3 },
    { id: 15, year: 2026, candidate_id: 11, batch: 3, seq: 1, target_school_id: 3 },
    { id: 16, year: 2026, candidate_id: 11, batch: 3, seq: 2, target_school_id: 6 },
    { id: 17, year: 2026, candidate_id: 12, batch: 3, seq: 1, target_school_id: 6 },
    { id: 18, year: 2026, candidate_id: 13, batch: 3, seq: 1, target_school_id: 6 },
    { id: 19, year: 2026, candidate_id: 14, batch: 4, seq: 1, target_school_id: 5 },
    { id: 20, year: 2026, candidate_id: 15, batch: 4, seq: 1, target_school_id: 5 }
  ]

  return {
    schools,
    candidates,
    plans,
    quota_allocations: quotaAllocations,
    qualifications,
    volunteers,
    runs: [],
    nextId: 100
  }
}

let db = createInitialState()

function clone(obj) {
  return JSON.parse(JSON.stringify(obj))
}

function hashString(str) {
  let h = 2166136261
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return (h >>> 0).toString(16).padStart(8, '0') + 'a4f9c2'
}

function resolveRuleParams(snapshot, rawParams = {}) {
  const lineMin = Number(rawParams.line_min ?? 492)
  const lineDelta = Number(rawParams.line_delta ?? 40)
  const controlOp = rawParams.control_line_op ?? '>='
  const g1Mode = rawParams.g1_mode ?? 'MANUAL'
  const lineG1 =
    g1Mode === 'AUTO_TOP10'
      ? calcAutoG1(snapshot.candidates, lineMin)
      : Number(rawParams.line_g1 ?? 712)
  return {
    line_min: lineMin,
    line_g1: lineG1,
    line_delta: lineDelta,
    control_line_op: controlOp,
    g1_mode: g1Mode
  }
}

function executeSimulation(snapshot, rawRuleParams, targetBatch = 4, prevState = null) {
  const ruleParams = resolveRuleParams(snapshot, rawRuleParams)
  rejectIssues(validateData(snapshot, ruleParams).issues)
  const { line_min: L, line_g1: G1, line_delta: delta, control_line_op: controlOp } = ruleParams
  const bands = buildGradientBands(G1, delta, L)
  const schoolMap = Object.fromEntries(snapshot.schools.map((s) => [s.id, s]))
  const candMap = Object.fromEntries(snapshot.candidates.map((c) => [c.id, c]))

  const planStates = prevState
    ? clone(prevState.planStates)
    : [
        ...snapshot.plans
          .filter((p) => p.category !== 'QUOTA_POOL')
          .map((p) => ({
            plan_scope: 'PLAN',
            ref_plan_id: p.id,
            school_id: p.school_id,
            junior_id: null,
            batch: p.batch,
            category: p.category,
            control_line: p.control_line,
            initial: p.initial_quota,
            transferred_in: 0,
            transferred_out: 0,
            effective: p.initial_quota,
            admitted: 0,
            remain: p.initial_quota
          })),
        ...snapshot.quota_allocations.map((q) => {
          const parentPlan = snapshot.plans.find((p) => p.id === q.plan_id)
          return {
            plan_scope: 'QUOTA_ALLOC',
            ref_plan_id: q.id,
            school_id: q.school_id,
            junior_id: q.junior_id,
            batch: 2,
            category: 'QUOTA_ALLOC',
            control_line: parentPlan.control_line,
            initial: q.initial_quota,
            transferred_in: 0,
            transferred_out: 0,
            effective: q.initial_quota,
            admitted: 0,
            remain: q.initial_quota
          }
        })
      ]

  const admissions = prevState ? clone(prevState.admissions) : []
  const logs = prevState ? clone(prevState.logs) : []
  const transfers = prevState ? clone(prevState.transfers) : []
  // 未分配到初中的名额只在初始化时回补统招，后续批次继承已调整的账本。
  if (!prevState) {
    for (const pool of snapshot.plans.filter((p) => p.batch === 2)) {
      const assigned = snapshot.quota_allocations
        .filter((q) => q.plan_id === pool.id)
        .reduce((sum, q) => sum + q.initial_quota, 0)
      const amount = pool.initial_quota - assigned
      if (!amount) continue
      const target = planStates.find((p) => p.batch === 3 && p.school_id === pool.school_id)
      target.initial += amount
      target.effective += amount
      target.remain += amount
      transfers.push({
        source_plan_scope: 'PLAN', source_plan_id: pool.id, source_batch: 2,
        school_id: pool.school_id, junior_id: null, target_plan_id: target.ref_plan_id,
        target_batch: 3, amount, reason: 'INIT_ADJUST'
      })
    }
  }
  const admittedCandIds = new Set(admissions.map((a) => a.candidate_id))
  const startBatch = prevState ? prevState.completedBatch + 1 : 1
  let stepSeq = logs.length + 1
  let admitOrder = admissions.length + 1

  const choices = new Map(snapshot.volunteers.map((v) => [`${v.candidate_id}:${v.batch}:${v.seq}`, v]))
  const volLookup = (candId, batch, seq) => choices.get(`${candId}:${batch}:${seq}`)

  for (let batch = startBatch; batch <= targetBatch; batch++) {
    if (batch === 1) {
      const b1Plans = planStates.filter((ps) => ps.batch === 1)
      for (const ps of b1Plans) {
        const applicants = snapshot.candidates.filter((c) => {
          const v = volLookup(c.id, 1, 1)
          return v && v.target_school_id === ps.school_id
        })
        const eligible = []
        for (const c of applicants) {
          if (admittedCandIds.has(c.id)) {
            logs.push({
              step_seq: stepSeq++,
              batch,
              band_idx: null,
              vol_seq: 1,
              school_id: ps.school_id,
              junior_id: c.junior_id,
              candidate_id: c.id,
              action: 'SKIP',
              reason_code: 'ALREADY_ADMITTED',
              remain_before: ps.remain,
              remain_after: ps.remain
            })
            continue
          }
          if (c.total_score < L) {
            logs.push({
              step_seq: stepSeq++,
              batch,
              band_idx: null,
              vol_seq: 1,
              school_id: ps.school_id,
              junior_id: c.junior_id,
              candidate_id: c.id,
              action: 'SKIP',
              reason_code: 'BELOW_L',
              remain_before: ps.remain,
              remain_after: ps.remain
            })
            continue
          }
          const qual = snapshot.qualifications.find(
            (q) => q.candidate_id === c.id && q.school_id === ps.school_id && q.status === 'PASS'
          )
          if (!qual) {
            logs.push({
              step_seq: stepSeq++,
              batch,
              band_idx: null,
              vol_seq: 1,
              school_id: ps.school_id,
              junior_id: c.junior_id,
              candidate_id: c.id,
              action: 'SKIP',
              reason_code: 'NO_QUALIFICATION',
              remain_before: ps.remain,
              remain_after: ps.remain
            })
            continue
          }
          if (!meetsControl(c.total_score, ps.control_line, controlOp)) {
            logs.push({
              step_seq: stepSeq++,
              batch,
              band_idx: null,
              vol_seq: 1,
              school_id: ps.school_id,
              junior_id: c.junior_id,
              candidate_id: c.id,
              action: 'SKIP',
              reason_code: 'BELOW_CONTROL',
              remain_before: ps.remain,
              remain_after: ps.remain
            })
            continue
          }
          eligible.push({ c, rank: qual.rank })
        }
        eligible.sort((a, b) => a.rank - b.rank)
        for (const { c } of eligible) {
          const before = ps.remain
          if (ps.remain > 0) {
            ps.admitted++
            ps.remain--
            admittedCandIds.add(c.id)
            admissions.push({
              candidate_id: c.id,
              school_id: ps.school_id,
              batch,
              plan_scope: ps.plan_scope,
              ref_plan_id: ps.ref_plan_id,
              vol_seq: 1,
              score: c.total_score,
              tie_seq: c.tie_seq,
              admit_order: admitOrder++
            })
            logs.push({
              step_seq: stepSeq++,
              batch,
              band_idx: null,
              vol_seq: 1,
              school_id: ps.school_id,
              junior_id: c.junior_id,
              candidate_id: c.id,
              action: 'ADMIT',
              reason_code: null,
              remain_before: before,
              remain_after: ps.remain
            })
          } else {
            logs.push({
              step_seq: stepSeq++,
              batch,
              band_idx: null,
              vol_seq: 1,
              school_id: ps.school_id,
              junior_id: c.junior_id,
              candidate_id: c.id,
              action: 'SKIP',
              reason_code: 'RANK_INSUFFICIENT',
              remain_before: before,
              remain_after: before
            })
          }
        }
        if (ps.remain > 0) {
          const target = planStates.find((t) => t.batch === 3 && t.school_id === ps.school_id)
          if (target) {
            const amt = ps.remain
            ps.transferred_out += amt
            ps.remain = 0
            target.transferred_in += amt
            target.effective = target.initial + target.transferred_in
            target.remain += amt
            transfers.push({
              source_plan_scope: ps.plan_scope,
              source_plan_id: ps.ref_plan_id,
              source_batch: 1,
              school_id: ps.school_id,
              junior_id: null,
              target_plan_id: target.ref_plan_id,
              target_batch: 3,
              amount: amt,
              reason: 'BATCH1_ROLLOVER'
            })
          }
        }
      }
    } else {
      const prevAdmittedVols = snapshot.volunteers
        .filter((v) => v.batch === batch && admittedCandIds.has(v.candidate_id))
        .sort((a, b) => a.candidate_id - b.candidate_id || a.seq - b.seq)
      for (const v of prevAdmittedVols) {
        const c = candMap[v.candidate_id]
        if (!c) continue
        const ps = planStates.find(
          (p) => p.batch === batch && p.school_id === v.target_school_id && (batch !== 2 || p.junior_id === c.junior_id)
        )
        logs.push({
          step_seq: stepSeq++,
          batch,
          band_idx: null,
          vol_seq: v.seq,
          school_id: v.target_school_id,
          junior_id: c.junior_id,
          candidate_id: c.id,
          action: 'SKIP',
          reason_code: 'ALREADY_ADMITTED',
          remain_before: ps?.remain ?? 0,
          remain_after: ps?.remain ?? 0
        })
      }

      const maxVol = batch === 2 ? 3 : 6
      for (const band of bands) {
        for (let volSeq = 1; volSeq <= maxVol; volSeq++) {
          const pools = planStates.filter((ps) => ps.batch === batch)
          if (batch === 2) {
            const batch2Cands = snapshot.candidates.filter(
              (c) => !admittedCandIds.has(c.id) && c.total_score >= band.min && c.total_score < band.max
            )
            for (const c of batch2Cands) {
              const v = volLookup(c.id, 2, volSeq)
              if (v) {
                const hasPool = pools.some((p) => p.school_id === v.target_school_id && p.junior_id === c.junior_id)
                if (!hasPool) {
                  logs.push({
                    step_seq: stepSeq++,
                    batch,
                    band_idx: band.idx,
                    vol_seq: volSeq,
                    school_id: v.target_school_id,
                    junior_id: c.junior_id,
                    candidate_id: c.id,
                    action: 'SKIP',
                    reason_code: 'NOT_IN_POOL',
                    remain_before: 0,
                    remain_after: 0
                  })
                }
              }
            }
          }

          for (const ps of pools) {
            const group = snapshot.candidates
              .filter((c) => {
                if (admittedCandIds.has(c.id)) return false
                if (c.total_score < band.min || c.total_score >= band.max) return false
                const v = volLookup(c.id, batch, volSeq)
                if (!v || v.target_school_id !== ps.school_id) return false
                if (batch === 2 && c.junior_id !== ps.junior_id) return false
                return true
              })
              .sort((a, b) => b.total_score - a.total_score || a.tie_seq - b.tie_seq)

            for (const c of group) {
              const before = ps.remain
              if (!meetsControl(c.total_score, ps.control_line, controlOp)) {
                logs.push({
                  step_seq: stepSeq++,
                  batch,
                  band_idx: band.idx,
                  vol_seq: volSeq,
                  school_id: ps.school_id,
                  junior_id: c.junior_id,
                  candidate_id: c.id,
                  action: 'SKIP',
                  reason_code: 'BELOW_CONTROL',
                  remain_before: before,
                  remain_after: before
                })
                continue
              }
              if (ps.remain > 0) {
                ps.admitted++
                ps.remain--
                admittedCandIds.add(c.id)
                admissions.push({
                  candidate_id: c.id,
                  school_id: ps.school_id,
                  batch,
                  plan_scope: ps.plan_scope,
                  ref_plan_id: ps.ref_plan_id,
                  vol_seq: volSeq,
                  score: c.total_score,
                  tie_seq: c.tie_seq,
                  admit_order: admitOrder++
                })
                logs.push({
                  step_seq: stepSeq++,
                  batch,
                  band_idx: band.idx,
                  vol_seq: volSeq,
                  school_id: ps.school_id,
                  junior_id: c.junior_id,
                  candidate_id: c.id,
                  action: 'ADMIT',
                  reason_code: null,
                  remain_before: before,
                  remain_after: ps.remain
                })
              } else {
                logs.push({
                  step_seq: stepSeq++,
                  batch,
                  band_idx: band.idx,
                  vol_seq: volSeq,
                  school_id: ps.school_id,
                  junior_id: c.junior_id,
                  candidate_id: c.id,
                  action: 'SKIP',
                  reason_code: 'QUOTA_FULL',
                  remain_before: before,
                  remain_after: before
                })
              }
            }
          }
        }
      }

      if (batch === 2) {
        for (const ps of planStates.filter((p) => p.batch === 2 && p.remain > 0)) {
          const target = planStates.find((t) => t.batch === 3 && t.school_id === ps.school_id)
          if (target) {
            const amt = ps.remain
            ps.transferred_out += amt
            ps.remain = 0
            target.transferred_in += amt
            target.effective = target.initial + target.transferred_in
            target.remain += amt
            transfers.push({
              source_plan_scope: ps.plan_scope,
              source_plan_id: ps.ref_plan_id,
              source_batch: 2,
              school_id: ps.school_id,
              junior_id: ps.junior_id,
              target_plan_id: target.ref_plan_id,
              target_batch: 3,
              amount: amt,
              reason: 'BATCH2_ROLLOVER'
            })
          }
        }
      }
    }
  }

  if (targetBatch >= 1) {
    for (const c of snapshot.candidates) {
      if (c.total_score < L && !logs.some((l) => l.candidate_id === c.id && l.reason_code === 'BELOW_L')) {
        logs.push({
          step_seq: stepSeq++,
          batch: 0,
          band_idx: null,
          vol_seq: null,
          school_id: null,
          junior_id: c.junior_id,
          candidate_id: c.id,
          action: 'SKIP',
          reason_code: 'BELOW_L',
          remain_before: 0,
          remain_after: 0
        })
      }
    }
  }

  const uniqueOk = new Set(admissions.map((a) => a.candidate_id)).size === admissions.length
  const overCapOk = planStates.every((p) => p.admitted <= p.effective)
  const validAdmissionOk = admissions.every((a) => {
    const c = candMap[a.candidate_id]
    if (!c || c.total_score < L) return false
    const ps = planStates.find((p) => p.plan_scope === a.plan_scope && p.ref_plan_id === a.ref_plan_id)
    if (!ps || !meetsControl(c.total_score, ps.control_line, controlOp)) return false
    const vol = volLookup(a.candidate_id, a.batch, a.vol_seq)
    if (vol?.target_school_id !== a.school_id) return false
    if (a.batch === 1) {
      const qual = snapshot.qualifications.find(
        (q) => q.candidate_id === a.candidate_id && q.school_id === a.school_id && q.status === 'PASS'
      )
      if (!qual) return false
    }
    if (a.batch === 2 && ps.junior_id !== c.junior_id) return false
    return true
  })
  const schoolBalance = new Map()
  for (const p of snapshot.plans) {
    schoolBalance.set(p.school_id, (schoolBalance.get(p.school_id) || 0) + p.initial_quota)
  }
  for (const p of planStates) {
    schoolBalance.set(p.school_id, schoolBalance.get(p.school_id) - p.admitted - p.remain)
  }
  const conserveOk = [...schoolBalance.values()].every((balance) => balance === 0) &&
    planStates.every((p) => p.initial + p.transferred_in - p.transferred_out === p.admitted + p.remain)
  const totalAdmittedFromPlans = planStates.reduce((acc, p) => acc + p.admitted, 0)
  const statsOk = totalAdmittedFromPlans === admissions.length
  const invariants = {
    unique_admission: uniqueOk,
    no_over_capacity: overCapOk,
    valid_admission: validAdmissionOk,
    plan_conservation: conserveOk,
    stats_consistent: statsOk
  }

  return {
    completedBatch: targetBatch,
    ruleParams,
    planStates,
    admissions,
    logs,
    transfers,
    invariants,
    schoolMap,
    candMap
  }
}

function buildRunRecord(snapshot, rawRuleParams, mode, targetBatch, parentRunId = null) {
  const prevRun = parentRunId == null ? null : getRun(parentRunId)
  if (mode === 'BATCH') {
    if (!Number.isInteger(targetBatch) || targetBatch > 4 || targetBatch !== (prevRun?.target_batch ?? 0) + 1 ||
        (prevRun && (prevRun.mode !== 'BATCH' || prevRun.status !== 'SUCCESS'))) {
      fail('target_batch', 'INVALID_BATCH', '请从第一批开始，按顺序执行下一批')
    }
  } else if (mode !== 'FULL' || prevRun) {
    fail('mode', 'INVALID_MODE', '完整运行须从第一批重新开始')
  }
  const effectiveSnap = prevRun ? prevRun._snapshot : snapshot
  const rules = resolveRuleParams(effectiveSnap, { ...prevRun?.rule_params, ...rawRuleParams })
  if (prevRun && Object.keys(rules).some((key) => rules[key] !== prevRun.rule_params[key])) {
    fail('rule_params', 'RULES_CHANGED', '参数已变化，请重新执行第一批或完整运行')
  }
  const sim = executeSimulation(effectiveSnap, rules, targetBatch, prevRun?._sim)
  const id = db.runs.length + 1
  const dataVersion = hashString(JSON.stringify(effectiveSnap))
  const resultHash = hashString(JSON.stringify(sim.admissions))
  const allOk = Object.values(sim.invariants).every(Boolean)
  const now = new Date().toISOString()
  const run = {
    id,
    year: 2026,
    parent_run_id: parentRunId ? Number(parentRunId) : null,
    mode,
    target_batch: targetBatch,
    rule_params: sim.ruleParams,
    data_version: dataVersion,
    result_hash: resultHash,
    status: allOk ? 'SUCCESS' : 'FAILED',
    started_at: now,
    finished_at: now,
    plan_states: sim.planStates.map((ps) => ({
      ...ps,
      school_name: sim.schoolMap[ps.school_id]?.name || `学校${ps.school_id}`,
      junior_name: ps.junior_id ? sim.schoolMap[ps.junior_id]?.name || `初中${ps.junior_id}` : '-'
    })),
    transfer_logs: sim.transfers.map((t) => ({
      ...t,
      school_name: sim.schoolMap[t.school_id]?.name || `学校${t.school_id}`,
      junior_name: t.junior_id ? sim.schoolMap[t.junior_id]?.name : '-'
    })),
    invariants: sim.invariants,
    _snapshot: effectiveSnap,
    _sim: sim
  }
  db.runs.unshift(run)
  return run
}

function currentSnapshot() {
  return clone({
    schools: db.schools,
    candidates: db.candidates,
    plans: db.plans,
    quota_allocations: db.quota_allocations,
    qualifications: db.qualifications,
    volunteers: db.volunteers
  })
}

// 保留初始化时的独立快照，体验案例时无需覆盖当前数据。
const exampleRun = buildRunRecord(currentSnapshot(), {}, 'FULL', 4)
exampleRun.is_example = true

function getRun(runId) {
  const run = db.runs.find((r) => r.id === Number(runId))
  if (!run) fail('run_id', 'INVALID_RUN', '运行记录不存在，请重新选择')
  return run
}

function buildPlanStats(run) {
  const { planStates, admissions, schoolMap, candMap } = run._sim
  return planStates.map((ps) => {
    const matched = admissions
      .filter((a) => a.plan_scope === ps.plan_scope && a.ref_plan_id === ps.ref_plan_id)
      .sort((a, b) => a.admit_order - b.admit_order)
    const minScore = matched.length ? Math.min(...matched.map((m) => m.score)) : null
    const last = matched.length ? matched[matched.length - 1] : null
    return {
      plan_scope: ps.plan_scope,
      ref_plan_id: ps.ref_plan_id,
      batch: ps.batch,
      category: ps.category,
      school_id: ps.school_id,
      school_code: schoolMap[ps.school_id]?.code,
      school_name: schoolMap[ps.school_id]?.name,
      junior_id: ps.junior_id,
      junior_name: ps.junior_id ? schoolMap[ps.junior_id]?.name : '-',
      initial: ps.initial,
      transferred_in: ps.transferred_in,
      transferred_out: ps.transferred_out,
      effective: ps.effective,
      admitted: ps.admitted,
      remain: ps.remain,
      completion_rate: ps.effective ? Number(((ps.admitted / ps.effective) * 100).toFixed(1)) : 0,
      min_score: minScore,
      last_admitted: last
        ? {
            candidate_id: last.candidate_id,
            candidate_name: candMap[last.candidate_id]?.name,
            score: last.score,
            vol_seq: last.vol_seq,
            tie_seq: last.tie_seq
          }
        : null
    }
  })
}

function buildSchoolStats(run) {
  const { planStates, admissions } = run._sim
  const highSchools = run._snapshot.schools.filter((s) => s.type === 'HIGH')
  return highSchools.map((s) => {
    const sPlans = planStates.filter((p) => p.school_id === s.id)
    const sAdms = admissions.filter((a) => a.school_id === s.id)
    const totalQuota = sPlans.reduce((sum, p) => sum + p.initial, 0)
    const admitted = sAdms.length
    const remain = sPlans.reduce((sum, p) => sum + p.remain, 0)
    const overallMinScore = sAdms.length ? Math.min(...sAdms.map((a) => a.score)) : null
    return {
      school_id: s.id,
      school_code: s.code,
      school_name: s.name,
      unified_batch: s.unified_batch,
      total_quota: totalQuota,
      admitted,
      remain,
      completion_rate: totalQuota ? Number(((admitted / totalQuota) * 100).toFixed(1)) : 0,
      overall_min_score: overallMinScore,
      batch1_admitted: sAdms.filter((a) => a.batch === 1).length,
      batch2_admitted: sAdms.filter((a) => a.batch === 2).length,
      batch3_admitted: sAdms.filter((a) => a.batch === 3).length,
      batch4_admitted: sAdms.filter((a) => a.batch === 4).length
    }
  })
}

function buildJuniorStats(run) {
  const { admissions } = run._sim
  const admByCand = new Map(admissions.map((a) => [a.candidate_id, a]))
  const juniorSchools = run._snapshot.schools.filter((s) => s.type === 'JUNIOR')
  return juniorSchools.map((j) => {
    const cands = run._snapshot.candidates.filter((c) => c.junior_id === j.id)
    const adms = cands.map((c) => admByCand.get(c.id)).filter(Boolean)
    const total = cands.length
    const admittedCount = adms.length
    return {
      junior_id: j.id,
      junior_code: j.code,
      junior_name: j.name,
      candidate_count: total,
      admitted_count: admittedCount,
      unadmitted_count: total - admittedCount,
      admit_rate: total ? Number(((admittedCount / total) * 100).toFixed(1)) : 0,
      batch1_admitted: adms.filter((a) => a.batch === 1).length,
      batch2_admitted: adms.filter((a) => a.batch === 2).length,
      batch3_admitted: adms.filter((a) => a.batch === 3).length,
      batch4_admitted: adms.filter((a) => a.batch === 4).length
    }
  })
}

function decorateEntityRows(key, list) {
  const schoolMap = Object.fromEntries(db.schools.map((s) => [s.id, s]))
  const candMap = Object.fromEntries(db.candidates.map((c) => [c.id, c]))
  if (key === 'candidates') {
    return list.map((c) => ({
      ...c,
      junior_name: schoolMap[c.junior_id] ? `${schoolMap[c.junior_id].code} ${schoolMap[c.junior_id].name}` : ''
    }))
  }
  if (key === 'plans') {
    const allocSums = {}
    for (const q of db.quota_allocations) {
      allocSums[q.plan_id] = (allocSums[q.plan_id] || 0) + Number(q.initial_quota || 0)
    }
    return list.map((p) => ({
      ...p,
      school_name: schoolMap[p.school_id] ? `${schoolMap[p.school_id].code} ${schoolMap[p.school_id].name}` : '',
      allocated_quota_sum: p.batch === 2 ? (allocSums[p.id] || 0) : null
    }))
  }
  if (key === 'quota_allocations') {
    return list.map((q) => ({
      ...q,
      school_name: schoolMap[q.school_id] ? `${schoolMap[q.school_id].code} ${schoolMap[q.school_id].name}` : '',
      junior_name: schoolMap[q.junior_id] ? `${schoolMap[q.junior_id].code} ${schoolMap[q.junior_id].name}` : ''
    }))
  }
  if (key === 'qualifications') {
    return list.map((q) => {
      const c = candMap[q.candidate_id]
      return {
        ...q,
        candidate_name: c ? `${c.name} (${c.total_score}分)` : '',
        exam_no: c?.exam_no || '',
        school_name: schoolMap[q.school_id] ? `${schoolMap[q.school_id].code} ${schoolMap[q.school_id].name}` : ''
      }
    })
  }
  if (key === 'volunteers') {
    return list.map((v) => {
      const c = candMap[v.candidate_id]
      return {
        ...v,
        candidate_name: c ? `${c.name} (${c.total_score}分)` : '',
        exam_no: c?.exam_no || '',
        school_name: schoolMap[v.target_school_id]
          ? `${schoolMap[v.target_school_id].code} ${schoolMap[v.target_school_id].name}`
          : ''
      }
    })
  }
  return list
}

export async function mockRequest(config) {
  const result = await handleRequest(config)
  return result instanceof Blob ? result : clone(result)
}

async function handleRequest(config) {
  const url = config.url.replace(/^\/api/, '')
  const method = (config.method || 'GET').toUpperCase()
  const params = config.params || {}
  const data = config.data

  if (url === '/plans/control-line' && method === 'PUT') {
    const target = data?.control_line
    const batch = data?.batch ?? null
    const mode = data?.mode || 'RAISE_ONLY'
    if (!Number.isInteger(target) || target < 0 || target > 810) {
      fail('control_line', 'INVALID_CONTROL_LINE', '计划控制线应为 0 至 810 的整数')
    }
    if (batch !== null && (!Number.isInteger(batch) || batch < 1 || batch > 4)) {
      fail('batch', 'INVALID_BATCH', '批次应为 1 至 4 的整数')
    }
    if (!['RAISE_ONLY', 'SET_ALL'].includes(mode)) {
      fail('mode', 'INVALID_MODE', '更新方式无效')
    }
    const year = data?.year ?? 2026
    let updated = 0
    db.plans = db.plans.map((p) => {
      if ((p.year ?? 2026) !== year || (batch !== null && p.batch !== batch)) return p
      const shouldUpdate = mode === 'RAISE_ONLY'
        ? p.control_line != null && p.control_line < target
        : p.control_line !== target
      if (!shouldUpdate) return p
      updated++
      return { ...p, control_line: target }
    })
    return { updated, control_line: target, batch, mode }
  }

  const entityMatch = url.match(/^\/(schools|candidates|plans|quota-allocations|qualifications|volunteers)(?:\/(\d+))?$/)
  if (entityMatch) {
    const keyMap = {
      schools: 'schools',
      candidates: 'candidates',
      plans: 'plans',
      'quota-allocations': 'quota_allocations',
      qualifications: 'qualifications',
      volunteers: 'volunteers'
    }
    const key = keyMap[entityMatch[1]]
    const id = entityMatch[2] ? Number(entityMatch[2]) : null
    if (method === 'GET') {
      let list = decorateEntityRows(key, clone(db[key]))
      const schoolType = params.school_type || params.type
      if (schoolType) list = list.filter((x) => x.type === schoolType)
      if (params.candidate_id) list = list.filter((x) => x.candidate_id === Number(params.candidate_id))
      if (params.plan_id) list = list.filter((x) => x.plan_id === Number(params.plan_id))
      if (params.school_id) list = list.filter((x) => x.school_id === Number(params.school_id))
      if (params.junior_id) list = list.filter((x) => x.junior_id === Number(params.junior_id))
      if (params.keyword) {
        const kw = String(params.keyword).toLowerCase()
        list = list.filter((x) => JSON.stringify(x).toLowerCase().includes(kw))
      }
      const page = Number(params.page || 1)
      const size = Number(params.page_size || 20)
      return { items: list.slice((page - 1) * size, page * size), total: list.length }
    }
    const list = db[key].slice()
    const index = list.findIndex((x) => x.id === id)
    if (method !== 'POST' && index < 0) fail('id', 'NOT_FOUND', '记录不存在')
    let item
    if (method === 'POST') {
      item = { ...data, id: db.nextId + 1, year: 2026 }
      list.push(item)
    } else if (method === 'PUT') {
      item = { ...list[index], ...data, id, year: 2026 }
      list[index] = item
    } else if (method === 'DELETE') {
      list.splice(index, 1)
    } else {
      fail('method', 'INVALID_METHOD', '不支持此操作')
    }
    rejectIssues(validateData({ ...db, [key]: list }).issues)
    db[key] = list
    if (method === 'POST') db.nextId++
    return item ?? { ok: true }
  }

  if (url.startsWith('/data/template/')) {
    return template(url.split('/').pop())
  }

  if (url === '/data/import' && method === 'POST') {
    const upload = await readImport(data)
    return appendImport(db, upload)
  }

  if (url === '/data/generate' && method === 'POST') {
    const scale = data?.scale ?? 'small'
    if (!['small', 'medium'].includes(scale)) fail('scale', 'INVALID_SCALE', '15 万人档位需要真实后端')
    const seed = scale === 'small' ? 2026 : Number(data?.seed ?? 2026)
    if (!Number.isInteger(seed) || seed < 1 || seed > 999999) fail('seed', 'INVALID_SEED', '种子应为 1 至 999999 的整数')
    const next = createInitialState()
    if (scale === 'medium') extendDemo(next, seed)
    next.runs = db.runs
    db = next
    const run = buildRunRecord(currentSnapshot(), {}, 'FULL', 4)
    return {
      scale, seed, run_id: run.id,
      summary: {
        schools: db.schools.length, candidates: db.candidates.length,
        plans: db.plans.length, volunteers: db.volunteers.length
      }
    }
  }

  if (url === '/runs/validate' && method === 'POST') {
    return validateData(db, resolveRuleParams(db, data?.rule_params))
  }

  if (url === '/runs' && method === 'GET') {
    return {
      items: db.runs.map(({ _snapshot, _sim, ...rest }) => rest),
      total: db.runs.length
    }
  }

  if (url === '/runs' && method === 'POST') {
    const mode = data?.mode || 'FULL'
    const targetBatch = mode === 'FULL' ? 4 : Number(data?.target_batch ?? 1)
    const run = buildRunRecord(
      currentSnapshot(),
      data?.rule_params,
      mode,
      targetBatch,
      data?.parent_run_id ?? null
    )
    const { _snapshot, _sim, ...clean } = run
    return clean
  }

  const runDetail = url.match(/^\/runs\/(\d+)$/)
  if (runDetail && method === 'GET') {
    const run = getRun(runDetail[1])
    const { _snapshot, _sim, ...clean } = run
    return clean
  }

  const statsMatch = url.match(/^\/stats\/(\d+)$/)
  if (statsMatch) {
    const run = getRun(statsMatch[1])
    const planStats = buildPlanStats(run)
    const totalQuota = planStats.reduce((s, p) => s + p.initial, 0)
    const totalAdmitted = run._sim.admissions.length
    const totalCandidates = run._snapshot.candidates.length
    const completionRate = totalQuota ? Number(((totalAdmitted / totalQuota) * 100).toFixed(1)) : 0
    const bands = buildGradientBands(run.rule_params.line_g1, run.rule_params.line_delta, run.rule_params.line_min)
    const admittedSet = new Set(run._sim.admissions.map((a) => a.candidate_id))

    const scoreDistribution = [
      ...bands.map((b) => {
        const inBand = run._snapshot.candidates.filter((c) => c.total_score >= b.min && c.total_score < b.max)
        return {
          band: b.label,
          min: b.min,
          max: b.max,
          total: inBand.length,
          admitted: inBand.filter((c) => admittedSet.has(c.id)).length
        }
      }),
      {
        band: `低于L (<${run.rule_params.line_min})`,
        min: 0,
        max: run.rule_params.line_min,
        total: run._snapshot.candidates.filter((c) => c.total_score < run.rule_params.line_min).length,
        admitted: 0
      }
    ]

    const batchSummary = [1, 2, 3, 4].map((b) => {
      const bps = planStats.filter((p) => p.batch === b)
      const initial = bps.reduce((s, p) => s + (p.initial ?? 0), 0)
      const transferredIn = bps.reduce((s, p) => s + (p.transferred_in ?? 0), 0)
      const transferredOut = bps.reduce((s, p) => s + (p.transferred_out ?? 0), 0)
      const eff = bps.reduce((s, p) => s + p.effective, 0)
      const adm = bps.reduce((s, p) => s + p.admitted, 0)
      const remain = bps.reduce((s, p) => s + (p.remain ?? 0), 0)
      const scores = bps.map((p) => p.min_score).filter((v) => v !== null && v !== undefined)
      const lastAdm = run._sim.admissions
        .filter((a) => a.batch === b)
        .sort((x, y) => y.admit_order - x.admit_order)[0]
      return {
        batch: b,
        name: `第${b}批`,
        initial,
        transferred_in: transferredIn,
        transferred_out: transferredOut,
        effective: eff,
        admitted: adm,
        remain,
        rate: eff ? Number(((adm / eff) * 100).toFixed(1)) : 0,
        min_score: scores.length ? Math.min(...scores) : null,
        last_admitted: lastAdm
          ? {
              candidate_id: lastAdm.candidate_id,
              candidate_name: run._sim.candMap[lastAdm.candidate_id]?.name,
              score: lastAdm.score,
              vol_seq: lastAdm.vol_seq,
              tie_seq: lastAdm.tie_seq
            }
          : null
      }
    })

    const inversions = []
    for (const p2 of planStats.filter((p) => p.batch === 2 && p.min_score !== null)) {
      const p3 = planStats.find((p) => p.batch === 3 && p.school_id === p2.school_id && p.min_score !== null)
      if (p3 && p2.min_score > p3.min_score) {
        inversions.push({
          school_name: p2.school_name,
          junior_name: p2.junior_name,
          quota_min_score: p2.min_score,
          unified_min_score: p3.min_score,
          diff: p2.min_score - p3.min_score
        })
      }
    }

    return {
      rule_params: run.rule_params,
      overview: {
        total_quota: totalQuota,
        total_effective: totalQuota,
        total_admitted: totalAdmitted,
        completion_rate: completionRate,
        unadmitted_count: totalCandidates - totalAdmitted
      },
      score_distribution: scoreDistribution,
      batch_summary: batchSummary,
      inversions
    }
  }

  const schoolsResMatch = url.match(/^\/results\/(\d+)\/schools$/)
  if (schoolsResMatch) {
    const run = getRun(schoolsResMatch[1])
    let rows = buildSchoolStats(run)
    if (params.school_id) rows = rows.filter((r) => r.school_id === Number(params.school_id))
    return { items: rows, total: rows.length }
  }

  const juniorsResMatch = url.match(/^\/results\/(\d+)\/juniors$/)
  if (juniorsResMatch) {
    const run = getRun(juniorsResMatch[1])
    let rows = buildJuniorStats(run)
    if (params.junior_id) rows = rows.filter((r) => r.junior_id === Number(params.junior_id))
    return { items: rows, total: rows.length }
  }

  const plansMatch = url.match(/^\/results\/(\d+)\/plans$/)
  if (plansMatch) {
    const run = getRun(plansMatch[1])
    let rows = buildPlanStats(run)
    if (params.batch) rows = rows.filter((r) => r.batch === Number(params.batch))
    if (params.school_id) rows = rows.filter((r) => r.school_id === Number(params.school_id))
    return { items: rows, total: rows.length }
  }

  const candsMatch = url.match(/^\/results\/(\d+)\/candidates$/)
  if (candsMatch) {
    const run = getRun(candsMatch[1])
    const { admissions, logs, schoolMap } = run._sim
    const byCandidate = new Map(admissions.map((a) => [a.candidate_id, a]))
    const skipped = new Map()
    for (const log of logs) {
      if (log.action === 'SKIP') skipped.set(log.candidate_id, log.reason_code)
    }
    const pending = new Set(run._snapshot.volunteers.filter((v) => v.batch > run.target_batch).map((v) => v.candidate_id))
    let rows = run._snapshot.candidates.map((c) => {
      const adm = byCandidate.get(c.id)
      return {
        ...c,
        junior_name: schoolMap[c.junior_id]?.name,
        admitted: Boolean(adm),
        admit_batch: adm?.batch || null,
        admit_school_id: adm?.school_id || null,
        admit_school_name: adm ? schoolMap[adm.school_id]?.name : null,
        admit_vol_seq: adm?.vol_seq || null,
        admit_plan_scope: adm?.plan_scope || null,
        admit_ref_plan_id: adm?.ref_plan_id || null,
        reason_code: adm ? null : skipped.get(c.id) || (pending.has(c.id) ? 'PENDING' : 'NO_VOLUNTEER')
      }
    })
    if (params.junior_id) rows = rows.filter((r) => r.junior_id === Number(params.junior_id))
    if (params.school_id) rows = rows.filter((r) => r.admit_school_id === Number(params.school_id))
    if (params.batch) rows = rows.filter((r) => r.admit_batch === Number(params.batch))
    if (params.plan_scope && params.ref_plan_id) {
      rows = rows.filter(
        (r) => r.admit_plan_scope === params.plan_scope && r.admit_ref_plan_id === Number(params.ref_plan_id)
      )
    }
    if (params.keyword) {
      const kw = String(params.keyword).toLowerCase()
      rows = rows.filter((r) => r.name.toLowerCase().includes(kw) || r.exam_no.includes(kw))
    }
    const total = rows.length
    const page = Number(params.page || 1)
    const size = Number(params.page_size || 20)
    return { items: rows.slice((page - 1) * size, page * size), total }
  }

  const traceMatch = url.match(/^\/results\/(\d+)\/candidate\/(\d+)$/)
  if (traceMatch) {
    const run = getRun(traceMatch[1])
    const candId = Number(traceMatch[2])
    const cand = run._sim.candMap[candId]
    const adm = run._sim.admissions.find((a) => a.candidate_id === candId)
    const logs = run._sim.logs
      .filter((l) => l.candidate_id === candId)
      .map((l) => ({
        ...l,
        school_name: l.school_id ? run._sim.schoolMap[l.school_id]?.name : '-'
      }))
    const vols = run._snapshot.volunteers
      .filter((v) => v.candidate_id === candId)
      .sort((a, b) => a.batch - b.batch || a.seq - b.seq)
      .map((v) => ({
        ...v,
        school_name: run._sim.schoolMap[v.target_school_id]?.name
      }))
    return {
      candidate: { ...cand, junior_name: run._sim.schoolMap[cand?.junior_id]?.name },
      admission: adm ? { ...adm, school_name: run._sim.schoolMap[adm.school_id]?.name } : null,
      volunteers: vols,
      logs
    }
  }

  const exportMatch = url.match(/^\/export\/(\d+)$/)
  if (exportMatch) {
    const run = getRun(exportMatch[1])
    const header = 'exam_no,name,total_score,batch,school,vol_seq\n'
    const lines = run._sim.admissions.map((a) => {
      const c = run._sim.candMap[a.candidate_id]
      const s = run._sim.schoolMap[a.school_id]
      return `${c.exam_no},${c.name},${c.total_score},${a.batch},${s.name},${a.vol_seq}`
    })
    return new Blob(['\uFEFF' + header + lines.join('\n')], { type: 'text/csv;charset=utf-8' })
  }

  if (url === '/cases/compare' && method === 'POST') {
    const baseRun = data?.run_id ? getRun(data.run_id) : db.runs[0]
    const snapA = baseRun ? clone(baseRun._snapshot) : currentSnapshot()
    const ruleParams = baseRun?.rule_params || {
      line_min: 492,
      line_g1: 712,
      line_delta: 40,
      control_line_op: '>=',
      g1_mode: 'MANUAL'
    }
    const simA = executeSimulation(snapA, ruleParams, 4)

    const candId = Number(data?.candidate_id)
    if (!simA.candMap[candId]) fail('candidate_id', 'INVALID_CANDIDATE', '该运行快照中没有此考生')
    const snapB = clone(snapA)
    snapB.volunteers = snapB.volunteers.filter((v) => v.candidate_id !== candId)
    for (const v of data?.adjusted_volunteers || []) {
      snapB.volunteers.push({
        id: -(snapB.volunteers.length + 1),
        year: 2026,
        candidate_id: candId,
        batch: Number(v.batch),
        seq: Number(v.seq),
        target_school_id: Number(v.target_school_id)
      })
    }
    const simB = executeSimulation(snapB, ruleParams, 4)

    function indexOutcomes(sim) {
      const admitted = new Map(sim.admissions.map((a) => [a.candidate_id, a]))
      const reasons = new Map()
      for (const log of sim.logs) {
        if (log.action === 'SKIP') reasons.set(log.candidate_id, log.reason_code)
      }
      return { admitted, reasons }
    }
    const results = new Map([[simA, indexOutcomes(simA)], [simB, indexOutcomes(simB)]])
    const formatCandOutcome = (sim, id) => {
      const adm = results.get(sim).admitted.get(id)
      const c = sim.candMap[id]
      return {
        candidate_id: id,
        exam_no: c?.exam_no || '',
        name: c?.name || `#${id}`,
        total_score: c?.total_score ?? 0,
        admitted: Boolean(adm),
        batch: adm?.batch || null,
        school_name: adm ? sim.schoolMap[adm.school_id]?.name : '未录取',
        vol_seq: adm?.vol_seq || null,
        reason_code: adm ? null : results.get(sim).reasons.get(id) || 'NO_VOLUNTEER'
      }
    }

    const extractLogs = (sim, id) =>
      sim.logs
        .filter((l) => l.candidate_id === id)
        .map((l) => ({
          ...l,
          school_name: l.school_id ? sim.schoolMap[l.school_id]?.name : '-'
        }))

    const diffs = snapA.candidates
      .map((c) => {
        const before = formatCandOutcome(simA, c.id)
        const after = formatCandOutcome(simB, c.id)
        const changed =
          before.admitted !== after.admitted ||
          before.school_name !== after.school_name ||
          before.batch !== after.batch ||
          before.vol_seq !== after.vol_seq
        let changeType = 'SAME'
        if (!before.admitted && after.admitted) changeType = 'GAIN'
        else if (before.admitted && !after.admitted) changeType = 'LOSS'
        else if (changed) changeType = 'SHIFT'
        return {
          ...before,
          before,
          after,
          changed,
          change_type: changeType
        }
      })
      .filter((d) => d.candidate_id === candId || d.changed)
      .map((d) => ({
        ...d,
        logs_before: extractLogs(simA, d.candidate_id),
        logs_after: extractLogs(simB, d.candidate_id)
      }))

    return {
      run_id: baseRun?.id || null,
      rule_params: simA.ruleParams,
      target_before: formatCandOutcome(simA, candId),
      target_after: formatCandOutcome(simB, candId),
      target_logs_before: extractLogs(simA, candId),
      target_logs_after: extractLogs(simB, candId),
      affected_diffs: diffs
    }
  }

  return {}
}
