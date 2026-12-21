<template>
  <div class="page-shell compare-page">
    <header class="page-header">
      <h1 class="page-title">志愿调整与对比</h1>
      <div class="toolbar-actions">
        <el-select
          v-if="appStore.runs.length"
          class="run-select"
          :model-value="selectedRunId"
          aria-label="选择原始模拟"
          filterable
          placeholder="选择原始模拟"
          :disabled="initializing || comparing"
          @change="id => navigate(id)"
        >
          <el-option
            v-for="run in appStore.runs"
            :key="run.id"
            :label="runLabel(run)"
            :value="run.id"
            :disabled="run.status !== 'SUCCESS' || run.mode !== 'FULL'"
          />
        </el-select>
        <router-link v-if="candidate" :to="{ path: '/results', query: { run: selectedRunId, candidate: candidate.id } }">
          返回考生结果
        </router-link>
        <router-link v-else to="/">回首页选案例</router-link>
      </div>
    </header>

    <el-alert v-if="loadError" :title="loadError" type="error" show-icon :closable="false">
      <el-button link type="danger" @click="initPage">重试</el-button>
      <router-link to="/">回首页选案例</router-link>
    </el-alert>
    <el-skeleton v-if="initializing" animated :rows="5" />
    <el-empty v-else-if="!selectedRun && !loadError" description="先完成一次模拟，再试着调整考生的志愿">
      <router-link to="/">开始模拟或体验案例</router-link>
    </el-empty>

    <template v-else-if="selectedRun">
      <div class="select-row">
        <label for="case-cand-select">对照考生</label>
        <el-select
          id="case-cand-select"
          class="candidate-select"
          :model-value="candidate?.id"
          filterable
          remote
          placeholder="搜索考生姓名或考生号"
          :remote-method="searchCandidates"
          :loading="searching"
          :disabled="comparing"
          @change="id => navigate(selectedRunId, { candidate: id })"
        >
          <el-option
            v-for="person in candidateOptions"
            :key="person.id"
            :label="person.name + ' · ' + person.total_score + ' 分 · ' + person.exam_no"
            :value="person.id"
          />
        </el-select>
        <div v-if="selectedRun.is_example" class="case-tabs">
          <el-button
            v-for="(item, key) in presets"
            :key="key"
            :type="activePreset === key ? 'primary' : ''"
            plain
            round
            :disabled="comparing"
            @click="navigate(selectedRunId, { preset: key })"
          >{{ item.label }}</el-button>
        </div>
        <router-link v-else to="/">回首页选案例</router-link>
      </div>
      <section v-if="!candidate && !loadError" class="surface-card">
        <h2 class="section-title">选择考生</h2>
        <div class="choices">
          <button
            v-for="person in suggestions"
            :key="person.id"
            type="button"
            @click="navigate(selectedRunId, { candidate: person.id })"
          >
            <strong>{{ person.name }} · {{ person.total_score }} 分</strong>
            <span>{{ person.admit_school_name || reasonText(person.reason_code) }}</span>
          </button>
        </div>
        <p v-if="!suggestions.length" class="secondary">本次模拟未找到匹配的考生。</p>
      </section>

      <template v-if="candidate">
        <el-alert v-if="compareBlocked" type="warning" show-icon :closable="false"
          :title="'当前后端仅支持基于完整四批模拟进行对照（原模拟只执行到第 ' + selectedRun.target_batch + ' 批），请选择完整模拟记录。'" />
        <el-alert v-else-if="isPartial" type="info" show-icon :closable="false"
          :title="'原模拟只执行到第 ' + selectedRun.target_batch + ' 批。对比时，两组志愿都会重新投档四批。'" />
        <div class="compare-grid">
          <section class="surface-card baseline">
            <div class="profile">
              <h3>{{ candidate.name }} <span>{{ candidate.total_score }} 分</span></h3>
              <strong :class="trace.admission ? 'admitted' : 'unplaced'">
                {{ trace.admission?.school_name || (isPartial ? '暂未录取' : '未录取') }}
              </strong>
            </div>
            <p v-if="caseInfo" class="explanation">{{ caseInfo.explanation }}</p>
            <p v-else-if="trace.admission" class="explanation">
              第 {{ trace.admission.batch }} 批第 {{ trace.admission.vol_seq }} 志愿录取。
            </p>
            <p v-else-if="!original.length" class="explanation">该考生没有填报志愿。</p>
            <p v-for="log in generalLogs" :key="log.step_seq" class="explanation">{{ reasonText(log.reason_code) }}</p>
            <ol class="original">
              <li v-for="row in original" :key="row.batch + '-' + row.seq">
                <span class="secondary">第 {{ row.batch }} 批 · 第 {{ row.seq }} 志愿</span>
                <strong>{{ row.school_name }}</strong>
                <span :class="{ admitted: row.outcome === '录取' }">{{ row.outcome }}</span>
              </li>
            </ol>
          </section>

          <section class="surface-card editor">
            <div class="section-head">
              <h2 class="section-title">调整志愿</h2>
              <el-button link type="primary" :disabled="comparing" @click="resetToBaseline">恢复原志愿</el-button>
            </div>
            <div v-if="caseInfo" class="suggestion">
              <span>{{ caseInfo.suggestion }}</span>
              <el-button type="primary" round :loading="comparing" :disabled="compareBlocked" @click="applySuggestion">按建议调整并对比</el-button>
            </div>
            <div v-for="(row, i) in editedVolunteers" :key="i" class="edit-row">
              <el-select v-model="row.batch" :aria-label="'志愿 ' + (i + 1) + ' 的批次'" :disabled="comparing" @change="changeBatch(row)">
                <el-option v-for="b in BATCH_OPTIONS" :key="b.value" :label="'第 ' + b.value + ' 批'" :value="b.value" />
              </el-select>
              <span class="secondary">志愿 {{ row.seq }}</span>
              <el-select
                v-model="row.target_school_id"
                :aria-label="'第 ' + row.batch + ' 批第 ' + row.seq + ' 志愿的学校'"
                placeholder="选择高中"
                :disabled="comparing"
                filterable
              >
                <el-option v-for="school in schoolsForBatch(row.batch)" :key="school.id" :label="school.name" :value="school.id" />
              </el-select>
              <div class="order-actions">
                <el-button link :disabled="comparing || editedVolunteers[i - 1]?.batch !== row.batch" @click="moveVol(i, -1)">上移</el-button>
                <el-button link :disabled="comparing || editedVolunteers[i + 1]?.batch !== row.batch" @click="moveVol(i, 1)">下移</el-button>
                <el-button link type="danger" :disabled="comparing" @click="removeVol(i)">删除</el-button>
              </div>
            </div>
            <div class="section-head run-compare-bar">
              <el-button link type="primary" :disabled="comparing" @click="addVolunteerRow">
                <el-icon><Plus /></el-icon>添加志愿
              </el-button>
              <el-button :type="caseInfo && !hasEdits ? '' : 'primary'" round :loading="comparing" :disabled="compareBlocked" @click="runCompare">
                <el-icon><Switch /></el-icon><span>重新投档并对比</span>
              </el-button>
            </div>
            <el-alert v-if="compareError" :title="compareError" type="error" show-icon :closable="false" />
          </section>
        </div>

        <section v-if="compareResult" ref="outcomeSection" class="surface-card outcome" tabindex="-1" aria-live="polite">
          <div class="section-head">
            <h2 class="section-title">{{ candidate.name }}的录取结果</h2>
            <span v-if="resultRuleParams" class="secondary">
              最低控制线 {{ resultRuleParams.line_min }} 分 · 第一梯度线 {{ resultRuleParams.line_g1 }} 分
            </span>
          </div>
          <div class="ab-cards">
            <div
              v-for="(result, i) in [compareResult.target_before, compareResult.target_after]"
              :key="i"
              class="ab-box"
              :class="{ success: result.admitted }"
            >
              <span class="secondary">{{ i ? '调整后' : '调整前' }}</span>
              <h3>{{ result.school_name || '未录取' }}</h3>
              <span>{{ outcomeDetail(result) }}</span>
            </div>
          </div>
          <h3 class="diff-heading">{{ changes ? changes + ' 人录取结果有变' : '录取结果无变化' }}</h3>
          <div v-for="row in compareResult.affected_diffs" :key="row.candidate_id" class="diff-row">
            <strong>{{ row.name }} · {{ row.total_score }} 分</strong>
            <el-tag :type="changeTypes[row.change_type]?.type || 'info'" size="small" disable-transitions>{{ changeTypes[row.change_type]?.label || '无变化' }}</el-tag>
            <div v-for="(outcome, i) in [row.before, row.after]" :key="i">
              <span class="secondary">{{ i ? '调整后' : '调整前' }} · </span>
              {{ outcome.school_name || '未录取' }}
              <div class="secondary">{{ outcomeDetail(outcome) }}</div>
            </div>
            <el-button link type="primary" @click="selectedDiffRow = row; logDrawerVisible = true">对比日志</el-button>
          </div>
        </section>
      </template>
    </template>

    <el-drawer v-model="logDrawerVisible" :title="'投档过程对比 · ' + (selectedDiffRow?.name || '')" size="min(640px, 94vw)">
      <template v-if="selectedDiffRow">
        <section v-for="(logs, i) in [selectedDiffRow.logs_before, selectedDiffRow.logs_after]" :key="i" class="logs">
          <h3>{{ i ? '调整后' : '调整前' }}</h3>
          <p v-if="!logs?.length">没有投档记录</p>
          <div v-for="log in logs" :key="log.step_seq" class="log-entry">
            <span class="secondary">
              #{{ log.step_seq }} · {{ log.batch ? '第 ' + log.batch + ' 批' : '投档前' }}
              {{ log.vol_seq ? ' · 志愿 ' + log.vol_seq : '' }}
            </span>
            <span>{{ log.school_name }}</span>
            <el-tag :type="log.action === 'ADMIT' ? 'success' : reasonTagType(log.reason_code)" size="small">
              {{ log.action === 'ADMIT' ? '录取' : reasonText(log.reason_code) }}
            </el-tag>
          </div>
        </section>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '@/api/client'
import { fetchAllPages } from '@/api/adapter'
import { BATCH_OPTIONS, reasonText, reasonTagType } from '@/constants/reasons'
import { BATCH_VOL_LIMIT } from '@/utils/bands'
import { useAppStore } from '@/stores/app'

const presets = {
  case1: {
    label: '案例一 · 志愿顺序',
    examNo: '20260007',
    explanation: '同一梯度内，陈甲（690 分）凭第一志愿先获得了执信实验高中的唯一名额。',
    suggestion: '将执信实验高中调到第三批第一志愿。'
  },
  case2: {
    label: '案例二 · 补填志愿',
    examNo: '20260004',
    explanation: '广雅示范高中第三批名额已满，周悦未填报第四批志愿。',
    suggestion: '第四批补填东山公办高中。'
  }
}
const changeTypes = {
  GAIN: { type: 'success', label: '转为录取' },
  LOSS: { type: 'danger', label: '转为未录取' },
  SHIFT: { type: 'warning', label: '结果变更' }
}
const appStore = useAppStore()
const route = useRoute()
const router = useRouter()
const selectedRunId = ref(null)
const selectedRun = computed(() => appStore.runs.find(r => r.id === selectedRunId.value))
const isPartial = computed(() => selectedRun.value?.mode === 'BATCH' && selectedRun.value.target_batch < 4)
const compareBlocked = computed(() => !appStore.mockMode && isPartial.value)
const activePreset = ref('')
const highSchools = ref([])
const runPlans = ref([])
const candidateOptions = ref([])
const trace = ref(null)
const candidate = computed(() => trace.value?.candidate)
const resultRuleParams = computed(() => compareResult.value?.rule_params || selectedRun.value?.rule_params)
const caseInfo = computed(() => selectedRun.value?.is_example && presets[activePreset.value]?.examNo === candidate.value?.exam_no
  ? presets[activePreset.value] : null)
const suggestions = computed(() => [...candidateOptions.value].sort((a, b) => Number(a.admitted) - Number(b.admitted)).slice(0, 4))
const editedVolunteers = ref([])
const initializing = ref(false)
const searching = ref(false)
const comparing = ref(false)
const loadError = ref('')
const compareError = ref('')
const compareResult = ref(null)
const outcomeSection = ref(null)
const logDrawerVisible = ref(false)
const selectedDiffRow = ref(null)
const changes = computed(() => compareResult.value?.affected_diffs.filter(row => row.changed).length || 0)
let pageVersion = 0
let searchVersion = 0

function runLabel(run) {
  const state = run.mode === 'FULL' ? '完整投档' : '至第 ' + run.target_batch + ' 批'
  return (run.is_example ? '案例' : '模拟') + ' #' + run.id + ' · ' + state
}

function navigate(run, extra = {}) {
  router.replace({ path: '/cases', query: { run, ...extra } })
}

function schoolsForBatch(batch) {
  const plans = selectedRun.value?.plan_states?.length ? selectedRun.value.plan_states : runPlans.value
  const ids = new Set(plans.filter(p => p.batch === batch).map(p => p.school_id))
  return highSchools.value.filter(s => plans.length ? ids.has(s.id) : s.unified_batch === (batch === 4 ? 4 : 3))
}

const generalLogs = computed(() => trace.value?.logs?.filter(log => !log.vol_seq && log.reason_code) || [])
const original = computed(() => (trace.value?.volunteers || []).map(row => {
  const log = trace.value.logs?.find(l => l.batch === row.batch && l.vol_seq === row.seq)
  const pending = isPartial.value && row.batch > selectedRun.value.target_batch
  const outcome = log?.action === 'ADMIT' ? '录取'
    : log?.reason_code ? reasonText(log.reason_code) : pending ? '尚未投档' : '无投档记录'
  return {
    ...row,
    school_name: row.school_name || highSchools.value.find(s => s.id === row.target_school_id)?.name,
    outcome
  }
}))

const hasEdits = computed(() => editedVolunteers.value.length !== original.value.length ||
  editedVolunteers.value.some((v, i) => v.batch !== original.value[i].batch || v.target_school_id !== original.value[i].target_school_id)
)

function outcomeDetail(outcome) {
  if (!outcome.admitted) {
    if (!outcome.reason_code) return ''
    return outcome.reason_code === 'NO_VOLUNTEER' ? '未填报志愿' : reasonText(outcome.reason_code)
  }
  return '第 ' + outcome.batch + ' 批 · 第 ' + outcome.vol_seq + ' 志愿录取'
}

function reindexVols() {
  editedVolunteers.value.sort((a, b) => a.batch - b.batch)
  const byBatch = {}
  for (const v of editedVolunteers.value) {
    byBatch[v.batch] = (byBatch[v.batch] || 0) + 1
    v.seq = byBatch[v.batch]
  }
}

function changeBatch(row) {
  if (!schoolsForBatch(row.batch).some(s => s.id === row.target_school_id)) row.target_school_id = null
  reindexVols()
}

function resetToBaseline() {
  editedVolunteers.value = original.value.map(({ batch, seq, target_school_id }) => ({ batch, seq, target_school_id }))
}

function applySuggestion() {
  if (!caseInfo.value || comparing.value) return
  resetToBaseline()
  if (activePreset.value === 'case1') {
    editedVolunteers.value.reverse()
  } else {
    const school = schoolsForBatch(4).find(s => s.code === 'H3')
    if (!school) {
      compareError.value = '本次模拟缺少东山公办高中的第四批计划。'
      return
    }
    editedVolunteers.value.push({ batch: 4, seq: 1, target_school_id: school.id })
  }
  return runCompare()
}

function addVolunteerRow() {
  const batch = [4, 3, 2, 1].find(b => schoolsForBatch(b).some(
    s => !editedVolunteers.value.some(v => v.batch === b && v.target_school_id === s.id)
  ) && editedVolunteers.value.filter(v => v.batch === b).length < BATCH_VOL_LIMIT[b])
  if (!batch) return ElMessage.info('各批次已无可添加的志愿')
  const chosen = schoolsForBatch(batch).find(s => !editedVolunteers.value.some(v => v.batch === batch && v.target_school_id === s.id))
  editedVolunteers.value.push({ batch, seq: 1, target_school_id: chosen.id })
  reindexVols()
}

function moveVol(idx, delta) {
  const target = idx + delta
  const rows = editedVolunteers.value
  if (rows[idx].batch !== rows[target]?.batch) return
  rows.splice(target, 0, ...rows.splice(idx, 1))
  reindexVols()
}

function removeVol(idx) {
  editedVolunteers.value.splice(idx, 1)
  reindexVols()
}

function validateEditedVolunteers() {
  const seen = new Set()
  const countByBatch = {}
  for (const v of editedVolunteers.value) {
    if (!v.target_school_id) {
      ElMessage.warning('存在未选择目标高中的志愿行')
      return false
    }
    if (!schoolsForBatch(v.batch).some((s) => s.id === v.target_school_id)) {
      ElMessage.warning(`目标高中没有第 ${v.batch} 批招生计划`)
      return false
    }
    const key = `${v.batch}:${v.target_school_id}`
    if (seen.has(key)) {
      ElMessage.warning(`第 ${v.batch} 批存在重复填报同一高中的志愿`)
      return false
    }
    seen.add(key)
    countByBatch[v.batch] = (countByBatch[v.batch] || 0) + 1
    const limit = BATCH_VOL_LIMIT[v.batch] || 6
    if (countByBatch[v.batch] > limit) {
      ElMessage.warning(`第 ${v.batch} 批志愿最多填报 ${limit} 个`)
      return false
    }
  }
  return true
}

watch(editedVolunteers, () => {
  compareResult.value = null
  compareError.value = ''
  logDrawerVisible.value = false
  selectedDiffRow.value = null
}, { deep: true, flush: 'sync' })

async function runCompare() {
  if (!candidate.value || comparing.value || compareBlocked.value) return
  reindexVols()
  if (!validateEditedVolunteers()) return
  const version = pageVersion
  comparing.value = true
  compareError.value = ''
  compareResult.value = null
  try {
    const result = await api.compareCase({
      run_id: selectedRunId.value,
      candidate_id: candidate.value.id,
      replace_all_batches: true,
      adjusted_volunteers: editedVolunteers.value.map(v => ({ ...v }))
    })
    if (version !== pageVersion) return
    if (!result?.target_before || !result.target_after || !Array.isArray(result.affected_diffs)) {
      throw new Error('对比结果不完整，请检查本次模拟。')
    }
    compareResult.value = result
    await nextTick()
    outcomeSection.value?.focus({ preventScroll: true })
    outcomeSection.value?.scrollIntoView({ block: 'nearest' })
  } catch (err) {
    if (version === pageVersion) compareError.value = err.message || '重新投档失败，请重试。'
  } finally {
    if (version === pageVersion) comparing.value = false
  }
}

async function searchCandidates(query = '') {
  if (!selectedRunId.value) return
  const version = ++searchVersion
  searching.value = true
  try {
    const params = { keyword: query?.trim() || undefined, page: 1, page_size: 50 }
    const res = await api.getCandidateResults(selectedRunId.value, params)
    if (version !== searchVersion) return
    candidateOptions.value = res.items || []
    if (!params.keyword && candidate.value && !candidateOptions.value.some(c => c.id === candidate.value.id)) {
      candidateOptions.value.unshift(candidate.value)
    }
  } catch {
    if (version === searchVersion) {
      candidateOptions.value = candidate.value ? [candidate.value] : []
    }
  } finally {
    if (version === searchVersion) searching.value = false
  }
}

function readId(value) {
  const id = Number(value)
  if (typeof value !== 'string' || !Number.isSafeInteger(id) || id <= 0) throw new Error('模拟或考生编号无效，请重新选择。')
  return id
}

async function initPage() {
  const version = ++pageVersion
  searchVersion++
  initializing.value = true
  searching.value = false
  comparing.value = false
  selectedRunId.value = null
  trace.value = null
  activePreset.value = ''
  candidateOptions.value = []
  highSchools.value = []
  runPlans.value = []
  editedVolunteers.value = []
  loadError.value = ''
  const query = route.query
  try {
    await appStore.refreshRuns()
    if (version !== pageVersion) return
    const runId = query.run === undefined ? appStore.activeRunId : readId(query.run)
    if (!runId) {
      if (query.candidate !== undefined || query.preset !== undefined) throw new Error('找不到原始模拟，请重新选择。')
      return
    }
    const run = await appStore.findRun(runId)
    if (version !== pageVersion) return
    if (run?.status !== 'SUCCESS' || run.mode !== 'FULL') throw new Error('请选择成功的完整四批模拟作为对照基准。')
    selectedRunId.value = runId
    appStore.setActiveRun(runId)
    const [schools] = await Promise.all([
      fetchAllPages((p) => api.getSchoolResults(runId, { ...p, include_allocations: false })),
      searchCandidates()
    ])
    if (version !== pageVersion) return
    highSchools.value = schools.map(s => ({
      id: s.school_id, name: s.school_name, code: s.school_code, unified_batch: s.unified_batch
    }))
    const derivedPlans = schools.flatMap(s =>
      Array.isArray(s.batches) ? s.batches.map(batch => ({ school_id: s.school_id, batch })) : []
    )
    runPlans.value = derivedPlans.length
      ? derivedPlans
      : await fetchAllPages((p) => api.getPlanResults(runId, p))
    if (version !== pageVersion) return
    let id
    if (query.run === undefined && (query.candidate !== undefined || query.preset !== undefined)) {
      throw new Error('缺少模拟编号，请重新选择。')
    }
    if (query.candidate !== undefined) {
      id = readId(query.candidate)
    } else if (query.preset !== undefined) {
      if (!run.is_example || !Object.hasOwn(presets, query.preset)) throw new Error('请从首页选择对应的演示案例。')
      activePreset.value = query.preset
      const examNo = presets[query.preset].examNo
      id = candidateOptions.value.find(c => c.exam_no === examNo)?.id
      if (!id) throw new Error('本次模拟未找到指定的案例考生。')
    } else {
      return
    }
    const record = await api.getCandidateTrace(runId, id)
    if (version !== pageVersion) return
    if (record.candidate?.id !== id) throw new Error('本次模拟中没有这名考生，请重新选择。')
    trace.value = record
    if (!candidateOptions.value.some(c => c.id === id)) candidateOptions.value.unshift(record.candidate)
    resetToBaseline()
  } catch (err) {
    if (version === pageVersion) loadError.value = err.message || '加载失败，请重新选择模拟。'
  } finally {
    if (version === pageVersion) initializing.value = false
  }
}

watch(() => route.fullPath, () => {
  if (route.path === '/cases') initPage()
}, { immediate: true })
watch(() => appStore.mockMode, () => {
  if (Object.keys(route.query).length) {
    pageVersion++
    searchVersion++
    router.replace('/cases')
  } else {
    initPage()
  }
})
</script>

<style scoped>
.compare-page {
  font-size: .9rem;
  --case-accent: var(--color-accent, #2359ca);
}
.compare-page a {
  color: var(--case-accent);
  font-weight: 500;
  text-decoration: none;
}
.compare-page a:hover { text-decoration: underline; }
.page-header, .profile, .select-row, .suggestion, .case-tabs, .log-entry {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}
.profile, .suggestion, .log-entry { justify-content: space-between; }
.select-row, .case-tabs { gap: var(--space-2); }
.case-tabs { margin-left: auto; }
.case-tabs .el-button { margin: 0; }
.run-select { width: 200px; }
.candidate-select { width: min(275px, 100%); }
.secondary {
  color: var(--color-text-secondary);
  font-size: .82rem;
}
.compare-grid, .ab-cards, .choices {
  display: grid;
  gap: var(--space-4);
  grid-template-columns: minmax(0, 2fr) minmax(0, 3fr);
}
.choices {
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr));
  margin-top: var(--space-4);
}
.choices button {
  display: grid;
  gap: var(--space-1);
  text-align: left;
  color: var(--color-text-secondary);
  font: inherit;
  padding: var(--space-4);
  background: var(--color-bg-page);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  cursor: pointer;
}
.choices button:hover { background: var(--color-accent-soft); }
.choices strong, .profile h3 span { color: var(--case-accent); }
h3 { margin: 0; font-size: 1rem; }
.profile h3 { font-size: 1.2rem; }
.profile h3 span { margin-left: var(--space-2); font-size: .96rem; }
.admitted { color: var(--color-status-success); }
.unplaced { color: var(--color-status-warning); }
.explanation { color: var(--color-text-secondary); line-height: 1.8; }
.original { margin: var(--space-3) 0 0; padding: 0; }
.original li, .edit-row, .diff-row {
  display: grid;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-3) 0;
  border-top: 1px solid var(--color-border);
}
.original li { grid-template-columns: 1fr auto; }
.original li .secondary { grid-column: 1 / -1; }
.original li > span:last-child { font-size: .84rem; }
.editor .section-head { margin-bottom: var(--space-2); }
.suggestion {
  margin-bottom: var(--space-4);
  padding: var(--space-3);
  color: var(--case-accent);
  background: var(--color-accent-soft);
  border-radius: var(--radius-md);
}
.suggestion span { flex: 1 1 200px; }
.edit-row { grid-template-columns: 95px auto minmax(0, 1fr) auto; }
.order-actions { display: flex; }
.order-actions .el-button + .el-button { margin-left: var(--space-1); }
.editor .run-compare-bar { margin: var(--space-3) 0 0; }
.outcome { scroll-margin-block: 12px; }
.outcome:focus { outline: none; }
.ab-cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.ab-box {
  background: var(--color-bg-subtle);
  border-radius: var(--radius-lg);
  padding: var(--space-4);
  color: var(--color-text-secondary);
}
.ab-box h3 { margin: var(--space-1) 0; color: var(--color-text-primary); }
.ab-box.success { background: var(--color-status-success-bg); }
.ab-box.success h3 { color: var(--color-status-success); }
.diff-heading { margin: var(--space-5) 0 var(--space-3); }
.diff-row {
  grid-template-columns: minmax(125px, 1fr) 100px 2fr 2fr auto;
  justify-items: start;
}
.logs + .logs { margin-top: var(--space-6); }
.log-entry { padding: var(--space-3) 0; border-bottom: 1px solid var(--color-border); }
@media (max-width: 980px) {
  .compare-grid { grid-template-columns: 1fr; }
  .case-tabs { margin-left: 0; }
}
@media (max-width: 740px) {
  .compare-page { gap: var(--space-3); }
  .surface-card { padding: var(--space-4); }
  .candidate-select { flex: 1 1 170px; }
  .edit-row { grid-template-columns: 90px auto minmax(0, 1fr); }
  .order-actions { grid-column: 1 / -1; justify-content: flex-end; gap: var(--space-3); }
  .order-actions .el-button { min-height: 30px; }
  .diff-row { grid-template-columns: 1fr auto; }
  .diff-row > div { grid-column: 1 / -1; }
  .ab-cards { gap: var(--space-2); }
  .ab-box { padding: var(--space-3); font-size: .82rem; }
}
@media (max-width: 480px) {
  .edit-row { grid-template-columns: 100px 1fr; }
  .edit-row .el-select:nth-child(3) { grid-column: 1 / -1; }
  .case-tabs { flex-basis: 100%; }
  .case-tabs .el-button { padding-inline: 10px; }
  .case-tabs .el-button, .run-compare-bar .el-button { font-size: .82rem; }
  .run-select { width: 172px; }
}
</style>
