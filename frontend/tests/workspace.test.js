import test from 'node:test'
import assert from 'node:assert/strict'
import { mockRequest } from '../src/api/mock.js'

const read = (url) => mockRequest({ url })
const post = (url, data) => mockRequest({ url, method: 'POST', data })

test('体验两个案例使用独立样例，保留当前数据、历史投档和原志愿', async () => {
  const initial = await read('/runs')
  const sample = initial.items.find((run) => run.is_example)
  assert.equal(sample.status, 'SUCCESS')
  const generated = await post('/data/generate', { scale: 'medium', seed: 408 })
  const history = await read('/runs')
  const trace = await read(`/results/${sample.id}/candidate/7`)
  const adjust = (id, choices) => post('/cases/compare', {
    run_id: sample.id, candidate_id: id,
    adjusted_volunteers: choices.map(([batch, seq, target_school_id]) => ({ batch, seq, target_school_id }))
  })

  const order = await adjust(7, [[3, 1, 4], [3, 2, 3]])
  assert.equal(order.target_before.admitted, false)
  assert.equal(order.target_after.school_name, '执信实验高中')
  assert.ok(order.affected_diffs.some((d) => d.name === '陈甲' && d.change_type === 'LOSS'))
  const fallback = await adjust(4, [[3, 1, 3], [4, 1, 5]])
  assert.equal(fallback.target_before.admitted, false)
  assert.equal(fallback.target_after.batch, 4)
  assert.equal(fallback.target_after.school_name, '东山公办高中')

  assert.deepEqual(await read(`/results/${sample.id}/candidate/7`), trace)
  assert.equal((await read('/candidates')).total, 2000)
  assert.equal((await read(`/results/${sample.id}/candidates`)).total, 16)
  assert.equal((await read(`/results/${generated.run_id}/candidates`)).total, 2000)
  assert.deepEqual(await read('/runs'), history)
})
