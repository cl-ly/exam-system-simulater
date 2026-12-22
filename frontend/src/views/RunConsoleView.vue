<template>
  <div class="page-shell console-page" :style="{ '--console-header-offset': `${headerOffset}px` }">
    <div class="console-backdrop" aria-hidden="true"></div>

    <div class="console-foreground">
      <header class="console-title-bar">
        <h1 class="console-l1">模拟投档</h1>
        <div class="floating-actions" role="group" aria-label="模拟操作">
          <template v-if="activeModule === 'params'">
            <el-button class="glass-btn" :loading="validating" :disabled="busy" @click="handleValidate">
              <el-icon><CircleCheck /></el-icon>
              <span>检查数据</span>
            </el-button>
            <el-button class="glass-btn is-primary" type="primary" :loading="running === 'FULL'" :disabled="busy" @click="submitRun()">
              <el-icon><VideoPlay /></el-icon>
              <span>完整模拟四批</span>
            </el-button>
          </template>
          <template v-else>
            <el-button class="glass-btn" :disabled="busy" @click="switchModule('params')">设置投档规则</el-button>
            <el-button v-if="activeModule === 'snapshot' && allBatchesDone" class="glass-btn is-primary" type="primary" @click="viewResults">
              查看录取结果
            </el-button>
          </template>
        </div>
      </header>

      <el-alert
        v-if="loadError"
        type="error"
        :title="loadError"
        show-icon
        closable
        class="console-alert"
        @close="loadError = ''"
      >
        <template #default>
          <el-button link type="danger" @click="initPage()">重新加载</el-button>
          <el-button v-if="invalidLink" link type="primary" @click="switchModule('history')">选择其他记录</el-button>
        </template>
      </el-alert>

      <div class="console-layout">
        <aside class="console-sidebar">
          <div
            class="module-nav"
            role="tablist"
            :aria-orientation="compactNav ? 'horizontal' : 'vertical'"
            aria-label="投档与记录"
          >
            <button
              v-for="(item, idx) in moduleItems"
              :id="`tab-${item.id}`"
              :key="item.id"
              :ref="(el) => setTabRef(item.id, el)"
              type="button"
              role="tab"
              class="module-tab"
              :disabled="busy"
              :class="{ 'is-active': activeModule === item.id }"
              :aria-selected="activeModule === item.id"
              :aria-controls="`panel-${item.id}`"
              :tabindex="activeModule === item.id ? 0 : -1"
              @click="switchModule(item.id)"
              @keydown="handleModuleKeydown($event, idx)"
            >
              <el-icon class="module-icon" aria-hidden="true">
                <component :is="item.icon" />
              </el-icon>
              <span class="module-label">{{ item.label }}</span>
              <span v-if="item.badge" class="module-badge mono" :class="item.badgeClass">
                {{ item.badge }}
              </span>
            </button>
          </div>
        </aside>

        <div class="console-content module-stack">
          <div v-if="validateReport && activeModule === 'params'" class="validate-box glass-alert" :class="validateReport.valid ? 'is-pass' : 'is-fail'" role="status">
            <div class="validate-head">
              <el-icon>
                <SuccessFilled v-if="validateReport.valid" />
                <CircleCloseFilled v-else />
              </el-icon>
              <span v-if="validateReport.valid">
                检查通过，已核对 {{ validateReport.checked_candidates }} 名考生和 {{ validateReport.checked_plans }} 条计划
              </span>
              <span v-else>
                请先修正以下 {{ validateReport.issues.length }} 项数据问题
              </span>
              <el-button
                v-if="belowMinIssues.length"
                size="small"
                type="primary"
                plain
                :loading="syncingLines"
                :disabled="busy"
                @click="handleSyncControlLines"
              >
                同步这 {{ belowMinIssues.length }} 条至 {{ ruleForm.line_min }}
              </el-button>
              <router-link v-if="!validateReport.valid" to="/data">修改数据</router-link>
            </div>
            <ul v-if="!validateReport.valid" class="issue-list">
              <li v-for="(item, i) in validateReport.issues" :key="i">
                <span class="mono">{{ item.field }}</span>：{{ item.message }}
              </li>
            </ul>
          </div>

          <section
            v-if="!loadingRun && activeModule !== 'history' && (activeModule === 'params' || activeRun?.status === 'SUCCESS')"
            class="glass-card compact-card progress-card"
            aria-label="投档进度"
          >
            <div class="progress-summary">
              <div aria-live="polite">
                <h2 v-if="allBatchesDone">四批投档已完成<span v-if="admittedTotal !== null">，共录取 {{ admittedTotal }} 人</span></h2>
                <h2 v-else-if="chainParentId">已完成第 {{ activeBatchStep }} 批<span v-if="admittedTotal !== null">，累计录取 {{ admittedTotal }} 人</span></h2>
                <h2 v-else>按批模拟</h2>
                <p v-if="chainParentId && rulesChanged" class="step-hint is-warn">
                  规则已改变。恢复原规则后可继续，也可按新规则从第一批重新开始。
                </p>
                <p v-else-if="chainParentId">续投沿用模拟 #{{ activeRun.id }} 的数据和规则。</p>
              </div>
              <div class="step-btns">
                <el-button v-if="chainParentId && rulesChanged" round :disabled="busy" @click="restoreRules">恢复原规则</el-button>
                <el-button
                  v-if="chainParentId"
                  round
                  type="primary"
                  :loading="running === nextAllowedBatch"
                  :disabled="!isBatchAllowed(nextAllowedBatch)"
                  @click="submitRun(nextAllowedBatch)"
                >
                  继续第 {{ nextAllowedBatch }} 批
                </el-button>
                <el-button
                  v-if="activeModule === 'params'"
                  round
                  :disabled="busy"
                  :loading="running === 1"
                  @click="submitRun(1)"
                >
                  {{ activeBatchStep ? '重跑第 1 批' : '执行第 1 批' }}
                </el-button>
                <el-button v-if="activeModule === 'params' && allBatchesDone" round type="primary" :disabled="busy" @click="viewResults">查看录取结果</el-button>
                <el-button v-if="activeModule === 'params' && chainParentId" link type="primary" :disabled="busy" @click="switchModule('snapshot')">查看名额变化</el-button>
                <el-button v-if="activeModule === 'snapshot' && chainParentId" link type="primary" :disabled="busy" @click="viewResults">查看阶段结果</el-button>
              </div>
            </div>
            <ol class="batch-steps">
              <li v-for="(name, index) in batchNames" :key="name" :class="{ done: index < activeBatchStep, next: index === activeBatchStep }">
                <span>{{ index + 1 }}</span>
                <div>
                  <strong>{{ name }}</strong>
                  <small v-if="index < activeBatchStep">{{ !batchAdmissions ? '已完成' : `录取 ${batchAdmissions[index]} 人` }}</small>
                  <small v-else>{{ index === activeBatchStep ? '待投档' : '未开始' }}</small>
                </div>
              </li>
            </ol>
          </section>

          <div
            v-if="activeModule === 'params'"
            id="panel-params"
            role="tabpanel"
            aria-labelledby="tab-params"
            class="module-stack"
          >
            <section class="group-section">
              <div class="group-head group-actions">
                <router-link class="data-link" to="/data">
                  {{ candidateTotal === null ? '查看考生与计划' : `考生与计划 · ${candidateTotal} 名考生` }} ›
                </router-link>
              </div>
              <div class="glass-card inset-list-card">
                <el-form :model="ruleForm" label-position="top" class="params-form" :disabled="busy">
                  <el-form-item class="inset-row">
                    <template #label>
                      <div class="param-label-row">
                        <span class="param-title">最低控制线 L</span>
                        <span class="param-range mono">范围 0–810</span>
                      </div>
                    </template>
                    <div class="slider-control">
                      <el-slider
                        v-model="ruleForm.line_min"
                        :min="0"
                        :max="810"
                        :step="1"
                        :marks="lineMinMarks"
                        show-input
                        aria-label="最低控制线 L"
                      />
                    </div>
                  </el-form-item>

                  <el-form-item class="inset-row">
                    <template #label>
                      <div class="param-label-row">
                        <span class="param-title">第一梯度线 G1</span>
                        <el-radio-group v-model="ruleForm.g1_mode" size="small">
                          <el-radio-button value="MANUAL">手动调节</el-radio-button>
                          <el-radio-button value="AUTO_TOP10">前 10% 自动</el-radio-button>
                        </el-radio-group>
                      </div>
                    </template>
                    <div v-if="ruleForm.g1_mode === 'MANUAL'" class="slider-control">
                      <el-slider
                        v-model="ruleForm.line_g1"
                        :min="ruleForm.line_min"
                        :max="810"
                        :step="1"
                        :marks="g1Marks"
                        show-input
                        aria-label="第一梯度线 G1"
                      />
                    </div>
                    <div v-else class="auto-g1-box mono">
                      <span>{{ effectiveG1 }}</span>
                      <span class="auto-g1-note">
                        {{ candidateTotal > candidateSamples.length ? `前 ${candidateSamples.length} 条样本预估（共 ${candidateTotal} 名），以运行快照为准` : '前 10% 人数向上取整，同分考生并入第一档' }}
                      </span>
                    </div>
                  </el-form-item>

                  <el-form-item class="inset-row">
                    <template #label>
                      <div class="param-label-row">
                        <span class="param-title">梯度间隔 Δ</span>
                        <span class="param-range mono">范围 10–100（步长 5）</span>
                      </div>
                    </template>
                    <div class="slider-control">
                      <el-slider
                        v-model="ruleForm.line_delta"
                        :min="10"
                        :max="100"
                        :step="5"
                        :marks="deltaMarks"
                        show-input
                        aria-label="梯度间隔 Δ"
                      />
                    </div>
                  </el-form-item>

                  <el-form-item class="inset-row inline-select-row">
                    <template #label>
                      <span class="param-title">计划控制线要求</span>
                    </template>
                    <el-select v-model="ruleForm.control_line_op" style="width: 240px; max-width: 100%">
                      <el-option label="达到或超过控制线（≥）" value=">=" />
                      <el-option label="必须高于控制线（>）" value=">" />
                    </el-select>
                  </el-form-item>
                </el-form>
              </div>
            </section>

            <section class="group-section">
              <div class="group-head">
                <h3 class="group-subtitle">当前梯度分档</h3>
              </div>
              <div class="glass-card compact-card">
                <div class="band-chips">
                  <span v-for="band in bandPreview" :key="band.idx" class="band-chip mono">
                    第{{ band.idx }}档 {{ band.range }}
                  </span>
                </div>
              </div>
            </section>
          </div>

          <div
            v-else-if="activeModule === 'snapshot'"
            id="panel-snapshot"
            v-loading="loadingRun"
            role="tabpanel"
            aria-labelledby="tab-snapshot"
            class="module-stack"
          >
            <section v-if="!activeRun && !loadingRun" class="group-section">
              <div class="glass-card compact-card">
                <el-empty description="先完成一次投档，即可查看名额和录取情况">
                  <el-button type="primary" round @click="switchModule('params')">设置投档规则</el-button>
                </el-empty>
              </div>
            </section>

            <template v-else-if="activeRun">
              <section class="group-section">
                <div class="group-head">
                  <div class="run-meta-head">
                    <h2 class="group-title">投档详情 #{{ activeRun.id }}</h2>
                    <el-tag size="small" disable-transitions :type="activeRun.status === 'SUCCESS' ? 'success' : 'danger'">
                      {{ statusLabel(activeRun.status) }}
                    </el-tag>
                    <el-tag size="small" disable-transitions type="info">
                      {{ activeRun.mode === 'FULL' ? '完整 1–4 批' : `按批至第 ${activeRun.target_batch} 批` }}
                    </el-tag>
                  </div>
                  <div class="hash-strip mono">
                    <span>数据版本 {{ (activeRun.data_version || '').slice(0, 12) }}</span>
                    <span>结果校验码 {{ (activeRun.result_hash || '').slice(0, 12) }}</span>
                  </div>
                </div>
                <div v-if="activeRun.invariants" class="glass-card compact-card">
                  <div class="invariants-grid">
                    <div
                      v-for="inv in INVARIANT_LABELS"
                      :key="inv.key"
                      class="inv-card"
                      :class="activeRun.invariants?.[inv.key] ? 'inv-ok' : 'inv-err'"
                    >
                      <div class="inv-top">
                        <el-icon class="inv-icon">
                          <SuccessFilled v-if="activeRun.invariants?.[inv.key]" />
                          <CircleCloseFilled v-else />
                        </el-icon>
                        <span class="inv-title">{{ inv.title }}</span>
                      </div>
                      <p class="inv-desc">{{ inv.desc }}</p>
                    </div>
                  </div>
                </div>
              </section>

              <section class="group-section">
                <div class="group-head">
                  <h3 class="group-subtitle">计划余额账本</h3>
                </div>
                <div class="glass-card table-card">
                  <div class="table-wrap" role="region" aria-label="计划余额账本" tabindex="0">
                    <el-table v-loading="loadingPlanStates" :data="planStateRows" stripe size="small">
                      <el-table-column label="批次" width="84">
                        <template #default="{ row }">第 {{ row.batch }} 批</template>
                      </el-table-column>
                      <el-table-column prop="school_name" label="高中" min-width="150" />
                      <el-table-column prop="junior_name" label="所属初中" min-width="150" />
                      <el-table-column prop="initial" label="初始" width="76" align="right" class-name="mono" />
                      <el-table-column prop="transferred_in" label="转入" width="76" align="right" class-name="mono" />
                      <el-table-column prop="transferred_out" label="转出" width="76" align="right" class-name="mono" />
                      <el-table-column prop="effective" label="有效名额" width="90" align="right" class-name="mono" />
                      <el-table-column prop="admitted" label="已录取" width="80" align="right" class-name="mono" />
                      <el-table-column prop="remain" label="剩余" width="76" align="right" class-name="mono" />
                      <el-table-column label="守恒校验" width="96" align="center">
                        <template #default="{ row }">
                          <el-tag
                            size="small"
                            disable-transitions
                            :type="row.initial + row.transferred_in - row.transferred_out === row.admitted + row.remain ? 'success' : 'danger'"
                          >
                            {{ row.initial + row.transferred_in - row.transferred_out === row.admitted + row.remain ? '平衡' : '异常' }}
                          </el-tag>
                        </template>
                      </el-table-column>
                    </el-table>
                  </div>
                  <div v-if="planStateTotal > planStatePageSize" class="snapshot-pager">
                    <span class="pager-hint mono">共 {{ planStateTotal }} 条计划账本</span>
                    <el-pagination
                      v-model:current-page="planStatePage"
                      :page-size="planStatePageSize"
                      :total="planStateTotal"
                      :pager-count="5"
                      layout="prev, pager, next"
                      @current-change="loadPlanStates"
                    />
                  </div>
                </div>
              </section>

              <section class="group-section">
                <div class="group-head">
                  <h3 class="group-subtitle">一二批结转流水</h3>
                </div>
                <div class="glass-card table-card">
                  <div class="table-wrap" role="region" aria-label="一二批结转流水" tabindex="0">
                    <el-table
                      v-loading="loadingTransfers"
                      :data="transferRows"
                      stripe
                      size="small"
                      empty-text="本次运行无剩余名额结转"
                    >
                      <el-table-column label="来源批次" width="100">
                        <template #default="{ row }">第 {{ row.source_batch }} 批</template>
                      </el-table-column>
                      <el-table-column prop="school_name" label="高中" min-width="150" />
                      <el-table-column prop="junior_name" label="来源初中" min-width="150" />
                      <el-table-column label="目标批次" width="100">
                        <template #default="{ row }">第 {{ row.target_batch }} 批</template>
                      </el-table-column>
                      <el-table-column prop="amount" label="转入名额" width="100" align="right" class-name="mono" />
                      <el-table-column label="流水原因" width="170">
                        <template #default="{ row }">{{ row.reason === 'INIT_ADJUST' ? '未分配名额回补' : row.reason }}</template>
                      </el-table-column>
                    </el-table>
                  </div>
                  <div v-if="transferTotal > transferPageSize" class="snapshot-pager">
                    <span class="pager-hint mono">共 {{ transferTotal }} 条结转流水</span>
                    <el-pagination
                      v-model:current-page="transferPage"
                      :page-size="transferPageSize"
                      :total="transferTotal"
                      :pager-count="5"
                      layout="prev, pager, next"
                      @current-change="loadTransferLogs"
                    />
                  </div>
                </div>
              </section>
            </template>
          </div>

          <div
            v-else
            id="panel-history"
            role="tabpanel"
            aria-labelledby="tab-history"
            class="module-stack"
          >
            <section class="group-section">
              <div class="group-head group-actions">
                <el-button size="small" round :loading="appStore.loadingRuns" @click="appStore.refreshRuns">刷新列表</el-button>
              </div>
              <div class="glass-card table-card">
                <div class="table-wrap" role="region" aria-label="模拟记录" tabindex="0">
                  <el-table :data="historyRows" stripe size="small" empty-text="暂无模拟记录">
                    <el-table-column prop="id" label="编号" width="72" class-name="mono" />
                    <el-table-column label="运行时间" width="156" class-name="mono">
                      <template #default="{ row }">{{ formatTime(row.started_at || row.created_at) }}</template>
                    </el-table-column>
                    <el-table-column label="模式" width="112">
                      <template #default="{ row }">
                        {{ row.mode === 'FULL' ? '完整 1–4 批' : `按批至第 ${row.target_batch} 批` }}
                      </template>
                    </el-table-column>
                    <el-table-column label="规则参数" min-width="196" class-name="mono">
                      <template #default="{ row }">{{ formatRuleParams(row.rule_params) }}</template>
                    </el-table-column>
                    <el-table-column label="上次记录" width="80" class-name="mono">
                      <template #default="{ row }">{{ row.parent_run_id ? `#${row.parent_run_id}` : '-' }}</template>
                    </el-table-column>
                    <el-table-column label="数据版本" width="116" class-name="mono">
                      <template #default="{ row }">{{ (row.data_version || '').slice(0, 12) }}</template>
                    </el-table-column>
                    <el-table-column label="结果校验码" width="116" class-name="mono">
                      <template #default="{ row }">{{ (row.result_hash || '').slice(0, 12) }}</template>
                    </el-table-column>
                    <el-table-column label="状态" width="96" align="center">
                      <template #default="{ row }">
                        <el-tag size="small" disable-transitions :type="row.status === 'SUCCESS' ? 'success' : 'danger'">{{ statusLabel(row.status) }}</el-tag>
                      </template>
                    </el-table-column>
                    <el-table-column label="操作" width="96" fixed="right" align="center">
                      <template #default="{ row }">
                        <el-button
                          link
                          type="primary"
                          @click="switchModule('snapshot', row.id)"
                        >
                          {{ row.is_example ? '查看示例' : '查看详情' }}
                        </el-button>
                      </template>
                    </el-table-column>
                  </el-table>
                </div>
                <el-pagination
                  v-model:current-page="historyPage"
                  hide-on-single-page
                  :page-size="historySize"
                  :total="appStore.runs.length"
                  :pager-count="5"
                  layout="prev, pager, next"
                />
              </div>
            </section>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Clock, Document, Operation } from '@element-plus/icons-vue'
import { api } from '@/api/client'
import { pickRuleParams } from '@/api/adapter'
import { INVARIANT_LABELS } from '@/constants/reasons'
import { buildGradientBands, calcAutoG1 } from '@/utils/bands'
import { useAppStore } from '@/stores/app'

const appStore = useAppStore()
const historyPage = ref(1)
const historySize = 20
const historyRows = computed(() => {
  const start = (historyPage.value - 1) * historySize
  return appStore.runs.slice(start, start + historySize)
})
const route = useRoute()
const router = useRouter()
const activeModule = ref('params')
const navWidth = window.matchMedia('(max-width: 960px)')
const compactNav = ref(navWidth.matches)
function updateNavWidth() {
  compactNav.value = navWidth.matches
}
let requestId = 0
const invalidLink = ref(false)
const batchNames = ['自主招生', '名额分配', '第三批统招', '第四批统招']
const headerOffset = ref(60)
const tabRefs = {}
let headerObserver = null

const defaultRules = {
  line_min: 492,
  line_g1: 712,
  line_delta: 40,
  control_line_op: '>=',
  g1_mode: 'MANUAL'
}
const ruleForm = ref({ ...defaultRules })

const lineMinMarks = { 0: '0', 492: '492', 712: '712', 810: '810' }
const deltaMarks = { 10: '10', 40: '40', 70: '70', 100: '100' }

const candidateSamples = ref([])
const candidateTotal = ref(null)
const validating = ref(false)
const syncingLines = ref(false)
const validateReport = ref(null)
const running = ref(null)
const loadingRun = ref(true)
const busy = computed(() => Boolean(running.value || loadingRun.value || validating.value || syncingLines.value))
const belowMinIssues = computed(() => {
  if (!validateReport.value || validateReport.value.valid) return []
  return (validateReport.value.issues || []).filter((item) =>
    item.code === 'CONTROL_LINE_BELOW_L' || item.code === 'BELOW_MIN'
  )
})
const loadError = ref('')
const activeRun = ref(null)
const chainParentId = ref(null)
const nextAllowedBatch = ref(1)
const planStateRows = ref([])
const planStatePage = ref(1)
const planStatePageSize = 20
const planStateTotal = ref(0)
const loadingPlanStates = ref(false)
const transferRows = ref([])
const transferPage = ref(1)
const transferPageSize = 20
const transferTotal = ref(0)
const loadingTransfers = ref(false)
let snapshotTableRequest = 0

const g1Marks = computed(() => {
  const min = Number(ruleForm.value.line_min) || 0
  const marks = { [min]: String(min), 810: '810' }
  if (min < 670) marks[712] = '712'
  return marks
})

const moduleItems = computed(() => {
  let paramsBadge = ''
  let paramsBadgeClass = ''
  if (validateReport.value && !validateReport.value.valid) {
    paramsBadge = '异常'
    paramsBadgeClass = 'is-danger'
  } else if (rulesChanged.value) {
    paramsBadge = '已改'
    paramsBadgeClass = 'is-warn'
  }

  return [
    {
      id: 'params',
      label: '投档规则',
      icon: Operation,
      badge: paramsBadge,
      badgeClass: paramsBadgeClass
    },
    {
      id: 'snapshot',
      label: '投档详情',
      icon: Document,
      badge: activeRun.value ? `#${activeRun.value.id}` : '',
      badgeClass: activeRun.value?.status === 'FAILED' ? 'is-danger' : ''
    },
    {
      id: 'history',
      label: '模拟记录',
      icon: Clock,
      badge: String(appStore.runs.length),
      badgeClass: ''
    }
  ]
})

function setTabRef(id, el) {
  if (el) tabRefs[id] = el
}

function switchModule(view, runId = activeRun.value?.id) {
  const query = {}
  if (view !== 'params') query.view = view
  if (view !== 'history' && runId) query.run = String(runId)
  activeModule.value = view
  if (view === 'snapshot' && activeRun.value && (!runId || runId === activeRun.value.id)) {
    loadPlanStates()
    loadTransferLogs()
  }
  router.replace({ path: '/run', query })
  window.scrollTo({ top: 0 })
}

function viewResults() {
  if (activeRun.value?.status !== 'SUCCESS') return
  router.push({ path: '/results', query: { run: activeRun.value.id } })
}

function restoreRules() {
  const picked = pickRuleParams(activeRun.value.rule_params)
  ruleForm.value = {
    ...defaultRules,
    ...(picked || {}),
    line_g1: picked?.line_g1 ?? defaultRules.line_g1
  }
}

function statusLabel(status) {
  return ({ SUCCESS: '成功', FAILED: '失败', RUNNING: '投档中', PENDING: '等待中' })[status] || status
}

function handleModuleKeydown(event, idx) {
  const ids = moduleItems.value.map((m) => m.id)
  let nextIdx = -1
  if (event.key === 'ArrowDown' || event.key === 'ArrowRight') nextIdx = (idx + 1) % ids.length
  else if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') nextIdx = (idx - 1 + ids.length) % ids.length
  else if (event.key === 'Home') nextIdx = 0
  else if (event.key === 'End') nextIdx = ids.length - 1
  if (nextIdx === -1) return
  event.preventDefault()
  const nextId = ids[nextIdx]
  switchModule(nextId)
  tabRefs[nextId]?.focus()
}

const autoG1Preview = computed(() => calcAutoG1(candidateSamples.value, ruleForm.value.line_min))
const effectiveG1 = computed(() => {
  if (ruleForm.value.g1_mode !== 'AUTO_TOP10') return ruleForm.value.line_g1
  if (chainParentId.value && !rulesChanged.value) return activeRun.value.rule_params.line_g1
  return autoG1Preview.value
})

const bandPreview = computed(() =>
  buildGradientBands(effectiveG1.value, ruleForm.value.line_delta, ruleForm.value.line_min)
)

const activeBatchStep = computed(() => {
  if (activeRun.value?.status !== 'SUCCESS') return 0
  if (activeRun.value.mode === 'FULL') return 4
  return Number(activeRun.value.target_batch || 0)
})

const allBatchesDone = computed(() => activeBatchStep.value === 4)
const batchAdmissions = computed(() => {
  if (Array.isArray(activeRun.value?.batch_admitted) && activeRun.value.batch_admitted.length === 4) {
    return activeRun.value.batch_admitted
  }
  const plans = activeRun.value?.plan_states
  if (!plans?.length) return null
  const totals = [0, 0, 0, 0]
  for (const plan of plans) totals[plan.batch - 1] += plan.admitted
  return totals
})
const admittedTotal = computed(() =>
  batchAdmissions.value?.reduce((total, count) => total + count, 0) ?? activeRun.value?.admitted_candidates ?? null
)

const rulesChanged = computed(() => {
  if (!chainParentId.value) return false
  const original = activeRun.value.rule_params
  return Object.keys(ruleForm.value).some((key) =>
    !(key === 'line_g1' && original.g1_mode === 'AUTO_TOP10') && ruleForm.value[key] !== original[key]
  )
})

watch(
  () => ruleForm.value.line_min,
  (min) => {
    if (ruleForm.value.g1_mode === 'MANUAL' && ruleForm.value.line_g1 < min) {
      ruleForm.value.line_g1 = min
    }
  }
)

watch(
  () => ruleForm.value.g1_mode,
  (mode) => {
    if (mode === 'MANUAL' && (ruleForm.value.line_g1 == null || ruleForm.value.line_g1 < ruleForm.value.line_min)) {
      ruleForm.value.line_g1 = ruleForm.value.line_g1 == null
        ? Math.max(defaultRules.line_g1, ruleForm.value.line_min)
        : ruleForm.value.line_min
    }
  }
)

watch(ruleForm, () => { validateReport.value = null }, { deep: true })

function isBatchAllowed(batch) {
  if (busy.value) return false
  if (batch === 1) return true
  return !rulesChanged.value && batch === nextAllowedBatch.value
}

function formatTime(iso) {
  if (!iso) return '-'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

function formatRuleParams(rp) {
  if (!rp) return '-'
  return `L=${rp.line_min} / G1=${rp.line_g1} / Δ=${rp.line_delta} / ${rp.control_line_op || '>='}`
}

async function loadPlanStates() {
  const run = activeRun.value
  if (!run) {
    planStateRows.value = []
    planStateTotal.value = 0
    return
  }
  if (run.plan_states?.length) {
    const start = (planStatePage.value - 1) * planStatePageSize
    planStateRows.value = run.plan_states.slice(start, start + planStatePageSize)
    planStateTotal.value = run.plan_states.length
    return
  }
  if (appStore.mockMode || !run.plan_states_total) {
    planStateRows.value = []
    planStateTotal.value = 0
    return
  }
  const reqId = ++snapshotTableRequest
  loadingPlanStates.value = true
  try {
    const res = await api.getRunPlanStates(run.id, { page: planStatePage.value, page_size: planStatePageSize })
    if (reqId !== snapshotTableRequest) return
    planStateRows.value = res.items || []
    planStateTotal.value = res.total ?? planStateRows.value.length
  } catch {
    if (reqId === snapshotTableRequest) {
      planStateRows.value = []
      planStateTotal.value = 0
    }
  } finally {
    if (reqId === snapshotTableRequest) loadingPlanStates.value = false
  }
}

async function loadTransferLogs() {
  const run = activeRun.value
  if (!run) {
    transferRows.value = []
    transferTotal.value = 0
    return
  }
  if (run.transfer_logs?.length) {
    const start = (transferPage.value - 1) * transferPageSize
    transferRows.value = run.transfer_logs.slice(start, start + transferPageSize)
    transferTotal.value = run.transfer_logs.length
    return
  }
  if (appStore.mockMode || !run.transfer_logs_total) {
    transferRows.value = []
    transferTotal.value = 0
    return
  }
  const runId = run.id
  loadingTransfers.value = true
  try {
    const res = await api.getRunTransferLogs(runId, { page: transferPage.value, page_size: transferPageSize })
    if (activeRun.value?.id !== runId) return
    transferRows.value = res.items || []
    transferTotal.value = res.total ?? transferRows.value.length
  } catch {
    if (activeRun.value?.id === runId) {
      transferRows.value = []
      transferTotal.value = 0
    }
  } finally {
    if (activeRun.value?.id === runId) loadingTransfers.value = false
  }
}

function selectRun(run) {
  snapshotTableRequest++
  activeRun.value = run
  planStatePage.value = 1
  transferPage.value = 1
  if (run) {
    appStore.setActiveRun(run.id)
    restoreRules()
  } else {
    ruleForm.value = { ...defaultRules }
    planStateRows.value = []
    planStateTotal.value = 0
    transferRows.value = []
    transferTotal.value = 0
  }
  const canContinue = run?.mode === 'BATCH' && run.status === 'SUCCESS' && activeBatchStep.value < 4
  chainParentId.value = canContinue ? run.id : null
  nextAllowedBatch.value = canContinue ? activeBatchStep.value + 1 : 1
  if (run && activeModule.value === 'snapshot') {
    loadPlanStates()
    loadTransferLogs()
  }
}

async function loadCandidatePreview(id) {
  try {
    const res = await api.listEntities('candidates', { page: 1, page_size: 500 })
    if (id !== requestId) return
    candidateSamples.value = res.items || []
    candidateTotal.value = res.total ?? candidateSamples.value.length
  } catch {
    if (id !== requestId) return
    candidateSamples.value = []
    candidateTotal.value = null
  }
}

function currentRules() {
  return {
    line_min: ruleForm.value.line_min,
    line_g1: ruleForm.value.g1_mode === 'AUTO_TOP10' ? null : ruleForm.value.line_g1,
    line_delta: ruleForm.value.line_delta,
    control_line_op: ruleForm.value.control_line_op,
    g1_mode: ruleForm.value.g1_mode
  }
}

async function handleValidate() {
  if (busy.value) return
  const id = requestId
  loadError.value = ''
  validating.value = true
  try {
    const report = await api.validateRun({ year: 2026, rule_params: currentRules() })
    if (id !== requestId) return
    validateReport.value = report
    switchModule('params')
  } catch (err) {
    if (id === requestId) loadError.value = err.message || '数据检查失败'
  } finally {
    if (id === requestId) validating.value = false
  }
}

async function handleSyncControlLines() {
  if (busy.value || !belowMinIssues.value.length) return
  const target = ruleForm.value.line_min
  const count = belowMinIssues.value.length
  const id = requestId
  try {
    await ElMessageBox.confirm(
      `将 ${count} 条低于 ${target} 的计划控制线调整至 ${target}，高于 ${target} 的保持不变。`,
      '同步计划控制线',
      { confirmButtonText: '同步并复检', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return
  }
  if (id !== requestId || ruleForm.value.line_min !== target) return
  loadError.value = ''
  syncingLines.value = true
  try {
    const res = await api.updatePlanControlLine({
      year: 2026,
      control_line: target,
      mode: 'RAISE_ONLY'
    })
    if (id !== requestId) return
    ElMessage.success(`已更新 ${res.updated} 条计划控制线`)
    const report = await api.validateRun({ year: 2026, rule_params: currentRules() })
    if (id === requestId && ruleForm.value.line_min === target) {
      validateReport.value = report
    }
  } catch (err) {
    if (id === requestId) loadError.value = err.message || '同步计划控制线失败'
  } finally {
    if (id === requestId) syncingLines.value = false
  }
}

async function submitRun(batch) {
  if (busy.value || (batch && !isBatchAllowed(batch))) return
  const id = requestId
  running.value = batch || 'FULL'
  loadError.value = ''
  validateReport.value = null
  try {
    const parentId = batch > 1 ? chainParentId.value : null
    const run = await api.createRun({
      year: 2026,
      mode: batch ? 'BATCH' : 'FULL',
      target_batch: batch || 4,
      parent_run_id: parentId,
      rule_params: parentId ? pickRuleParams(activeRun.value.rule_params) : currentRules()
    })
    if (id !== requestId) return
    selectRun(run)
    switchModule(chainParentId.value ? activeModule.value : 'snapshot')
    if (run.status === 'FAILED') loadError.value = '投档检查未通过，请查看本次详情'
    await appStore.refreshRuns()
  } catch (err) {
    if (id !== requestId) return
    const issues = err.response?.data?.errors
    if (issues?.length) {
      validateReport.value = { valid: false, issues }
      switchModule('params')
    } else {
      loadError.value = err.message || '模拟投档失败'
    }
  } finally {
    if (id === requestId) running.value = null
  }
}

async function initPage() {
  const id = ++requestId
  loadingRun.value = true
  running.value = null
  validating.value = false
  invalidLink.value = false
  validateReport.value = null
  loadError.value = ''
  const { view, run } = route.query
  activeModule.value = ['history', 'snapshot'].includes(view) ? view : 'params'
  selectRun(null)
  try {
    await Promise.all([appStore.refreshRuns(), loadCandidatePreview(id)])
    if (id !== requestId) return
    const selected = appStore.runs.find((item) => item.id === appStore.activeRunId && !item.is_example)
    const requested = run === undefined ? selected?.id : Number(run)
    if (run !== undefined && (typeof run !== 'string' || !/^[1-9]\d*$/.test(run) || !Number.isSafeInteger(requested))) {
      throw new Error('模拟编号无效，请从模拟记录重新选择。')
    }
    if (!requested) return
    const record = await api.getRun(requested, { includeDetails: false })
    if (id !== requestId) return
    if (record?.id !== requested) throw new Error('未找到指定的模拟记录。')
    selectRun(record)
  } catch (err) {
    if (id !== requestId) return
    invalidLink.value = run !== undefined
    loadError.value = err.message || '无法载入模拟记录'
    if (invalidLink.value) activeModule.value = 'history'
  } finally {
    if (id === requestId) loadingRun.value = false
  }
}

watch(() => route.query, ({ view, run }) => {
  if (route.path !== '/run') return
  const panel = ['history', 'snapshot'].includes(view) ? view : 'params'
  if (invalidLink.value || (run !== undefined && (!activeRun.value || run !== String(activeRun.value.id)))) {
    initPage()
    return
  }
  activeModule.value = panel
  if (panel === 'snapshot' && activeRun.value) {
    loadPlanStates()
    loadTransferLogs()
  }
})

watch(() => appStore.mockMode, () => {
  historyPage.value = 1
  if (route.query.run !== undefined) {
    router.replace({ path: '/run' }).then(() => {
      if (route.path === '/run') initPage()
    })
  } else {
    initPage()
  }
})

function observeHeaderHeight() {
  const headerEl = document.querySelector('.app-header')
  if (!headerEl) return
  const update = () => {
    headerOffset.value = Math.round(headerEl.getBoundingClientRect().height)
  }
  update()
  if (typeof ResizeObserver !== 'undefined') {
    headerObserver = new ResizeObserver(update)
    headerObserver.observe(headerEl)
  }
}

onMounted(() => {
  observeHeaderHeight()
  navWidth.addEventListener('change', updateNavWidth)
  initPage()
})

onBeforeUnmount(() => {
  requestId++
  navWidth.removeEventListener('change', updateNavWidth)
  headerObserver?.disconnect()
  headerObserver = null
})
</script>

<style scoped>
.console-page {
  --apple-ink: #1d1d1f;
  --apple-secondary: #515156;
  --apple-muted: #66666b;
  --apple-accent: #2359ca;
  --apple-accent-hover: #1846a4;
  --apple-line: rgba(29, 29, 31, 0.08);
  --apple-line-strong: rgba(29, 29, 31, 0.14);
  --glass-bg: rgba(255, 255, 255, 0.78);
  --glass-bg-soft: rgba(255, 255, 255, 0.66);
  --glass-border: rgba(255, 255, 255, 0.9);
  --glass-shadow: 0 10px 28px rgba(15, 23, 42, 0.06), 0 1px 3px rgba(15, 23, 42, 0.04), inset 0 1px 0 rgba(255, 255, 255, 0.92);
  --glass-shadow-float: 0 14px 36px rgba(15, 23, 42, 0.10), 0 2px 6px rgba(15, 23, 42, 0.05), inset 0 1px 0 rgba(255, 255, 255, 0.95);
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  position: relative;
}

.console-backdrop {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background:
    radial-gradient(circle at 12% 12%, rgba(35, 89, 202, 0.11), transparent 38%),
    radial-gradient(circle at 86% 14%, rgba(88, 86, 214, 0.08), transparent 40%),
    radial-gradient(circle at 52% 94%, rgba(4, 120, 87, 0.045), transparent 42%),
    #f1f3f7;
}

.console-foreground {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.floating-actions {
  flex-wrap: wrap;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.72);
  backdrop-filter: saturate(180%) blur(24px);
  -webkit-backdrop-filter: saturate(180%) blur(24px);
  border: 1px solid var(--glass-border);
  box-shadow: var(--glass-shadow-float);
}

.floating-actions :deep(.el-button) {
  margin-left: 0;
}

.floating-actions :deep(.glass-btn) {
  border-radius: 999px;
  padding: 8px 16px;
  background: rgba(255, 255, 255, 0.78);
  border-color: var(--apple-line);
  color: var(--apple-ink);
  font-weight: 500;
}

@media (hover: hover) {
  .floating-actions :deep(.glass-btn:not(.is-primary):hover) {
    background: #ffffff;
    border-color: var(--apple-line-strong);
    color: var(--apple-ink);
  }

  .floating-actions :deep(.glass-btn.is-primary:hover) {
    background: var(--apple-accent-hover);
    border-color: var(--apple-accent-hover);
  }
}

.floating-actions :deep(.glass-btn.is-primary) {
  background: var(--apple-accent);
  border-color: var(--apple-accent);
  color: #ffffff;
  font-weight: 600;
  box-shadow: 0 3px 10px rgba(35, 89, 202, 0.28);
}

.console-title-bar {
  display: flex;
  align-items: center;
  min-height: 62px;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding: 7px 10px 7px 22px;
  position: sticky;
  top: calc(var(--console-header-offset, 60px) + 8px);
  z-index: 5;
  border-radius: 18px;
  background: var(--glass-bg);
  backdrop-filter: saturate(180%) blur(22px);
  -webkit-backdrop-filter: saturate(180%) blur(22px);
  border: 1px solid var(--glass-border);
  box-shadow: var(--glass-shadow);
}

.console-l1 {
  margin: 0;
  font-size: 1.125rem;
  font-weight: 600;
  line-height: 1.25;
  letter-spacing: -0.015em;
  color: var(--apple-ink);
  text-wrap: balance;
}

.console-alert {
  border-radius: 14px;
}

.console-layout {
  display: grid;
  grid-template-columns: 224px minmax(0, 1fr);
  gap: var(--space-5);
  align-items: start;
}

.console-sidebar {
  position: sticky;
  top: calc(var(--console-header-offset, 60px) + 90px);
  padding: 12px;
  border-radius: 20px;
  background: var(--glass-bg-soft);
  backdrop-filter: saturate(180%) blur(22px);
  -webkit-backdrop-filter: saturate(180%) blur(22px);
  border: 1px solid var(--glass-border);
  box-shadow: var(--glass-shadow);
}

.module-nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.module-tab {
  width: 100%;
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: 9px 12px;
  border: 1px solid transparent;
  border-radius: 999px;
  background: transparent;
  color: var(--apple-secondary);
  font-family: inherit;
  font-size: 0.875rem;
  font-weight: 500;
  line-height: 1.3;
  text-align: left;
  cursor: pointer;
  transition: background-color 150ms ease, color 150ms ease, box-shadow 150ms ease;
}

@media (hover: hover) {
  .module-tab:not(.is-active):hover {
    background: rgba(29, 29, 31, 0.05);
    color: var(--apple-ink);
  }
}

.module-tab.is-active {
  background: var(--apple-accent);
  color: #ffffff;
  font-weight: 600;
  box-shadow: 0 4px 12px rgba(35, 89, 202, 0.24);
}

.module-icon {
  flex-shrink: 0;
  font-size: 1rem;
}

.module-label {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
}

.module-badge {
  flex-shrink: 0;
  padding: 1px 7px;
  border-radius: 999px;
  background: rgba(29, 29, 31, 0.06);
  color: var(--apple-secondary);
  font-size: 0.75rem;
  font-weight: 600;
}

.module-tab.is-active .module-badge {
  background: rgba(255, 255, 255, 0.24);
  color: #ffffff;
}

.module-badge.is-warn {
  background: var(--color-status-warning-bg);
  color: var(--color-status-warning);
}

.module-badge.is-danger {
  background: var(--color-status-danger-bg);
  color: var(--color-status-danger);
}

.module-tab.is-active .module-badge.is-warn,
.module-tab.is-active .module-badge.is-danger {
  background: rgba(255, 255, 255, 0.92);
}

.console-content {
  min-width: 0;
}

.module-stack {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.group-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.group-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: 0 14px;
  flex-wrap: wrap;
}

.group-actions {
  justify-content: flex-end;
}

.group-title {
  margin: 0;
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.3;
  letter-spacing: 0.01em;
  color: var(--apple-secondary);
}

.group-subtitle {
  margin: 0;
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.3;
  color: var(--apple-secondary);
}

.glass-card {
  border-radius: 18px;
  background: var(--glass-bg);
  backdrop-filter: saturate(180%) blur(22px);
  -webkit-backdrop-filter: saturate(180%) blur(22px);
  border: 1px solid var(--glass-border);
  box-shadow: var(--glass-shadow);
  min-width: 0;
}

.inset-list-card {
  padding: 4px 22px;
}

.compact-card {
  padding: 18px 22px;
}

.table-card {
  padding: 8px 10px 10px;
  overflow: hidden;
}

.table-card :deep(.el-table) {
  background: transparent;
  --el-table-bg-color: transparent;
  --el-table-tr-bg-color: transparent;
  --el-table-header-bg-color: rgba(242, 244, 248, 0.78);
  --el-table-row-hover-bg-color: rgba(35, 89, 202, 0.04);
  --el-table-border-color: var(--apple-line);
  border-radius: 12px;
  overflow: hidden;
}

.table-card :deep(.el-table th.el-table__cell) {
  background-color: rgba(242, 244, 248, 0.78) !important;
  color: var(--apple-secondary);
}

.params-form {
  display: flex;
  flex-direction: column;
}

.params-form :deep(.el-form-item) {
  margin-bottom: 0;
}

.inset-row {
  padding: 16px 0;
}

.inset-row + .inset-row {
  border-top: 1px solid var(--apple-line);
}

.inline-select-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  flex-wrap: wrap;
}

.inline-select-row :deep(.el-form-item__label) {
  width: auto;
  margin-bottom: 0;
}

.inline-select-row :deep(.el-form-item__content) {
  flex: 0 0 auto;
}

.params-form :deep(.el-form-item__label) {
  width: 100%;
  padding-right: 0;
  margin-bottom: var(--space-2);
  font-weight: 600;
  color: var(--apple-ink);
}

.param-label-row {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  flex-wrap: wrap;
}

.param-title {
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--apple-ink);
}

.param-range {
  font-size: 0.75rem;
  font-weight: 400;
  color: var(--apple-muted);
}

.slider-control {
  width: 100%;
  padding: 2px 6px 20px;
}

.slider-control :deep(.el-slider__bar) {
  background-color: var(--apple-accent);
}

.slider-control :deep(.el-slider__button) {
  border-color: var(--apple-accent);
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.16);
}

.slider-control :deep(.el-slider__marks-text) {
  font-family: var(--font-mono);
  font-size: 0.75rem;
  color: var(--apple-muted);
  white-space: nowrap;
}

.auto-g1-box {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
  min-height: 36px;
  padding: 6px 12px;
  background: rgba(242, 244, 248, 0.8);
  border: 1px solid var(--apple-line);
  border-radius: 10px;
  font-weight: 600;
  color: var(--apple-ink);
}

.auto-g1-note {
  font-size: 0.75rem;
  font-weight: 400;
  color: var(--apple-muted);
}

.data-link,
.validate-head a {
  color: var(--apple-accent);
  font-size: 0.8125rem;
  font-weight: 500;
  text-decoration: none;
}

.data-link:hover,
.validate-head a:hover {
  text-decoration: underline;
}

.progress-summary {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
}

.progress-summary h2 {
  color: var(--color-text-primary);
  font-size: 1.0625rem;
  margin: 0;
}

.progress-summary p {
  margin: 4px 0 0;
  font-size: 0.8125rem;
  color: var(--color-text-secondary);
}

.batch-steps {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  padding: 0;
  list-style: none;
  margin: 16px 0 0;
}

.batch-steps li {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px;
  border-radius: 12px;
  background: var(--color-bg-subtle);
  color: var(--color-text-secondary);
  font-size: 0.8125rem;
}

.batch-steps .next {
  color: var(--apple-accent);
  background: var(--color-accent-soft);
}

.batch-steps .done {
  color: var(--color-status-success);
  background: var(--color-status-success-bg);
}

.batch-steps li span {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  flex-shrink: 0;
  border: 1px solid currentColor;
  border-radius: 50%;
  font-weight: 600;
}

.batch-steps small {
  display: block;
  font-size: 0.75rem;
  font-variant-numeric: tabular-nums;
}

.step-btns {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.step-btns :deep(.el-button) {
  margin-left: 0;
}

.step-hint.is-warn {
  font-size: 0.75rem;
  color: var(--color-status-warning);
  font-weight: 600;
}

.band-chips {
  display: flex;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.band-chip {
  font-size: 0.75rem;
  padding: 4px 10px;
  background: rgba(242, 244, 248, 0.85);
  border: 1px solid var(--apple-line);
  border-radius: 999px;
  color: var(--apple-ink);
}

.validate-box {
  padding: var(--space-3) var(--space-4);
  border-radius: 16px;
  font-size: 0.875rem;
  backdrop-filter: saturate(180%) blur(20px);
  -webkit-backdrop-filter: saturate(180%) blur(20px);
  box-shadow: var(--glass-shadow);
}

.validate-box.is-pass {
  background: rgba(236, 253, 245, 0.88);
  border: 1px solid var(--color-status-success-border);
  color: var(--color-status-success);
}

.validate-box.is-fail {
  background: rgba(254, 242, 242, 0.90);
  border: 1px solid var(--color-status-danger-border);
  color: var(--color-status-danger);
}

.validate-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
  font-weight: 600;
}

.issue-list {
  margin: var(--space-2) 0 0;
  padding-inline-start: 20px;
  max-height: 220px;
  overflow-y: auto;
}

.run-meta-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.hash-strip {
  display: flex;
  gap: var(--space-3);
  font-size: 0.75rem;
  color: var(--apple-muted);
  flex-wrap: wrap;
}

.invariants-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: var(--space-3);
}

.inv-card {
  padding: 10px 12px;
  border-radius: 12px;
  border: 1px solid var(--apple-line);
}

.inv-ok {
  background: rgba(236, 253, 245, 0.85);
  border-color: var(--color-status-success-border);
}

.inv-err {
  background: rgba(254, 242, 242, 0.90);
  border-color: var(--color-status-danger-border);
}

.inv-top {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  font-size: 0.875rem;
}

.inv-ok .inv-top {
  color: var(--color-status-success);
}

.inv-err .inv-top {
  color: var(--color-status-danger);
}

.inv-desc {
  margin: 4px 0 0;
  font-size: 0.75rem;
  line-height: 1.4;
  color: var(--apple-secondary);
}

.table-wrap {
  overflow-x: auto;
}

@media (max-width: 960px) {
  .console-layout {
    grid-template-columns: minmax(0, 1fr);
  }

  .console-sidebar {
    position: static;
  }

  .module-nav {
    flex-direction: row;
    flex-wrap: wrap;
  }

  .module-tab {
    width: auto;
    flex: 1 1 140px;
    justify-content: center;
  }

  .module-label {
    flex: 0 1 auto;
  }
}

@media (max-width: 768px) {
  .floating-actions {
    padding: 3px;
    max-width: 100%;
  }

  .floating-actions :deep(.glass-btn) {
    padding: 7px 9px;
  }

  .console-title-bar {
    padding: 10px 14px;
    position: static;
  }

  .batch-steps {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .batch-steps li {
    padding: 9px 8px;
    gap: 6px;
  }

  .console-sidebar {
    padding: 6px;
  }

  .module-tab {
    flex: 1 1 0;
    padding: 9px 2px;
    gap: 4px;
    font-size: 0.8125rem;
  }

  .module-icon,
  .module-badge {
    display: none;
  }

  .validate-head {
    flex-wrap: wrap;
  }

  .inset-list-card,
  .compact-card {
    padding-inline: 16px;
  }

  .slider-control {
    padding: 2px 10px 8px;
  }

  .slider-control :deep(.el-slider) {
    height: auto;
    flex-wrap: wrap;
    align-items: flex-start;
    gap: var(--space-2);
  }

  .slider-control :deep(.el-slider__runway.show-input) {
    margin-right: 0;
    flex: 1 1 100%;
  }

  .slider-control :deep(.el-slider__input) {
    width: 132px;
    margin-top: 24px;
  }
}

.snapshot-pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  gap: 12px;
  flex-wrap: wrap;
}

.pager-hint {
  font-size: 0.8125rem;
  color: var(--apple-muted);
}
</style>
