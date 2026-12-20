import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import {
  CircleCheck,
  CircleCloseFilled,
  Clock,
  DataAnalysis,
  Document,
  Download,
  Grid,
  MagicStick,
  Operation,
  Plus,
  Refresh,
  Search,
  SuccessFilled,
  Switch,
  Upload,
  VideoPlay
} from '@element-plus/icons-vue'

import App from './App.vue'
import router from './router'
import './styles/main.css'

const app = createApp(App)

const icons = {
  CircleCheck,
  CircleCloseFilled,
  Clock,
  DataAnalysis,
  Document,
  Download,
  Grid,
  MagicStick,
  Operation,
  Plus,
  Refresh,
  Search,
  SuccessFilled,
  Switch,
  Upload,
  VideoPlay
}

for (const [key, component] of Object.entries(icons)) {
  app.component(key, component)
}

router.afterEach((to) => {
  document.title = to.meta?.title
    ? `${to.meta.title} · 广州中考公办高中录取模拟系统`
    : '广州中考公办高中录取模拟系统'
})

app.use(createPinia())
app.use(router)
app.use(ElementPlus, { locale: zhCn })
app.mount('#app')
