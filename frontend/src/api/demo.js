export function extendDemo(data, seed) {
  let state = seed >>> 0
  const uniform = () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0
    return state / 4294967296
  }
  const draw = (limit) => Math.floor(uniform() * limit)
  const normal = (mean, std) => {
    const u1 = Math.max(uniform(), 1e-12)
    const u2 = uniform()
    return mean + std * Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2)
  }
  const pickIdx = (size, center, spread) => Math.max(0, Math.min(size - 1, Math.round(center + normal(0, spread))))
  const tierProbs = (score) => {
    if (score >= 712) return [0.04, 0.25]
    if (score >= 672) return [0.08, 0.35]
    if (score >= 632) return [0.13, 0.45]
    if (score >= 592) return [0.18, 0.58]
    if (score >= 552) return [0.24, 0.68]
    if (score >= 512) return [0.30, 0.74]
    return [0.38, 0.78]
  }
  const id = () => ++data.nextId
  function school(type, code, name, batch = null) {
    const record = { id: id(), type, code, name, unified_batch: batch, self_recruit_flag: batch === 3 }
    data.schools.push(record)
    return record.id
  }
  function plan(school_id, batch, category, initial_quota, control_line = 492) {
    const record = { id: id(), year: 2026, school_id, batch, category, initial_quota, control_line }
    data.plans.push(record)
    return record.id
  }

  const juniors = Array.from({ length: 10 }, (_, i) => school('JUNIOR', 'J' + (i + 3), `模拟初中${i + 3}`))
  const third = Array.from({ length: 12 }, (_, i) => {
    const high = school('HIGH', 'H' + (i + 5), `模拟示范高中${i + 5}`, 3)
    const ratio = i / 11
    const selfLine = ratio < 0.25 ? 672 : ratio < 0.75 ? 632 : 592
    plan(high, 1, 'SELF', 10, selfLine)
    const pool = plan(high, 2, 'QUOTA_POOL', 50)
    for (const junior_id of juniors) {
      data.quota_allocations.push({ id: id(), year: 2026, plan_id: pool, school_id: high, junior_id, initial_quota: 5 })
    }
    plan(high, 3, 'UNIFIED', 40)
    return high
  })
  const fourth = Array.from({ length: 4 }, (_, i) => {
    const high = school('HIGH', 'H' + (i + 17), `模拟公办高中${i + 17}`, 4)
    plan(high, 4, 'UNIFIED', 100)
    return high
  })
  const jOffsets = juniors.map(() => normal(0, 20))
  const ties = new Map()
  for (const c of data.candidates) ties.set(c.total_score, Math.max(c.tie_seq, ties.get(c.total_score) ?? 0))
  const ranks = new Map()
  const added = []
  while (data.candidates.length < 2000) {
    const n = data.candidates.length + 1
    const candidate_id = id()
    const jIdx = draw(juniors.length)
    const total_score = Math.max(320, Math.min(810, Math.round(normal(598 + jOffsets[jIdx], 85))))
    const tie_seq = (ties.get(total_score) ?? 0) + 1
    ties.set(total_score, tie_seq)
    const rec = {
      id: candidate_id, year: 2026, exam_no: String(20260000 + n), name: `模拟考生${n}`,
      junior_id: juniors[jIdx], total_score, tie_seq
    }
    data.candidates.push(rec)
    added.push(rec)
  }

  const eligible = added.filter((c) => c.total_score >= 492).sort((a, b) => b.total_score - a.total_score || a.tie_seq - b.tie_seq)
  const denom = Math.max(1, eligible.length - 1)
  const rankMap = new Map(eligible.map((c, pos) => [c.id, pos / denom]))
  const n3 = third.length
  const n4 = fourth.length
  const choose = (candidate_id, batch, seq, target_school_id) => {
    data.volunteers.push({ id: id(), year: 2026, candidate_id, batch, seq, target_school_id })
  }

  for (const c of added) {
    const qPos = rankMap.get(c.id) ?? 1
    const center3 = Math.min(n3 - 1, (qPos / 0.85) * (n3 - 1))
    const [boldProb, b4Prob] = tierProbs(c.total_score)
    const isBold = uniform() < boldProb

    const qProb = c.total_score >= 672 ? 0.24 : c.total_score >= 600 ? 0.12 : 0.03
    if (uniform() < qProb) {
      const b1School = third[pickIdx(n3, Math.max(0, center3 - n3 * 0.05), Math.max(1, n3 * 0.06))]
      const rank = (ranks.get(b1School) ?? 0) + 1
      ranks.set(b1School, rank)
      data.qualifications.push({ id: id(), year: 2026, candidate_id: c.id, school_id: b1School, rank, status: 'PASS' })
      choose(c.id, 1, 1, b1School)
    }

    const b2School = third[pickIdx(n3, Math.max(0, center3 - n3 * 0.08), Math.max(1, n3 * 0.07))]
    choose(c.id, 2, 1, b2School)

    const specs = isBold
      ? [[-n3 * 0.24, Math.max(0.8, n3 * 0.04)], [-n3 * 0.18, Math.max(0.8, n3 * 0.04)], [-n3 * 0.12, Math.max(0.8, n3 * 0.04)]]
      : [[-n3 * 0.07, Math.max(1, n3 * 0.05)], [0, Math.max(1, n3 * 0.06)], [n3 * 0.06, Math.max(1.2, n3 * 0.08)]]
    const seen3 = new Set()
    let seq3 = 0
    for (const [bias, spread] of specs) {
      for (let t = 0; t < 12; t++) {
        const sid = third[pickIdx(n3, center3 + bias, spread)]
        if (!seen3.has(sid)) {
          seen3.add(sid)
          choose(c.id, 3, ++seq3, sid)
          break
        }
      }
    }

    if (!isBold && uniform() < b4Prob) {
      const b4Center = Math.max(0, Math.min(1, (qPos - 0.65) / 0.35)) * (n4 - 1)
      const seen4 = new Set()
      const nV4 = c.total_score < 552 && n4 >= 2 ? 2 : 1
      for (let seq4 = 1; seq4 <= nV4; seq4++) {
        for (let t = 0; t < 10; t++) {
          const sid = fourth[pickIdx(n4, b4Center + (seq4 - 1) * n4 * 0.12, Math.max(1, n4 * 0.2))]
          if (!seen4.has(sid)) {
            seen4.add(sid)
            choose(c.id, 4, seq4, sid)
            break
          }
        }
      }
    }
  }
}
