import { onBeforeUnmount, onMounted, ref } from 'vue'
import { get } from '../../api/http'
import { useAuthStore } from '../../stores/auth'

/** 子账户余额摘要（后端 account_balance_summary；读不到时为空字典 → null，不填 0） */
export interface SubAccountRow {
  id: string
  name: string
  venue: string
  environment: string
  enabled: boolean
  autoTrading: boolean
  totalEq: number | null
  availEq: number | null
  upl: number | null
}

export type SubAccountsStatus = 'idle' | 'loading' | 'ready' | 'guest' | 'error'

const POLL_MS = 20000

function num(v: unknown): number | null {
  if (v === null || v === undefined || v === '') return null
  const x = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(x) ? x : null
}

/**
 * 读取管理员名下的全部交易子账户（含余额）。
 * 列表接口带 include_balance=true，后端对交易所余额读做了 15s TTL 缓存，
 * 前端 20s 轮询一次即可；未登录管理员时 status='guest'，只展示主账户。
 */
export function useSubAccounts() {
  const auth = useAuthStore()
  const rows = ref<SubAccountRow[]>([])
  const status = ref<SubAccountsStatus>('idle')
  const error = ref<string | null>(null)
  let timer: ReturnType<typeof setInterval> | null = null
  let inflight = false

  async function load() {
    if (inflight) return
    if (!auth.token) auth.restoreSession()
    if (!auth.token) {
      status.value = 'guest'
      rows.value = []
      return
    }
    inflight = true
    if (!rows.value.length) status.value = 'loading'
    try {
      const resp = await get<{ accounts: any[] }>('/api/v1/admin/trading-accounts?include_balance=true')
      const list = Array.isArray(resp?.accounts) ? resp.accounts : []
      rows.value = list.map((a) => {
        const bal = (a && typeof a.balance === 'object' && a.balance) || {}
        return {
          id: String(a?.id || ''),
          name: String(a?.name || a?.id || ''),
          venue: String(a?.venue || ''),
          environment: String(a?.environment || '').toLowerCase(),
          enabled: a?.enabled !== false,
          autoTrading: a?.auto_trading !== false,
          totalEq: num(bal.total_eq),
          availEq: num(bal.avail_eq),
          upl: num(bal.upl),
        }
      })
      status.value = 'ready'
      error.value = null
    } catch (err: any) {
      status.value = err?.status === 401 ? 'guest' : 'error'
      error.value = err?.message || 'request failed'
    } finally {
      inflight = false
    }
  }

  onMounted(() => {
    void load()
    timer = setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return
      void load()
    }, POLL_MS)
  })

  onBeforeUnmount(() => {
    if (timer) clearInterval(timer)
    timer = null
  })

  return { rows, status, error, reload: load }
}