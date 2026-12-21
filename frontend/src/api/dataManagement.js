export class DataManagementError extends Error {}

const fixedFields = {
  plans: ['school_id', 'batch', 'category'],
  qualifications: ['candidate_id', 'school_id'],
  volunteers: ['candidate_id', 'batch'],
  'quota-allocations': ['school_id', 'plan_id', 'junior_id']
}

export function updateFields(entity, original, form) {
  const changes = { ...form }
  for (const field of fixedFields[entity] || []) {
    if (original[field] !== form[field]) {
      throw new DataManagementError('记录归属已变化，请重新打开编辑窗口。')
    }
    delete changes[field]
  }
  return changes
}

const labels = {
  schools: '学校',
  candidates: '考生',
  plans: '招生计划',
  'quota-allocations': '名额分配',
  qualifications: '自招资格',
  volunteers: '志愿'
}

async function count(fetchPage, year) {
  const { total } = await fetchPage({ page: 1, page_size: 1, year })
  if (!Number.isSafeInteger(total) || total < 0) throw new DataManagementError('无法确认现有数据量，已停止生成。')
  return total
}

async function replacementSummary(api, year) {
  if (await count(api.listRuns)) {
    throw new DataManagementError('已有模拟记录，无法替换基础数据。可在本地演示中生成样例。')
  }
  const rows = await Promise.all(Object.entries(labels).map(async ([entity, label]) => {
    const fetchPage = params => api.listEntities(entity, params)
    const total = await count(fetchPage)
    // 学校跨年度共享，其他五类记录按年度核对。
    if (entity !== 'schools' && total !== await count(fetchPage, year)) {
      throw new DataManagementError('检测到其他年度的数据，已停止生成，避免覆盖。')
    }
    return label + ' ' + total + ' 条'
  }))
  return rows.join('、')
}

export async function generateWithConfirmation(api, form, isMock, confirm, isCurrent) {
  const payload = { ...form, year: 2026 }
  const summary = isMock ? '' : await replacementSummary(api, payload.year)
  if (!isCurrent()) return
  const message = isMock
    ? '将替换本次会话的基础数据，保留模拟记录。'
    : '将清空并替换以下基础数据，无法撤销。' + summary + '。'
  if (!await confirm(message) || !isCurrent()) return
  if (!isMock) {
    // 确认期间其他人可能已经导入数据或开始投档。
    if (summary !== await replacementSummary(api, payload.year)) {
      throw new DataManagementError('数据量已变化，请重新确认。')
    }
    payload.persist = true
  }
  if (isCurrent()) return api.generateData(payload)
}
