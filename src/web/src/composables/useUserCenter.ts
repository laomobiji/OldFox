/**
 * 用户账户中心共享数据：布局与子面板共用同一份响应式状态，首次挂载时拉取一次。
 */
import { ref } from 'vue'
import { userGet } from '../api/userHttp'
import { useUserAuthStore } from '../stores/userAuth'

const profile = ref<any>(null)
const accounts = ref<any[]>([])
const notifications = ref<any[]>([])
const sessions = ref<any[]>([])
const message = ref('')
const loading = ref(false)
let loaded = false

export function useUserCenter() {
  const auth = useUserAuthStore()

  async function refresh() {
    loading.value = true
    try {
      const [me, acc, notes, sess] = await Promise.all([
        userGet<any>('/api/v1/user/auth/me'),
        userGet<any>('/api/v1/user/trading-accounts'),
        userGet<any>('/api/v1/user/notifications'),
        userGet<any>('/api/v1/user/sessions'),
      ])
      profile.value = me
      accounts.value = Array.isArray(acc) ? acc : acc.items || acc.accounts || []
      notifications.value = Array.isArray(notes) ? notes : notes.items || notes.notifications || []
      sessions.value = Array.isArray(sess) ? sess : sess.items || sess.sessions || []
      auth.sessionId = sessions.value[0]?.id ?? null
      loaded = true
    } catch (e) {
      message.value = e instanceof Error ? e.message : String(e)
    } finally {
      loading.value = false
    }
  }

  function ensureLoaded() {
    if (loaded || loading.value) return Promise.resolve()
    if (!auth.token) auth.restoreSession()
    return refresh()
  }

  async function logout() {
    await auth.logout()
    profile.value = null
    accounts.value = []
    notifications.value = []
    sessions.value = []
    message.value = ''
    loaded = false
  }

  return {
    profile,
    accounts,
    notifications,
    sessions,
    message,
    loading,
    ensureLoaded,
    refresh,
    logout,
  }
}
