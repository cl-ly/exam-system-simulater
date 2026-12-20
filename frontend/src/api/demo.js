export function extendDemo(data, seed) {
  let state = seed
  const draw = (limit) => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0
    return Math.floor((state / 4294967296) * limit)
  }
  const id = () => ++data.nextId
  function school(type, code, name, batch = null) {
    const record = { id: id(), type, code, name, unified_batch: batch, self_recruit_flag: batch === 3 }
    data.schools.push(record)
    return record.id
  }
  function plan(school_id, batch, category, initial_quota) {
    const record = { id: id(), year: 2026, school_id, batch, category, initial_quota, control_line: 492 }
    data.plans.push(record)
    return record.id
  }

  const juniors = Array.from({ length: 10 }, (_, i) => school('JUNIOR', 'J' + (i + 3), `模拟初中${i + 3}`))
  const third = Array.from({ length: 12 }, (_, i) => {
    const high = school('HIGH', 'H' + (i + 5), `模拟示范高中${i + 5}`, 3)
    plan(high, 1, 'SELF', 10)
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
  const ties = new Map()
  for (const c of data.candidates) ties.set(c.total_score, Math.max(c.tie_seq, ties.get(c.total_score) ?? 0))
  const ranks = new Map()
  while (data.candidates.length < 2000) {
    const n = data.candidates.length + 1
    const candidate_id = id()
    const total_score = 450 + draw(361)
    const tie_seq = (ties.get(total_score) ?? 0) + 1
    ties.set(total_score, tie_seq)
    data.candidates.push({
      id: candidate_id, year: 2026, exam_no: String(20260000 + n), name: `模拟考生${n}`,
      junior_id: juniors[draw(juniors.length)], total_score, tie_seq
    })
    const choose = (batch, seq, target_school_id) => {
      data.volunteers.push({ id: id(), year: 2026, candidate_id, batch, seq, target_school_id })
    }
    const start = draw(third.length)
    const school_id = third[start]
    if (draw(5) === 0) {
      const rank = (ranks.get(school_id) ?? 0) + 1
      ranks.set(school_id, rank)
      data.qualifications.push({ id: id(), year: 2026, candidate_id, school_id, rank, status: 'PASS' })
      choose(1, 1, school_id)
    }
    choose(2, 1, school_id)
    for (let j = 0; j < 3; j++) choose(3, j + 1, third[(start + j) % third.length])
    choose(4, 1, fourth[draw(fourth.length)])
  }
}
