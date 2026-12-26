import { createApp } from 'vue'
import { createPinia } from 'pinia'
import router from './router'
import './styles/index.css'
import App from './App.vue'

const app = createApp(App)

app.config.errorHandler = (err, _instance, info) => {
  console.error('[AstraQuant Global Error]', err, info)
}

if (typeof window !== 'undefined') {
  window.addEventListener('unhandledrejection', (event) => {
    console.error('[AstraQuant Unhandled Rejection]', event.reason)
  })
  window.addEventListener('vite:preloadError', (event) => {
    event.preventDefault()
    try {
      const key = 'astra_chunk_reload_lock'
      const attemptsKey = 'astra_chunk_reload_attempts'
      const lastReload = parseInt(sessionStorage.getItem(key) || '0', 10)
      const attempts = parseInt(sessionStorage.getItem(attemptsKey) || '0', 10)
      const now = Date.now()
      if (now - lastReload > 3000 && attempts < 2) {
        sessionStorage.setItem(key, String(now))
        sessionStorage.setItem(attemptsKey, String(attempts + 1))
        const url = new URL(window.location.href)
        url.searchParams.set('_v', String(now))
        window.location.href = url.toString()
      }
    } catch {
      window.location.reload()
    }
  })
}

app.use(createPinia())
app.use(router)
app.mount('#app')

// 首屏骨架：路由首帧完成后再撤，双 rAF 保证骨架覆盖到真实内容已经上屏，
// 避免 mount 清空容器到异步视图加载完之间出现空白。
function dismissBootSkeleton() {
  const el = document.getElementById('boot-skeleton')
  if (!el) return
  el.classList.add('is-done')
  window.setTimeout(() => el.remove(), 260)
}

router.isReady().then(() => {
  requestAnimationFrame(() => requestAnimationFrame(dismissBootSkeleton))
})
// 兜底：路由初始化异常时也不能让骨架永久盖住页面
window.setTimeout(dismissBootSkeleton, 4000)
