import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'home',
    component: () => import('@/views/HomeView.vue'),
    meta: { title: '首页' }
  },
  {
    path: '/data',
    name: 'data',
    component: () => import('@/views/DataManageView.vue'),
    meta: { title: '数据与计划管理' }
  },
  {
    path: '/run',
    name: 'run',
    component: () => import('@/views/RunConsoleView.vue'),
    meta: { title: '模拟投档' }
  },
  {
    path: '/results',
    name: 'results',
    component: () => import('@/views/ResultsBoardView.vue'),
    meta: { title: '录取结果' }
  },
  {
    path: '/cases',
    name: 'cases',
    component: () => import('@/views/CasesCompareView.vue'),
    meta: { title: '志愿对照' }
  },
  { path: '/:pathMatch(.*)*', redirect: '/' }
]

export default createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior(to, from, savedPosition) {
    if (savedPosition) return savedPosition
    if (to.path !== from.path) return { top: 0 }
  }
})
