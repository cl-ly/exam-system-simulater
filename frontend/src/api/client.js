import axios from 'axios'
import { ElMessage } from 'element-plus'
import { mockRequest, isMockEnabled } from './mock'
import {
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
  normalizeRunList,
  normalizeSchoolResults,
  normalizeStats,
  normalizeTransferLogList,
  normalizeValidateReport
} from './adapter'

const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api',
  timeout: 60000
})

http.interceptors.response.use(
  (res) => res,
  (err) => {
    const status = err.response?.status
    const url = err.config?.url || ''
    const data = err.response?.data
    if (err.config?.method?.toLowerCase() === 'put' && status === 422) {
      const fields = Array.isArray(data?.detail) ? data.detail.map((issue) => {
        const field = issue.loc?.slice(1).join('.') || '表单'
        const reason = issue.type === 'extra_forbidden' ? '不支持修改此字段' : issue.msg
        return `${field}：${reason}`
      }) : []
      ElMessage.error(fields.join('；') || data?.message || '修改未保存，请检查输入')
      return Promise.reject(err)
    }
    if (data?.errors && Array.isArray(data.errors)) {
      return Promise.reject(err)
    }
    if (status === 404 && (url.startsWith('/data/') || url.startsWith('/export/'))) {
      ElMessage.warning('后端 data_io 接口暂未部署，可在右上角设置切换“本地演示”体验该功能')
      return Promise.reject(err)
    }
    const msg = data?.detail || data?.message || err.message || '请求失败'
    ElMessage.error(typeof msg === 'string' ? msg : JSON.stringify(msg))
    return Promise.reject(err)
  }
)

export async function request(config) {
  if (isMockEnabled()) {
    try {
      return await mockRequest(config)
    } catch (error) {
      if (config.url !== '/data/import' && !config.url.startsWith('/runs') && config.url !== '/cases/compare') {
        ElMessage.error(error.message)
      }
      throw error
    }
  }
  const res = await http.request(config)
  return res.data
}

async function queryBackendPlanCandidates(runId, params) {
  const { page = 1, page_size = 20, batch, school_id, junior_id, keyword, plan_id, plan_junior_id } = params
  if (plan_junior_id != null && junior_id != null && Number(plan_junior_id) !== Number(junior_id)) {
    return { items: [], total: 0, page, page_size }
  }
  const admParams = {
    plan_id,
    batch,
    school_id,
    junior_id: plan_junior_id ?? junior_id,
    keyword: keyword || undefined,
    page,
    page_size
  }
  const res = await request({ method: 'GET', url: `/runs/${runId}/admissions`, params: admParams })
  return {
    ...res,
    items: (res?.items || []).map(normalizeAdmissionAsCandidate)
  }
}

export const api = {
  listEntities: (entity, params) => request({ method: 'GET', url: `/${entity}`, params }),
  createEntity: (entity, data) => request({ method: 'POST', url: `/${entity}`, data }),
  updateEntity: (entity, id, data) => request({ method: 'PUT', url: `/${entity}/${id}`, data }),
  deleteEntity: (entity, id) => request({ method: 'DELETE', url: `/${entity}/${id}` }),
  updatePlanControlLine: (data) => request({ method: 'PUT', url: '/plans/control-line', data }),

  downloadTemplate: (entity, format = 'xlsx') =>
    request({ method: 'GET', url: `/data/template/${entity}`, params: { format }, responseType: 'blob' }),
  importData: (formData) =>
    request({ method: 'POST', url: '/data/import', data: formData, timeout: 180000, headers: { 'Content-Type': 'multipart/form-data' } }),
  generateData: (payload) => request({ method: 'POST', url: '/data/generate', data: payload, timeout: 180000 }),

  validateRun: async (payload) => {
    const data = await request({ method: 'POST', url: '/runs/validate', data: payload })
    return isMockEnabled() ? data : normalizeValidateReport(data)
  },
  createRun: async (payload) => {
    const data = await request({ method: 'POST', url: '/runs', data: payload, timeout: 180000 })
    return isMockEnabled() ? data : normalizeRun(data)
  },
  listRuns: async (params) => {
    const data = await request({ method: 'GET', url: '/runs', params })
    return isMockEnabled() ? data : normalizeRunList(data)
  },
  getRun: async (runId, options = {}) => {
    const params = !isMockEnabled() && options.includeDetails === false ? { include_details: false } : undefined
    const data = await request({ method: 'GET', url: `/runs/${runId}`, params })
    return isMockEnabled() ? data : normalizeRun(data)
  },
  getRunPlanStates: async (runId, params = {}) => {
    const data = await request({ method: 'GET', url: `/runs/${runId}/plan-states`, params })
    return normalizePlanStateList(data)
  },
  getRunTransferLogs: async (runId, params = {}) => {
    const data = await request({ method: 'GET', url: `/runs/${runId}/transfer-logs`, params })
    return normalizeTransferLogList(data)
  },

  getStats: async (runId, options = {}) => {
    const params = !isMockEnabled() && options.includeDetails === false ? { include_details: false } : undefined
    const data = await request({ method: 'GET', url: `/stats/${runId}`, params })
    return isMockEnabled() ? data : normalizeStats(data)
  },
  getPlanResults: async (runId, params) => {
    const data = await request({ method: 'GET', url: `/results/${runId}/plans`, params })
    return isMockEnabled() ? data : normalizePlanResults(data)
  },
  getPlanItems: async (runId, params = {}) => {
    if (isMockEnabled()) {
      const { batch, school_id, junior_id, keyword, page = 1, page_size = 20 } = params
      const data = await request({ method: 'GET', url: `/results/${runId}/plans`, params: { batch, page: 1, page_size: 5000 } })
      const kw = (keyword || '').trim().toLowerCase()
      const filtered = (data?.items || []).filter((item) => {
        if (batch != null && item.batch !== batch) return false
        if (school_id != null && item.school_id !== school_id) return false
        if (junior_id != null && item.junior_id !== junior_id) return false
        if (kw && !(item.school_name || '').toLowerCase().includes(kw) && !(item.junior_name || '').toLowerCase().includes(kw)) {
          return false
        }
        return true
      })
      const start = (page - 1) * page_size
      return normalizePlanItemList({ items: filtered.slice(start, start + page_size), total: filtered.length, page, page_size })
    }
    const data = await request({ method: 'GET', url: `/results/${runId}/plan-items`, params })
    return normalizePlanItemList(data)
  },
  getSchoolResults: async (runId, params = {}) => {
    if (isMockEnabled()) {
      const { keyword, page = 1, page_size = 20 } = params
      const data = await request({ method: 'GET', url: `/results/${runId}/schools` })
      const kw = (keyword || '').trim().toLowerCase()
      const filtered = (data?.items || []).filter((item) =>
        !kw || (item.school_name || '').toLowerCase().includes(kw) || (item.school_code || '').toLowerCase().includes(kw)
      )
      const start = (page - 1) * page_size
      return { items: filtered.slice(start, start + page_size), total: filtered.length, page, page_size }
    }
    const data = await request({ method: 'GET', url: `/results/${runId}/schools`, params })
    return normalizeSchoolResults(data)
  },
  getJuniorResults: async (runId, params = {}) => {
    if (isMockEnabled()) {
      const { keyword, page = 1, page_size = 20 } = params
      const data = await request({ method: 'GET', url: `/results/${runId}/juniors` })
      const kw = (keyword || '').trim().toLowerCase()
      const filtered = (data?.items || []).filter((item) =>
        !kw || (item.junior_name || '').toLowerCase().includes(kw) || (item.junior_code || '').toLowerCase().includes(kw)
      )
      const start = (page - 1) * page_size
      return { items: filtered.slice(start, start + page_size), total: filtered.length, page, page_size }
    }
    const data = await request({ method: 'GET', url: `/results/${runId}/juniors`, params })
    return normalizeJuniorResults(data)
  },
  getInversions: async (runId, params = {}) => {
    if (isMockEnabled()) {
      const { keyword, page = 1, page_size = 20 } = params
      const stats = await request({ method: 'GET', url: `/stats/${runId}` })
      const kw = (keyword || '').trim().toLowerCase()
      const filtered = (stats?.inversions || [])
        .filter((item) => !kw || (item.school_name || '').toLowerCase().includes(kw) || (item.junior_name || '').toLowerCase().includes(kw))
        .slice()
        .sort((a, b) => (b.diff ?? 0) - (a.diff ?? 0))
      const start = (page - 1) * page_size
      return normalizeInversionList({ items: filtered.slice(start, start + page_size), total: filtered.length, page, page_size })
    }
    const data = await request({ method: 'GET', url: `/results/${runId}/inversions`, params })
    return normalizeInversionList(data)
  },
  getCandidateResults: async (runId, params = {}) => {
    if (!isMockEnabled() && params.plan_scope && params.ref_plan_id && params.plan_id) {
      return queryBackendPlanCandidates(runId, params)
    }
    const { plan_id, plan_junior_id, ...query } = params
    const data = await request({ method: 'GET', url: `/results/${runId}/candidates`, params: query })
    return isMockEnabled() ? data : normalizeCandidateList(data)
  },
  getCandidateTrace: async (runId, candidateId) => {
    const data = await request({ method: 'GET', url: `/results/${runId}/candidate/${candidateId}` })
    return isMockEnabled() ? data : normalizeCandidateTrace(data)
  },
  exportResults: (runId, format = 'xlsx') =>
    request({ method: 'GET', url: `/export/${runId}`, params: { format }, responseType: 'blob', timeout: 180000 }),

  compareCase: async (payload) => {
    const data = await request({ method: 'POST', url: '/cases/compare', data: payload, timeout: 180000 })
    return isMockEnabled() ? data : normalizeCompareResult(data)
  }
}
