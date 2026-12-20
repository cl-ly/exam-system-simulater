import test, { beforeEach } from 'node:test'
import assert from 'node:assert/strict'
import { mockRequest } from '../src/api/mock.js'
import { buildGradientBands } from '../src/utils/bands.js'

const get = (url, params) => mockRequest({ url, params })
const post = (url, data) => mockRequest({ method: 'POST', url, data })
const update = (url, data) => mockRequest({ method: 'PUT', url, data })
const full = (rule_params = {}) => post('/runs', { mode: 'FULL', rule_params })
const batch = (target_batch, parent, rule_params) =>
  post('/runs', { mode: 'BATCH', target_batch, parent_run_id: parent?.id, rule_params })
const trace = (run, id) => get(`/results/${run.id}/candidate/${id}`)
const hasIssue = (code) => (err) => err.response?.data?.errors?.some((issue) => issue.code === code)

beforeEach(() => post('/data/generate', { scale: 'small', seed: 2026 }))

test('学校第二批总额不变时不能多分给初中，也不能缩小总额使其低于已分配数', async () => {
  await assert.rejects(update('/quota-allocations/1', { initial_quota: 2 }), hasIssue('QUOTA_OVERFLOW'))
  await assert.rejects(update('/plans/2', { initial_quota: 1 }), hasIssue('QUOTA_OVERFLOW'))
  const run = await full()
  const { overview } = await get(`/stats/${run.id}`)
  assert.equal(overview.total_quota, 12)
  assert.equal(overview.total_admitted, 11)
  assert.equal((await trace(run, 4)).admission, null)
})

test('未分配名额只补入本校第三批一次，保留原计划总额', async () => {
  await mockRequest({ url: '/quota-allocations/1', method: 'DELETE' })
  let run
  for (let step = 1; step <= 4; step++) run = await batch(step, run)
  const logs = run.transfer_logs.filter((t) => t.reason === 'INIT_ADJUST')
  assert.deepEqual(logs.map((t) => [t.source_plan_id, t.target_plan_id, t.amount]), [[2, 3, 1]])
  assert.equal(run.plan_states.find((p) => p.batch === 3 && p.school_id === 3).initial, 2)
  assert.equal((await get(`/stats/${run.id}`)).overview.total_quota, 12)
  assert.equal((await trace(run, 5)).logs[0].reason_code, 'NOT_IN_POOL')
  assert.equal(run.result_hash, (await full()).result_hash)
  assert.equal(run.status, 'SUCCESS')
})

test('第三批后更改 G1 必须重跑，续跑与原参数完整运行及对照基准一致', async () => {
  let parent
  for (let step = 1; step <= 3; step++) parent = await batch(step, parent, { line_g1: 712 })
  const count = (await get('/runs')).total
  await assert.rejects(batch(4, parent, { line_g1: 700 }), hasIssue('RULES_CHANGED'))
  assert.equal((await get('/runs')).total, count)
  const done = await batch(4, parent)
  assert.equal(done.result_hash, (await full()).result_hash)
  assert.equal((await trace(done, 8)).admission.school_id, 4)
  assert.equal((await trace(done, 7)).admission, null)
  const compare = await post('/cases/compare', {
    run_id: done.id, candidate_id: 7, adjusted_volunteers: [{ batch: 3, seq: 1, target_school_id: 4 }]
  })
  assert.equal(compare.target_before.admitted, false)
  assert.equal(compare.target_after.admitted, true)
  assert.equal((await trace(await full({ line_g1: 700 }), 7)).admission.school_id, 4)
})

test('续跑使用父快照，拒绝跳批、无效编号和对已完成运行的续跑', async () => {
  const first = await batch(1, null, { line_g1: 700 })
  first.rule_params.line_g1 = 650
  await update('/candidates/7', { total_score: 600 })
  await assert.rejects(batch(3, first))
  await assert.rejects(batch(2, { id: 99999 }))
  await assert.rejects(batch(2, await full()))
  await assert.rejects(get('/runs/99999'))
  const second = await batch(2, first)
  assert.equal(second.rule_params.line_g1, 700)
  assert.equal((await trace(second, 7)).candidate.total_score, 710)
})

test('同分序号、自招排名、考生号和志愿必须唯一', async () => {
  await assert.rejects(update('/candidates/9', { tie_seq: 1 }), hasIssue('DUPLICATE_TIE_SEQ'))
  await assert.rejects(update('/qualifications/2', { rank: 1 }), hasIssue('DUPLICATE_RANK'))
  await assert.rejects(update('/candidates/9', { exam_no: '20260008' }), hasIssue('DUPLICATE_EXAM_NO'))
  await assert.rejects(post('/volunteers', { candidate_id: 4, batch: 3, seq: 2, target_school_id: 3 }),
    hasIssue('DUPLICATE_VOLUNTEER'))
  await assert.rejects(post('/volunteers', { candidate_id: 4, batch: 3, seq: 3, target_school_id: 4 }),
    hasIssue('VOLUNTEER_GAP'))
})

test('体检和两种运行入口均拦截低于本次 L 的计划，不新增失败快照', async () => {
  await update('/plans/1', { control_line: 491 })
  const count = (await get('/runs')).total
  const report = await post('/runs/validate', { rule_params: { line_min: 492 } })
  assert.equal(report.valid, false)
  assert.ok(report.issues.some((i) => i.code === 'BELOW_MIN'))
  await assert.rejects(full(), hasIssue('BELOW_MIN'))
  await assert.rejects(batch(1), hasIssue('BELOW_MIN'))
  assert.equal((await get('/runs')).total, count)
  assert.equal((await full({ line_min: 491 })).status, 'SUCCESS')
})

test('志愿和滑档对照都拒绝将第四批高中填入第三批，原落选原因仍为名额已满', async () => {
  await assert.rejects(update('/volunteers/9', { target_school_id: 5 }), hasIssue('INVALID_PLAN'))
  const run = await full()
  await assert.rejects(post('/cases/compare', {
    run_id: run.id, candidate_id: 4, adjusted_volunteers: [{ batch: 3, seq: 1, target_school_id: 5 }]
  }), hasIssue('INVALID_PLAN'))
  assert.equal((await trace(run, 4)).logs[0].reason_code, 'QUOTA_FULL')
})

function upload(entity, contents) {
  const data = new FormData()
  data.append('entity', entity)
  data.append('file', new Blob([contents]), 'test.csv')
  return post('/data/import', data)
}

const header = '\uFEFFexam_no,name,junior_code,total_score,tie_seq\r\n'

test('导入带引号的 CSV 记录，旧快照只读，新考生可参加投档', async () => {
  const old = await full()
  const { imported } = await upload('candidates', header + '20260017,"新,同学",J1,680,1\r\n')
  assert.equal(imported, 1)
  const { items, total } = await get('/candidates')
  assert.equal(total, 17)
  assert.equal(items.at(-1).name, '新,同学')
  await upload('volunteers', 'exam_no,batch,seq,target_school_code\n20260017,4,1,H3')
  const run = await full()
  assert.equal((await trace(run, items.at(-1).id)).admission.batch, 4)
  assert.equal((await get(`/results/${old.id}/candidates`)).total, 16)
})

test('导入发现重复考生和越界分数时标明原行，整批不写入', async () => {
  await assert.rejects(upload('candidates', header + '20260017,甲,J1,680,1\n\n20260001,乙,J1,850,1'), (err) => {
    const issues = err.response.data.errors
    return ['DUPLICATE_EXAM_NO', 'INVALID_SCORE'].every((code) => issues.some((i) => i.row === 4 && i.code === code))
  })
  assert.equal((await get('/candidates')).total, 16)
  await assert.rejects(upload('candidates', header + '20260017,甲,J1,680,1\n20260018,乙,J2,680,1'),
    hasIssue('DUPLICATE_TIE_SEQ'))
  await assert.rejects(upload('candidates', header + '20260017,甲,J9,680,1'))
  await assert.rejects(upload('candidates', 'name,points\n甲,650'))
  assert.equal((await get('/candidates')).total, 16)
})

test('学校、计划、名额和资格按编号关联，导入的名额同样受总计划限制', async () => {
  await upload('schools', 'code,name,type,unified_batch,self_recruit_flag\nH5,新高中,HIGH,3,true')
  await upload('plans', 'school_code,batch,category,initial_quota,control_line\nH5,1,SELF,1,492\nH5,2,QUOTA_POOL,1,492\nH5,3,UNIFIED,1,492')
  await upload('quota_allocations', 'school_code,junior_code,initial_quota\nH5,J1,1')
  await assert.rejects(upload('quota_allocations', 'school_code,junior_code,initial_quota\nH5,J2,1'),
    hasIssue('QUOTA_OVERFLOW'))
  await upload('qualifications', 'exam_no,school_code,status,rank\n20260004,H5,PASS,1')
  await upload('volunteers', 'exam_no,batch,seq,target_school_code\n20260004,1,1,H5')
  assert.equal((await trace(await full(), 4)).admission.school_name, '新高中')
})

test('仅有后续批次志愿时显示待投档，未填任何志愿时显示未填报', async () => {
  const noChoice = await post('/candidates', { exam_no: '20260017', name: '甲', junior_id: 1, total_score: 600, tie_seq: 1 })
  const run = await batch(1)
  const rows = (await get(`/results/${run.id}/candidates`)).items
  assert.equal(rows.find((c) => c.id === 4).reason_code, 'PENDING')
  assert.equal(rows.find((c) => c.id === noChoice.id).reason_code, 'NO_VOLUNTEER')
})

test('中规模按种子生成 2000 名可投档考生，保留已有运行', async () => {
  const old = await full()
  const generate = (seed) => post('/data/generate', { scale: 'medium', seed })
  const first = await generate(97)
  assert.equal(first.summary.candidates, 2000)
  assert.equal((await get('/candidates')).total, 2000)
  const run = await get('/runs/' + first.run_id)
  assert.equal(run.status, 'SUCCESS')
  assert.equal((await get(`/results/${run.id}/candidates`)).total, 2000)
  assert.equal((await get(`/results/${old.id}/candidates`)).total, 16)
  const same = await generate(97)
  assert.equal((await get('/runs/' + same.run_id)).result_hash, run.result_hash)
  const different = await generate(98)
  assert.notEqual((await get('/runs/' + different.run_id)).data_version, run.data_version)
  await assert.rejects(post('/data/generate', { scale: 'large' }), hasIssue('INVALID_SCALE'))
  assert.equal((await get('/candidates')).total, 2000)
})

test('梯度线低于 L 时按 L 钳制，避免出现低于最低控制线的档位', () => {
  const bands = buildGradientBands(480, 40, 492)
  assert.equal(bands.length, 1)
  assert.equal(bands[0].min, 492)
  assert.equal(bands[0].range, '>= 492')
})
