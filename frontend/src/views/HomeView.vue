<template>
  <div class="home">
    <section class="hero">
      <img class="campus" src="/guangzhou.png" width="1344" height="756" alt="" fetchpriority="high" />
      <div class="wrap intro">
        <h1>中考录取模拟</h1>
        <div class="actions">
          <el-button class="start" type="primary" :loading="running" :disabled="loading || !ready" @click="start">
            <svg v-if="!running" width="17" height="17" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
              <path d="M4 4a1.6 1.6 0 0 1 2.5-1.4l10 6a1.6 1.6 0 0 1 0 2.8l-10 6A1.6 1.6 0 0 1 4 16Z"/>
            </svg>
            {{ running ? '正在模拟' : '开始模拟' }}
          </el-button>
          <router-link class="customize" to="/run"><el-icon :size="18"><Operation /></el-icon>调整规则</router-link>
        </div>
        <div class="data-info">
          <template v-if="loading">正在读取数据…</template>
          <template v-else-if="counts">
            <span>{{ appStore.mockMode ? '本地演示' : '后端服务' }}</span>
            <span>{{ counts.candidates.toLocaleString() }} 名考生</span>
            <span>{{ counts.schools }} 所高中</span>
          </template>
          <router-link to="/data">查看数据 <el-icon><ArrowRight /></el-icon></router-link>
        </div>
      </div>
    </section>

    <div class="wrap below">
      <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon>
        <el-button v-if="!counts" link type="primary" @click="loadData">重试</el-button>
        <router-link v-else to="/data">检查数据</router-link>
      </el-alert>

      <div class="columns">
        <section aria-labelledby="examples-title">
          <div class="section-line">
            <h2 id="examples-title">体验案例</h2>
          </div>
          <div class="examples">
            <component
              :is="sample ? RouterLink : 'button'"
              v-for="(item, i) in examples"
              :key="item.preset"
              :to="sample ? { path: '/cases', query: { run: sample.id, preset: item.preset } } : undefined"
              class="example"
              :class="{ green: i === 1 }"
              @click="!sample && openSample(item)"
            >
              <img :src="item.icon" width="94" height="94" alt="" />
              <strong>{{ item.question }}<br />{{ item.followUp }}</strong>
              <span class="try">{{ item.action }} <el-icon><Right /></el-icon></span>
            </component>
          </div>
        </section>

        <section aria-labelledby="history-title">
          <div class="section-line">
            <h2 id="history-title">最近模拟</h2>
            <router-link class="more" to="/run?view=history">全部记录 <el-icon><ArrowRight /></el-icon></router-link>
          </div>
          <div class="recent">
            <router-link v-for="run in recent" :key="run.id" :to="destination(run)" class="record">
              <span class="record-icon"><el-icon :size="19"><component :is="inProgress(run) ? Clock : Document" /></el-icon></span>
              <span class="record-body">
                <strong>{{ recordName(run) }}</strong>
                <small v-if="!run.is_example">{{ recordDetail(run) }}</small>
              </span>
              <span class="next">{{ nextAction(run) }} <el-icon><ArrowRight /></el-icon></span>
            </router-link>
            <div v-if="!recent.length" class="empty">{{ appStore.loadingRuns ? '正在加载…' : '完成模拟后，可以从这里回看结果。' }}</div>
            <router-link v-if="recent.length === 1 && sample && recent[0].is_example" class="record" to="/run">
              <span class="record-icon"><el-icon :size="19"><VideoPlay /></el-icon></span>
              <span class="record-body">
                <strong>分批模拟</strong>
              </span>
              <span class="next">去体验 <el-icon><ArrowRight /></el-icon></span>
            </router-link>
          </div>
        </section>
      </div>
      <footer v-if="appStore.mockMode">刷新将重置本地演示数据和记录。</footer>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { ArrowRight, Clock, Document, Operation, Right } from '@element-plus/icons-vue'
import { useAppStore } from '@/stores/app'
import { api } from '@/api/client'

const router = useRouter()
const appStore = useAppStore()
const examples = [
  { preset: 'case1', question: '690 分被录取，', followUp: '710 分为何落选？', action: '调整志愿顺序', icon: '/order.svg' },
  { preset: 'case2', question: '考了 715 分，', followUp: '为何四批都落选？', action: '补填第四批志愿', icon: '/choice.svg' }
]
const loading = ref(false)
const running = ref(false)
const counts = ref(null)
const error = ref('')
const ready = computed(() => counts.value?.candidates && counts.value?.schools && counts.value?.plans)
const sample = computed(() => appStore.runs.find(run => run.is_example))
const recent = computed(() => appStore.runs.slice(0, 3))

const inProgress = run => run.status === 'SUCCESS' && run.mode === 'BATCH' && run.target_batch < 4
function destination(run) {
  if (run.status !== 'SUCCESS') return { path: '/run', query: { view: 'snapshot', run: run.id } }
  return { path: inProgress(run) ? '/run' : '/results', query: { run: run.id } }
}
function recordName(run) {
  if (run.is_example) return '16 人示例'
  return (run.mode === 'FULL' ? '完整模拟' : '分批模拟') + ' #' + run.id
}
function recordDetail(run) {
  if (run.status !== 'SUCCESS') return '请查看运行状态'
  if (inProgress(run)) return '已完成第 ' + run.target_batch + ' 批'
  const time = new Date(run.finished_at || run.started_at)
  return Number.isNaN(time.getTime()) ? '四批已完成' : time.toLocaleString('zh-CN', {
    month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false
  })
}
function nextAction(run) {
  if (run.status !== 'SUCCESS') return '看详情'
  return inProgress(run) ? '继续投档' : '看结果'
}

let revision = 0
onBeforeUnmount(() => { revision++ })
watch(() => appStore.mockMode, loadData, { immediate: true })

async function loadData() {
  const version = ++revision
  loading.value = true
  running.value = false
  counts.value = null
  error.value = ''
  try {
    const first = { page: 1, page_size: 1 }
    const [candidates, schools, plans] = await Promise.all([
      api.listEntities('candidates', first),
      api.listEntities('schools', { ...first, school_type: 'HIGH' }),
      api.listEntities('plans', first)
    ])
    if (version !== revision) return
    counts.value = { candidates: candidates.total, schools: schools.total, plans: plans.total }
    if (!ready.value) error.value = '请先在数据与计划中准备考生、高中和招生计划。'
  } catch {
    if (version === revision) error.value = '无法读取当前数据。请检查服务连接，或在右上角设置中选择本地演示。'
  } finally {
    if (version === revision) loading.value = false
  }
}

async function start() {
  if (running.value || !ready.value) return
  const version = revision
  const config = {
    year: 2026,
    rule_params: { line_min: 492, line_g1: 712, line_delta: 40, control_line_op: '>=', g1_mode: 'MANUAL' }
  }
  running.value = true
  error.value = ''
  try {
    const report = await api.validateRun(config)
    if (version !== revision) return
    if (!report.valid) {
      error.value = report.issues?.[0]?.message || '数据校验未通过，请检查数据后重试。'
      return
    }
    const run = await api.createRun({ ...config, mode: 'FULL', target_batch: 4 })
    if (version !== revision) return
    appStore.setActiveRun(run.id)
    await appStore.refreshRuns()
    if (version === revision) await router.push(destination(run))
  } catch (err) {
    if (version === revision) error.value = err.response?.data?.errors?.[0]?.message || '模拟未完成，请检查数据或在模拟投档中调整规则。'
  } finally {
    if (version === revision) running.value = false
  }
}

async function openSample(item) {
  if (!appStore.mockMode) {
    const confirm = await ElMessageBox.confirm('案例使用独立的 16 人样例。切换到本地演示后，可在设置中切回后端服务。', '体验案例', {
      confirmButtonText: '切换并体验', cancelButtonText: '取消'
    }).catch(() => false)
    if (!confirm) return
    appStore.toggleMock(true)
  }
  await appStore.refreshRuns()
  if (sample.value) router.push({ path: '/cases', query: { run: sample.value.id, preset: item.preset } })
  else error.value = '示例加载失败，请稍后重试。'
}
</script>

<style scoped>
.home { min-height: calc(100dvh - 71px); background: #f6f9fd; }
.wrap { width: min(100% - 80px, 1180px); margin-inline: auto; }
.hero {
  position: relative;
  overflow: hidden;
  background: #ebf4fd;
}
.campus {
  position: absolute;
  right: 0;
  top: 0;
  width: min(68%, 1080px);
  height: 100%;
  object-fit: cover;
  object-position: 86% 16%;
  mask-image: linear-gradient(to right, transparent, black 32%);
  pointer-events: none;
}
.intro {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  min-height: clamp(320px, 31.5vw, 500px);
  padding-block: 44px;
}
.actions, .customize, .data-info, .data-info a, .section-line, .more, .try, .record, .next {
  display: flex;
  align-items: center;
}
a { color: inherit; text-decoration: none; }
h1 { margin: 0; font-size: clamp(36px, 3.7vw, 54px); line-height: 1.25; letter-spacing: .015em; color: #102e59; }
.actions { width: 100%; gap: 16px; margin: 34px 0 19px; }
.start, .customize {
  height: 50px;
  min-width: 146px;
  border-radius: 13px;
  display: inline-flex;
  justify-content: center;
  gap: 9px;
  font-size: 16px;
  font-weight: 600;
}
.start { min-width: 164px; background: #235ed6; box-shadow: 0 6px 16px #1950c52b; }
.start:not(:disabled):hover { background: #184ec1; }
.start:disabled { opacity: .6; }
.start svg { margin-right: 6px; }
.customize { background: #ffffffeb; border: 1px solid #c8daf4; color: #214b89; }
.customize:hover { border-color: var(--color-accent); color: var(--color-accent); }
.data-info { flex-wrap: wrap; gap: 6px 0; color: #506581; font-size: 14px; }
.data-info span + span::before { content: '·'; padding: 0 9px; }
.data-info a, .more, .next { color: #2055b9; gap: 3px; }
.data-info a { margin-left: 16px; }
.data-info a:hover, .more:hover { text-decoration: underline; }
.below { padding-block: 32px 20px; }
.el-alert { margin-bottom: 18px; }
.columns { display: grid; grid-template-columns: 2fr 1fr; gap: 36px; }
.columns section { min-width: 0; }
.section-line { gap: 14px; margin-bottom: 18px; font-size: 14px; color: #5c708c; }
h2 { color: #142b4e; font-size: 22px; margin: 0; }
.more { margin-left: auto; }
.examples { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
.example, .recent {
  border-radius: 18px;
  border: 1px solid #dbe6f3;
  box-shadow: 0 4px 14px #30588506;
  background: white;
}
.example {
  position: relative;
  min-height: 168px;
  padding: 25px;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  color: var(--color-accent);
  background: linear-gradient(128deg, #fff 36%, #edf4ff);
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: transform .2s, box-shadow .2s;
}
.example.green { background: linear-gradient(128deg, #fff 36%, #e7f9f5); color: #007864; }
.example:hover { box-shadow: 0 10px 26px #30588515; transform: translateY(-3px); }
.example strong {
  color: #162f51;
  font-size: clamp(17px, 1.42vw, 20px);
  line-height: 1.6;
  margin: 0 0 20px;
  width: 76%;
  text-wrap: balance;
}
.try { gap: 6px; font-size: 14px; margin-top: auto; font-weight: 600; }
.example img { position: absolute; right: 4%; bottom: 12%; width: 25%; height: auto; }
.recent { padding-inline: 20px; min-height: 168px; display: flex; flex-direction: column; }
.record { gap: 12px; padding-block: 14px; flex: 1; }
.record:hover strong { color: var(--color-accent); }
.record + .record { border-top: 1px solid #e7edf5; }
.record-icon {
  width: 40px; height: 40px; border-radius: 12px; background: #edf4ff; color: #386ccc;
  display: grid; place-items: center; flex-shrink: 0;
}
.record-body { display: grid; gap: 4px; }
.record strong { font-size: 15px; }
.record small, footer { font-size: 13px; color: #5c708c; }
.next { margin-left: auto; font-size: 14px; white-space: nowrap; }
.empty { margin: auto; color: #5c708c; }
footer { margin-top: 24px; }
@media (min-width: 1720px) {
  .campus {
    right: calc(50% - 860px);
    mask-image: linear-gradient(to right, transparent, black 32% 92%, transparent);
  }
}
@media (max-width: 1130px) {
  .columns { gap: 24px; grid-template-columns: 1.8fr 1fr; }
  .examples { gap: 14px; }
  .example { padding: 19px; }
  .example img { bottom: 6%; width: 23%; }
  .example strong { width: 90%; }
}
@media (max-width: 970px) {
  .wrap { width: calc(100% - 48px); }
  .columns { grid-template-columns: 1fr; }
  .record { padding-block: 18px; }
  .recent { min-height: 0; }
  .campus { width: 64%; }
  .example img { width: 22%; bottom: 12%; }
  .example strong { width: 76%; }
}
@media (max-width: 760px) {
  .wrap { width: calc(100% - 36px); }
  .hero { display: flex; flex-direction: column-reverse; }
  .campus {
    position: static;
    width: 100%;
    height: clamp(218px, 66vw, 332px);
    object-position: right 16%;
    mask-image: linear-gradient(to bottom, transparent, black 14%);
  }
  .intro { min-height: 0; padding-block: 32px 0; }
  h1 { font-size: 32px; }
  .actions { margin: 24px 0 14px; gap: 12px; }
  .start, .customize { min-width: 0; flex: 1; max-width: 175px; height: 46px; font-size: 15px; }
  .data-info { font-size: 13px; }
  .data-info span + span::before { padding: 0 6px; }
  .data-info a { margin-left: 10px; }
  .section-line { gap: 10px; font-size: 12px; margin-bottom: 12px; flex-wrap: wrap; }
  h2 { font-size: 19px; }
  .below { padding-block: 22px; }
  footer { margin-top: 22px; font-size: 12px; }
}
@media (max-width: 620px) {
  .examples { grid-template-columns: 1fr; }
  .example { min-height: 132px; padding: 18px 20px; }
  .example strong { margin-bottom: 12px; }
  .example img { max-width: 90px; bottom: 20%; }
  .recent { padding-inline: 14px; }
  .record { gap: 9px; }
  .next { font-size: 13px; }
}
</style>
