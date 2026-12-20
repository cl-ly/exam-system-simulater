import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/api/client'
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
        const res = await api.listRuns()
        if (mockMode.value !== currentMode) return
        runs.value = res.items || []
        if ((!activeRunId.value || !runs.value.some((r) => r.id === activeRunId.value)) && runs.value.length > 0) {
          activeRunId.value = runs.value[0].id
        } else if (runs.value.length === 0) {
          activeRunId.value = null
        }
      } catch {
        if (mockMode.value !== currentMode) return
        runs.value = []
        activeRunId.value = null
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
    setActiveRun
  }
})
