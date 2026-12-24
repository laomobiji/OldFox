import { defineStore } from 'pinia'
import { ref, shallowRef, computed } from 'vue'
import { useI18n } from '../composables/useI18n'
import { get, HttpError } from '../api/http'
import { useAuthStore } from './auth'
import type { DashboardResponse, InstrumentFactor, PositionItem, PendingOrderItem } from '../types/dashboard'

export interface TradingAccountOption {
  id: string
  name: string
  venue: string
  environment: string
  enabled: boolean
}

export interface AccountDashboardOverlay {
  account: Record<string, any>
  positions: PositionItem[]
  positions_summary: { total: number; long_count: number; short_count: number; total_upl: number; items: PositionItem[] }
  pending_orders: PendingOrderItem[]
  ai_brain_history?: any[]
  factors?: any[]
  logs?: string[]
  ai_health?: Record<string, any>
  ai_last_prompt?: string
  trades?: any[]
  trades_total?: number
  performance?: Record<string, any>
  review?: Record<string, any>
  ai_trading_memory_md?: string
  ready: boolean
  error?: string
  errors?: Record<string, string>
  fetched_at?: string
}

/** 子账户看板直连交易所，轮询间隔放宽，避免触发私有接口频率限制 */
const ACCOUNT_OVERLAY_MIN_INTERVAL_MS = 8000
/** 账户列表瞬态失败后的重试退避（初始间隔，逐次翻倍，封顶上限） */
const ACCOUNT_LIST_RETRY_BASE_MS = 2000
const ACCOUNT_LIST_RETRY_MAX_MS = 30000

export const useDashboardStore = defineStore('dashboard', () => {
  const { t } = useI18n()
  const activeTab = ref<'trading' | 'factors' | 'news' | 'lab' | 'history'>('trading')
  // 性能优化：大型 ~380KB 接口数据整包替换，改用 shallowRef 避免深层递归生成数千个 Proxy 实例，大幅削减 CPU 与 GC 压力
  const data = shallowRef<DashboardResponse | null>(null)
  const loading = ref<boolean>(false)
  const isRefreshing = ref<boolean>(false)
  const error = ref<string | null>(null)
  // 主账户看板仅管理员可见：未登录/会话失效时由 DataGate 展示登录引导而非真实数据
  const authRequired = ref<boolean>(false)
  const lastUpdated = ref<Date | null>(null)
  const isConnected = ref<boolean>(true)
  const pollingTimer = ref<any>(null)
  const showAboutModal = ref<boolean>(false)

  // —— 实盘看板多账户视图：主账户走 /api/all，子账户走按账户 dashboard 片段 ——
  const accounts = ref<TradingAccountOption[]>([])
  const accountsLoaded = ref<boolean>(false)
  const selectedAccountId = ref<string>('')
  const accountOverlay = shallowRef<AccountDashboardOverlay | null>(null)
  const accountOverlayLoading = ref<boolean>(false)
  const accountOverlayError = ref<string | null>(null)
  let _overlaySeq = 0
  let _overlayInflight = false
  let _overlayLastAt = 0
  let _accountsInflight = false
  let _accountsRetryTimer: ReturnType<typeof setTimeout> | null = null
  let _accountsRetryCount = 0

  // Getters
  const isSubAccountView = computed<boolean>(() => selectedAccountId.value !== '')
  const selectedAccount = computed<TradingAccountOption | null>(
    () => accounts.value.find((a) => a.id === selectedAccountId.value) || null,
  )
  const account = computed(() => {
    if (isSubAccountView.value) return accountOverlay.value?.account || null
    return data.value?.account || null
  })
  const positions = computed<PositionItem[]>(() => {
    if (isSubAccountView.value) return accountOverlay.value?.positions || []
    return data.value?.positions_summary?.items || []
  })
  const pendingOrders = computed<PendingOrderItem[]>(() => {
    if (isSubAccountView.value) return accountOverlay.value?.pending_orders || []
    return data.value?.pending_orders || []
  })
  // 子账户没有今日已实现统计（/api/all 只聚合主账户），空对象让 UI 显示 -- 而非 0
  const todayStats = computed<Record<string, any>>(() => {
    if (isSubAccountView.value) return {}
    return (data.value as any)?.today_stats || {}
  })
  const accountContextError = computed<string | null>(() => {
    if (!isSubAccountView.value) return null
    if (accountOverlayError.value) return accountOverlayError.value
    const errs = accountOverlay.value?.errors || {}
    const msgs = Object.values(errs).filter((x) => !!x)
    return msgs.length ? msgs.join('; ') : null
  })
  const accountContextLoading = computed<boolean>(
    () => isSubAccountView.value && (accountOverlayLoading.value || (!accountOverlay.value && !accountOverlayError.value)),
  )
  const factors = computed<InstrumentFactor[]>(() => {
    const rawFactors = (isSubAccountView.value ? accountOverlay.value?.factors : data.value?.factors) || []
    const libInstruments: any[] = (data.value as any)?.factor_library?.instruments || (data.value as any)?.factor_library_snapshot?.instruments || []
    const libMap = new Map<string, any>()
    for (const li of libInstruments) {
      if (li?.instId) libMap.set(li.instId, li)
    }
    return rawFactors.map((f: any) => {
      const lib = libMap.get(f.instId) || {}
      const tm = lib.trend_momentum || {}
      const flow = lib.volume_money_flow || {}
      const micro = lib.microstructure || {}
      const vp = lib.volume_profile || {}
      const vol = lib.volatility_channel || {}
      const sm = lib.smart_money_derivatives || f.smart_money || {}
      const trend = lib.trend_momentum || {}
      return {
        ...f,
        adx_1h: f.adx_1h ?? trend.adx_1h,
        atr_1h: f.atr_1h ?? vol.atr_1h,
        atr_14: f.atr_14 ?? vol.atr_14,
        atr_pct: f.atr_pct ?? vol.atr_pct ?? vol.atr_1h_pct,
        volatility_regime: vol.volatility_regime,
        momentum: {
          macd_hist_1h: tm.macd_hist ?? null,
          macd_accel_1h: tm.macd_accel ?? null,
          // 归一化（占现价 %）：跨标的可比，见 types/dashboard.ts 注释
          macd_hist_pct_1h: tm.macd_hist_pct ?? null,
          macd_accel_pct_1h: tm.macd_accel_pct ?? null,
          macd_momentum_state: tm.macd_momentum_state ?? '--',
          macd_divergence: tm.macd_divergence ?? '--',
          rsi_1h: tm.rsi_1h ?? f.rsi_1h,
          rsi_15m: tm.rsi_15m ?? f.rsi_15m,
          rsi_zone: tm.rsi_zone ?? '--',
        },
        orderflow: {
          cvd_5m_usd: flow.cvd_5m_usd ?? null,
          cvd_1h_usd: flow.cvd_1h_usd ?? null,
          taker_buy_sell_ratio: flow.taker_buy_sell_ratio ?? null,
          cvd_divergence: flow.cvd_divergence ?? '--',
        },
        microstructure: {
          obi_pct: micro.obi_pct ?? null,
          depth_bias: micro.depth_bias ?? f.depth_bias ?? '--',
          bid_ask_depth_ratio: micro.bid_ask_depth_ratio ?? null,
          spread_bps: micro.spread_bps ?? null,
        },
        value_area: {
          vwap_24h: vp.vwap_24h ?? null,
          vwap_bias_pct: vp.vwap_bias_pct ?? tm.vwap_bias_pct ?? null,
          vah: vp.vah ?? null,
          val: vp.val ?? null,
          vpvr_poc: vp.vpvr_poc ?? null,
          value_area_position: vp.value_area_position ?? '--',
          vwap_extreme_band: vp.vwap_extreme_band ?? '--',
        },
        derivatives: {
          funding_rate_pct: sm.funding_rate_pct ?? null,
          next_funding_rate_pct: sm.next_funding_rate_pct ?? null,
          funding_crowding: sm.funding_crowding ?? '--',
          oi_chg_1h_pct: sm.oi_chg_1h_pct ?? null,
          oi_price_quadrant: sm.oi_price_quadrant ?? '--',
          elite_divergence: sm.elite_divergence ?? '--',
          liquidation_bias: sm.liquidation_bias ?? '--',
          basis_annualized_pct: sm.basis_annualized_pct ?? null,
        },
        smart_money: {
          weighted_long_pct: sm.weighted_long_pct ?? f.smart_money?.weighted_long_pct,
          net_flow_usdt: sm.smart_money_flow_usd ?? f.smart_money?.net_flow_usdt,
          top_win_rate: sm.top_win_rate,
        },
        decision: f.decision || {
          action: f.action,
          confidence: f.confidence,
          leverage: f.leverage,
          margin_usdt: f.margin_usdt,
          entry_price: f.entry_price,
          take_profit_price: f.take_profit_price,
          stop_loss_price: f.stop_loss_price,
          risk_reward_ratio: f.risk_reward_ratio || f.rr_ratio,
          summary_reason: f.decision?.summary_reason || f.reason,
          // 旧载荷缺字段时默认 model / false，避免误报成风控拦截
          decision_source: f.decision?.decision_source ?? f.decision_source ?? 'model',
          gate_blocked: f.decision?.gate_blocked ?? f.gate_blocked ?? false,
          gate_reason: f.decision?.gate_reason ?? f.gate_reason ?? '',
          model_reason: f.decision?.model_reason ?? f.model_reason ?? '',
        },
      }
    })
  })
  const macroAssessment = computed(() => data.value?.macro_assessment || t('common.dashboardScanning'))
  // 不再伪造默认模型名：数据缺失时返回空对象，由视图显式呈现「未配置」，避免界面谎报正在使用的模型。
  const llmRuntime = computed(() => data.value?.llm_runtime || {})
  /** AI 裁决历史：子账户读自己的数据，避免展示主账户裁决 */
  const aiBrainHistory = computed<any[]>(() => {
    if (isSubAccountView.value) return accountOverlay.value?.ai_brain_history || []
    return data.value?.ai_brain_history || []
  })
  const aiHealth = computed<Record<string, any>>(() => {
    if (isSubAccountView.value) return accountOverlay.value?.ai_health || {}
    return (data.value as any)?.ai_health || {}
  })
  const aiLastPrompt = computed<string>(() => {
    if (isSubAccountView.value) return accountOverlay.value?.ai_last_prompt || ''
    return data.value?.ai_last_prompt || ''
  })
  const aiPromptTimestamp = computed<string>(() => {
    if (isSubAccountView.value) return accountOverlay.value?.fetched_at || ''
    return data.value?.timestamp || ''
  })
  // 巡检日志倒序展示：最新在前（后端按时间正序 tail，此处仅显示层反转）；子账户读自己的日志
  const logs = computed(() => {
    const raw = isSubAccountView.value ? accountOverlay.value?.logs || [] : data.value?.logs || []
    return [...raw].reverse()
  })
  /** 交易台账：子账户读该账户自己的台账，主账户读 /api/all */
  const trades = computed<any[]>(() => {
    if (isSubAccountView.value) return accountOverlay.value?.trades || []
    return (data.value as any)?.trades || []
  })
  const performance = computed<Record<string, any>>(() => {
    if (isSubAccountView.value) return accountOverlay.value?.performance || {}
    return (data.value as any)?.performance || {}
  })
  /** 自进化复盘与心法记忆：子账户读自己的账户目录产物 */
  const review = computed<Record<string, any>>(() => {
    if (isSubAccountView.value) return accountOverlay.value?.review || {}
    return (data.value as any)?.review || {}
  })
  const aiTradingMemoryMd = computed<string>(() => {
    if (isSubAccountView.value) return accountOverlay.value?.ai_trading_memory_md || ''
    return (data.value as any)?.ai_trading_memory_md || ''
  })
  const isStale = computed(() => data.value?.is_stale ?? false)

  // Actions: in-flight 互斥 + 递增 seq 防慢响应乱序覆盖，页面隐藏时暂停轮询
  let _inflight = false
  let _seq = 0
  let _lastAppliedSeq = 0
  async function fetchDashboard(silent = false) {
    const auth = useAuthStore()
    if (!auth.token) auth.restoreSession()
    if (!auth.token) {
      // 未登录管理员：不请求也不保留主账户数据，交给 DataGate 显示登录引导
      data.value = null
      lastUpdated.value = null
      authRequired.value = true
      error.value = null
      isConnected.value = false
      loading.value = false
      isRefreshing.value = false
      return
    }
    if (_inflight && silent) return
    _inflight = true
    const mySeq = ++_seq
    if (!silent) {
      isRefreshing.value = true
    }
    try {
      const resp = await fetch(`/api/all?_t=${Date.now()}`, {
        headers: {
          'Accept-Encoding': 'gzip, deflate, br',
          'X-Astra-Session': auth.token,
        },
      })
      if (resp.status === 401 || resp.status === 403) {
        auth.logout()
        data.value = null
        lastUpdated.value = null
        authRequired.value = true
        error.value = null
        isConnected.value = false
        if (selectedAccountId.value) selectAccount('')
        return
      }
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}: ${resp.statusText}`)
      }
      const json: DashboardResponse = await resp.json()
      if (mySeq < _lastAppliedSeq) return   // 陈旧响应：已被更新的发起覆盖，禁落盘
      _lastAppliedSeq = mySeq
      data.value = json
      authRequired.value = false
      lastUpdated.value = new Date()
      isConnected.value = true
      error.value = null
      if (selectedAccountId.value) void fetchAccountOverlay(false)
    } catch (err: any) {
      if (mySeq < _lastAppliedSeq) return
      console.error('[DashboardStore] fetch failed:', err)
      error.value = err.message || t('common.dashboardLoadFailed')
      isConnected.value = false
    } finally {
      _inflight = false
      loading.value = false
      if (!silent) {
        setTimeout(() => {
          isRefreshing.value = false
        }, 300)
      }
    }
  }

  function startPolling(intervalMs = 3000) {
    stopPolling()
    fetchDashboard(false)
    pollingTimer.value = setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return   // 后台页不烧流量，回前台见 _onVis
      fetchDashboard(true)
    }, intervalMs)
    if (typeof document !== 'undefined') {
      document.removeEventListener('visibilitychange', _onVis)
      document.addEventListener('visibilitychange', _onVis)
    }
  }
  function _onVis() {
    if (!document.hidden && pollingTimer.value) fetchDashboard(true)   // 回前台立即补一轮
  }

  function stopPolling() {
    if (pollingTimer.value) {
      clearInterval(pollingTimer.value)
      pollingTimer.value = null
    }
    if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', _onVis)
  }

  function _clearAccountsRetry() {
    if (_accountsRetryTimer) {
      clearTimeout(_accountsRetryTimer)
      _accountsRetryTimer = null
    }
  }

  function _scheduleAccountsRetry() {
    _clearAccountsRetry()
    const delay = Math.min(ACCOUNT_LIST_RETRY_BASE_MS * 2 ** _accountsRetryCount, ACCOUNT_LIST_RETRY_MAX_MS)
    _accountsRetryCount += 1
    _accountsRetryTimer = setTimeout(() => {
      _accountsRetryTimer = null
      void loadAccounts()
    }, delay)
  }

  /** 读取可切换的子账户列表；未登录 / 无权限时静默隐藏切换器，不影响主看板 */
  async function loadAccounts() {
    if (_accountsInflight) return
    _accountsInflight = true
    _clearAccountsRetry()
    const auth = useAuthStore()
    // 前台看板路由是公开路由，路由守卫不会恢复管理员会话；直接打开/刷新页面时需自行恢复，否则请求不带会话头必然 401
    if (!auth.token) auth.restoreSession()
    let ok = false
    let retryable = false
    try {
      const resp = await get<{ accounts: TradingAccountOption[] }>('/api/v1/admin/trading-accounts')
      accounts.value = Array.isArray(resp?.accounts) ? resp.accounts : []
      _accountsRetryCount = 0
      ok = true
    } catch (err) {
      // 网络抖动 / 服务重启等瞬态失败不得清空已加载的账户列表，否则切换器会消失
      const status = err instanceof HttpError ? err.status : 0
      retryable = !!auth.token && (status === 0 || status === 429 || status >= 500)
    } finally {
      _accountsInflight = false
      accountsLoaded.value = true
    }
    if (ok) {
      if (selectedAccountId.value && !accounts.value.some((a) => a.id === selectedAccountId.value)) {
        // 原选中的账户已被删除 / 不再可见：回退主账户
        selectAccount('')
      }
    } else if (retryable) {
      _scheduleAccountsRetry()
    }
  }

  /** 拉取所选子账户的看板片段（资金、规范化持仓、挂单） */
  async function fetchAccountOverlay(force = false) {
    const accountId = selectedAccountId.value
    if (!accountId) return
    if (!force && _overlayInflight) return
    if (!force && _overlayLastAt && Date.now() - _overlayLastAt < ACCOUNT_OVERLAY_MIN_INTERVAL_MS) return
    const seq = ++_overlaySeq
    _overlayInflight = true
    accountOverlayLoading.value = true
    try {
      const resp = await get<AccountDashboardOverlay>(
        `/api/v1/admin/trading-accounts/${encodeURIComponent(accountId)}/dashboard`,
      )
      if (seq !== _overlaySeq || accountId !== selectedAccountId.value) return
      _overlayLastAt = Date.now()
      accountOverlay.value = resp
      if (resp?.ready === false) {
        accountOverlayError.value = resp.error || t('dash.matrix.accountView.notReady')
      } else {
        accountOverlayError.value = null
      }
    } catch (err: any) {
      if (seq !== _overlaySeq || accountId !== selectedAccountId.value) return
      accountOverlayError.value = err?.message || t('dash.matrix.accountView.loadFailed')
    } finally {
      if (seq === _overlaySeq) {
        _overlayInflight = false
        accountOverlayLoading.value = false
      }
    }
  }

  /** 切换看板查看的账户；空字符串表示主账户（/api/all） */
  function selectAccount(id: string) {
    const next = id || ''
    if (next === selectedAccountId.value) return
    selectedAccountId.value = next
    accountOverlay.value = null
    accountOverlayError.value = null
    accountOverlayLoading.value = false
    _overlaySeq++
    _overlayInflight = false
    _overlayLastAt = 0
    if (next) void fetchAccountOverlay(true)
  }

  return {
    activeTab,
    data,
    loading,
    isRefreshing,
    error,
    authRequired,
    lastUpdated,
    isConnected,
    accounts,
    accountsLoaded,
    selectedAccountId,
    selectedAccount,
    accountOverlay,
    isSubAccountView,
    accountContextError,
    accountContextLoading,
    account,
    positions,
    pendingOrders,
    todayStats,
    factors,
    macroAssessment,
    llmRuntime,
    aiBrainHistory,
    aiHealth,
    aiLastPrompt,
    aiPromptTimestamp,
    logs,
    trades,
    performance,
    review,
    aiTradingMemoryMd,
    isStale,
    showAboutModal,
    fetchDashboard,
    startPolling,
    stopPolling,
    loadAccounts,
    fetchAccountOverlay,
    selectAccount,
  }
})
