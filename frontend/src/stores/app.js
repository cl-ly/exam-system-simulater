import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/api/client'
import { fetchAllPages } from '@/api/adapter'
import { isMockEnabled, setMockEnabled } from '@/api/mock'

export const useAppStore = defineStore('app', () => {
  const mockMode = ref(isMockEnabled())
  const runs = ref([])
  const activeRunId = ref(null)
  const loadingRuns = ref(false)

  let runsPromise = null
  let runsPromiseMode = null

  function toggleMock(val) {
    setMockEnabled(val)
    mockMode.value = val
    runs.value = []
    activeRunId.value = null
    runsPromise = null
    runsPromiseMode = null
    refreshRuns()
  }

  async function refreshRuns() {
    if (runsPromise && runsPromiseMode === mockMode.value) return runsPromise
    const currentMode = mockMode.value
    runsPromiseMode = currentMode
    loadingRuns.value = true
    const task = (async () => {
      try {
        const records = await fetchAllPages(api.listRuns)
        if (mockMode.value !== currentMode) return
        runs.value = records
        if ((!activeRunId.value || !runs.value.some((r) => r.id === activeRunId.value)) && runs.value.length > 0) {
          activeRunId.value = runs.value[0].id
        } else if (runs.value.length === 0) {
          activeRunId.value = null
        }
      } catch {
        // 请求失败时保留上一次成功加载的记录。
        return
      } finally {
        if (runsPromise === task) {
          runsPromise = null
          runsPromiseMode = null
          loadingRuns.value = false
        }
      }
    })()
    runsPromise = task
    return task
  }

  async function findRun(id) {
    const cached = runs.value.find(run => run.id === id)
    if (cached) return cached
    const mode = mockMode.value
    const record = await api.getRun(id, { includeDetails: false })
    if (mode !== mockMode.value || record?.id !== id) return null
    if (!runs.value.some(run => run.id === id)) runs.value.push(record)
    return record
  }

  function setActiveRun(id) {
    activeRunId.value = id
  }

  return {
    mockMode,
    runs,
    activeRunId,
    loadingRuns,
    toggleMock,
    refreshRuns,
    findRun,
    setActiveRun
  }
})
