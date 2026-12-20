<template>
  <div class="app-root">
    <a class="skip-link" href="#main-content">跳至主内容</a>

    <header class="app-header">
      <div class="header-inner">
        <router-link to="/" class="brand">
          <img src="/favicon.svg" width="37" height="37" alt="" />
          广州中考录取模拟系统
        </router-link>
        <nav class="primary-nav" aria-label="主导航">
          <router-link
            v-for="item in navItems"
            :key="item.path"
            :to="item.path"
            class="nav-link"
            active-class="is-active"
          >
            {{ item.label }}
          </router-link>
        </nav>
        <div class="tools">
          <router-link class="data-link" to="/data" active-class="is-active">
            <el-icon :size="17"><FolderOpened /></el-icon>
            <span>数据与计划</span>
          </router-link>
          <button class="settings" aria-label="设置" title="设置" @click="settingsOpen = true">
            <el-icon :size="20"><Setting /></el-icon>
          </button>
        </div>
      </div>
    </header>

    <main id="main-content" :class="{ 'app-main': $route.name !== 'home' }" tabindex="-1">
      <router-view />
    </main>

    <el-dialog v-model="settingsOpen" title="设置" width="min(400px, 92vw)">
      <div class="setting-row">
        <strong>数据来源</strong>
        <el-radio-group v-model="draftMode" aria-label="数据来源">
          <el-radio-button :value="true">本地演示</el-radio-button>
          <el-radio-button :value="false">后端服务</el-radio-button>
        </el-radio-group>
      </div>
      <p class="settings-copy">
        {{ draftMode ? '使用本地虚构数据。刷新页面会重置本地修改与模拟记录。' : '使用已连接的后端服务读取数据和保存运行记录。' }}
      </p>
      <template #footer>
        <el-button @click="settingsOpen = false">取消</el-button>
        <el-button type="primary" @click="applyMode">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { FolderOpened, Setting } from '@element-plus/icons-vue'
import { useAppStore } from '@/stores/app'

const appStore = useAppStore()
const router = useRouter()
const settingsOpen = ref(false)
const draftMode = ref(appStore.mockMode)
const navItems = [
  { path: '/', label: '首页' },
  { path: '/run', label: '模拟投档' },
  { path: '/results', label: '录取结果' },
  { path: '/cases', label: '志愿对照' }
]

watch(settingsOpen, (open) => {
  if (open) draftMode.value = appStore.mockMode
})

async function applyMode() {
  settingsOpen.value = false
  if (draftMode.value === appStore.mockMode) return
  // 两个数据源的运行编号可能相同，切换时离开原记录。
  if (router.currentRoute.value.query.run) await router.replace('/')
  appStore.toggleMock(draftMode.value)
}

onMounted(() => appStore.refreshRuns())
</script>

<style scoped>
.app-root { min-height: 100dvh; }
.app-header {
  position: sticky;
  top: 0;
  z-index: 50;
  background: rgba(255, 255, 255, .95);
  backdrop-filter: blur(16px);
  border-bottom: 1px solid #132f5512;
}
.header-inner {
  width: min(100% - 80px, 1240px);
  margin: auto;
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  min-height: 70px;
}
.brand, .data-link, .settings, .tools, .setting-row, .primary-nav {
  display: flex;
  align-items: center;
}
a { text-decoration: none; color: inherit; }
.brand {
  justify-self: start;
  gap: 11px;
  font-size: 18px;
  font-weight: 700;
  white-space: nowrap;
}
.primary-nav { gap: clamp(20px, 3vw, 48px); align-self: stretch; }
.nav-link {
  position: relative;
  display: grid;
  align-items: center;
  height: 100%;
  color: #435570;
  font-size: 15px;
  font-weight: 500;
}
.nav-link.is-active, .data-link.is-active, a:hover, .settings:hover { color: var(--color-accent); }
.nav-link.is-active { font-weight: 700; }
.nav-link.is-active::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 50%;
  transform: translateX(-50%);
  width: 26px;
  height: 3px;
  border-radius: 4px 4px 0 0;
  background: var(--color-accent);
}
.tools { justify-self: end; gap: 14px; color: #455a77; }
.data-link { gap: 7px; font-size: 14px; padding: 10px 0; }
.settings {
  width: 36px;
  height: 36px;
  justify-content: center;
  color: inherit;
  background: transparent;
  border: none;
  border-radius: 50%;
  cursor: pointer;
}
.settings:hover { background: var(--color-accent-soft); }
.app-main { width: min(100%, 1440px); margin: auto; padding: 24px; }
.setting-row { justify-content: space-between; }
.settings-copy { margin: 18px 0 0; line-height: 1.8; }
@media (max-width: 990px) {
  .header-inner { width: calc(100% - 40px); grid-template-columns: auto 1fr auto; gap: 22px; }
  .primary-nav { justify-content: center; }
  .brand { font-size: 16px; gap: 8px; }
  .tools { gap: 6px; }
}
@media (max-width: 800px) {
  .header-inner { grid-template-columns: 1fr auto; grid-template-rows: 52px 42px; gap: 0; width: calc(100% - 32px); }
  .primary-nav { grid-area: 2 / 1 / 3 / -1; justify-content: space-between; }
  .brand img { width: 29px; height: 29px; }
  .nav-link { font-size: 14px; }
  .data-link { font-size: 13px; gap: 4px; }
  .settings { margin-right: -6px; }
  .app-main { padding: 16px; }
}
@media (max-width: 390px) {
  .brand { font-size: 14px; gap: 5px; }
  .data-link .el-icon { display: none; }
}
</style>
