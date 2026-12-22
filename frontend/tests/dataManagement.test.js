import test from 'node:test'
import assert from 'node:assert/strict'
import { generateWithConfirmation, updateFields } from '../src/api/dataManagement.js'

const edits = [
  ['volunteers', { candidate_id: 4, batch: 3 }, { seq: 1, target_school_id: 4 }],
  ['qualifications', { candidate_id: 1, school_id: 3 }, { status: 'FAIL', rank: null }],
  ['plans', { school_id: 3, batch: 2, category: 'QUOTA_POOL' }, { initial_quota: 3, control_line: 492 }],
  ['quota-allocations', { school_id: 3, plan_id: 2, junior_id: 1 }, { initial_quota: 2 }]
]

for (const [entity, fixed, changes] of edits) {
  test(entity + ' 编辑只发送可改字段，归属变化时拒绝提交', () => {
    const form = { ...fixed, ...changes }
    assert.deepEqual(updateFields(entity, fixed, form), changes)
    for (const key of Object.keys(fixed)) {
      assert.throws(() => updateFields(entity, fixed, { ...form, [key]: 14 }), /记录归属/)
    }
  })
}

function fixture() {
  const writes = []
  const counts = { schools: 6, candidates: 16, plans: 7, volunteers: 20 }
  const api = {
    listRuns: async () => ({ total: 0 }),
    listEntities: async entity => ({ total: counts[entity] ?? 0 }),
    generateData: async payload => writes.push(payload)
  }
  const run = (confirm, isCurrent = () => true, mock = false) =>
    generateWithConfirmation(api, { scale: 'medium', seed: 42 }, mock, confirm, isCurrent)
  return { api, counts, run, writes }
}

test('确认前展示实际数据量，取消不写库，确认只写一次', async () => {
  const { run, writes } = fixture()
  await run(message => {
    assert.match(message, /考生 16 条/)
    assert.match(message, /志愿 20 条/)
    return false
  })
  assert.equal(writes.length, 0)
  await run(() => true)
  assert.deepEqual(writes, [{ scale: 'medium', seed: 42, year: 2026, persist: true }])
})

test('存在历史运行、跨年记录或数量不明时禁止生成', async () => {
  const { api, run, writes } = fixture()
  api.listEntities = async (entity, params) => ({ total: entity === 'candidates' && !params.year ? 1 : 0 })
  await assert.rejects(run(assert.fail), /其他年度/)
  api.listEntities = async () => ({})
  await assert.rejects(run(assert.fail), /数据量/)
  api.listRuns = async () => ({ total: 1 })
  await assert.rejects(run(assert.fail), /已有模拟记录/)
  assert.equal(writes.length, 0)
})

test('确认期间数据变化或切换数据源时取消写入', async () => {
  const { counts, run, writes } = fixture()
  await assert.rejects(run(() => { counts.plans++; return true }), /数据量已变化/)
  let current = true
  await run(() => { current = false; return true }, () => current)
  assert.equal(writes.length, 0)
})

test('本地演示保留会话历史，确认前不生成', async () => {
  const { api, run, writes } = fixture()
  api.listRuns = assert.fail
  await run(() => false, () => true, true)
  assert.equal(writes.length, 0)
  await run(() => true, () => true, true)
  assert.equal(writes.length, 1)
})

test('Mock 名额分配支持分页筛选且第二批计划汇总 allocated_quota_sum', async () => {
  const prevStorage = globalThis.sessionStorage
  globalThis.sessionStorage = {
    getItem: () => 'true',
    setItem: () => {}
  }
  try {
    const { mockRequest } = await import('../src/api/mock.js')
    const plansRes = await mockRequest({ method: 'GET', url: '/plans', params: { page: 1, page_size: 50 } })
    const batch2Pools = plansRes.items.filter((p) => p.batch === 2 && p.category === 'QUOTA_POOL')
    assert.ok(batch2Pools.length >= 2)
    for (const pool of batch2Pools) {
      assert.equal(typeof pool.allocated_quota_sum, 'number')
      const filtered = await mockRequest({
        method: 'GET',
        url: '/quota-allocations',
        params: { plan_id: pool.id, page: 1, page_size: 1 }
      })
      assert.ok(filtered.total >= 1)
      assert.equal(filtered.items.length, 1)
      assert.equal(filtered.items[0].plan_id, pool.id)
      const all = await mockRequest({
        method: 'GET',
        url: '/quota-allocations',
        params: { school_id: pool.school_id, junior_id: filtered.items[0].junior_id, page: 1, page_size: 20 }
      })
      assert.ok(all.total >= 1)
      assert.ok(all.items.every((q) => q.school_id === pool.school_id && q.junior_id === filtered.items[0].junior_id))
      const poolAll = await mockRequest({
        method: 'GET',
        url: '/quota-allocations',
        params: { plan_id: pool.id, page: 1, page_size: 100 }
      })
      assert.equal(
        pool.allocated_quota_sum,
        poolAll.items.reduce((sum, q) => sum + q.initial_quota, 0)
      )
    }
  } finally {
    globalThis.sessionStorage = prevStorage
  }
})

test('Mock 批量设置计划控制线支持 RAISE_ONLY、按批覆盖与校验联动', async () => {
  const prevStorage = globalThis.sessionStorage
  globalThis.sessionStorage = {
    getItem: () => 'true',
    setItem: () => {}
  }
  try {
    const { mockRequest } = await import('../src/api/mock.js')
    const before = await mockRequest({ method: 'GET', url: '/plans', params: { page: 1, page_size: 50 } })
    const b1 = before.items.find((p) => p.batch === 1)
    assert.ok(b1)
    await mockRequest({
      method: 'PUT',
      url: `/plans/${b1.id}`,
      data: { control_line: 660 }
    })

    const bad = () => mockRequest({ method: 'PUT', url: '/plans/control-line', data: { control_line: 811 } })
    await assert.rejects(bad, /0 至 810/)

    const failReport = await mockRequest({
      method: 'POST',
      url: '/runs/validate',
      data: { year: 2026, rule_params: { line_min: 550, line_g1: 712, line_delta: 40, control_line_op: '>=', g1_mode: 'MANUAL' } }
    })
    assert.equal(failReport.valid, false)
    assert.ok(failReport.issues.some((i) => i.code === 'BELOW_MIN'))

    const raised = await mockRequest({
      method: 'PUT',
      url: '/plans/control-line',
      data: { year: 2026, control_line: 550, mode: 'RAISE_ONLY' }
    })
    assert.ok(raised.updated >= 1)
    const afterRaise = await mockRequest({ method: 'GET', url: '/plans', params: { page: 1, page_size: 50 } })
    assert.equal(afterRaise.items.find((p) => p.id === b1.id).control_line, 660)
    assert.ok(afterRaise.items.every((p) => p.control_line == null || p.control_line >= 550))

    const passReport = await mockRequest({
      method: 'POST',
      url: '/runs/validate',
      data: { year: 2026, rule_params: { line_min: 550, line_g1: 712, line_delta: 40, control_line_op: '>=', g1_mode: 'MANUAL' } }
    })
    assert.equal(passReport.valid, true)

    const setB4 = await mockRequest({
      method: 'PUT',
      url: '/plans/control-line',
      data: { year: 2026, batch: 4, control_line: 500, mode: 'SET_ALL' }
    })
    assert.ok(setB4.updated >= 1)
    const afterB4 = await mockRequest({ method: 'GET', url: '/plans', params: { page: 1, page_size: 50 } })
    assert.ok(afterB4.items.filter((p) => p.batch === 4).every((p) => p.control_line === 500))
    assert.equal(afterB4.items.find((p) => p.id === b1.id).control_line, 660)
  } finally {
    globalThis.sessionStorage = prevStorage
  }
})
