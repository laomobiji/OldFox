import { computed, type ComputedRef } from 'vue'
import { useDashboardStore } from '../../stores/dashboard'

/** /api/all 里数值字段可能是 number / 字符串 / null —— 统一成 number | null，缺失就是 null，不造 0 */
function num(v: unknown): number | null {
  if (v === null || v === undefined || v === '') return null
  const x = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(x) ? x : null
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, v))
}

export type LinkState = 'locked' | 'degraded' | 'stale' | 'offline'
export type ActionKind = 'long' | 'short' | 'wait'
/** 狐狸动作态：偏多 / 偏空 / 观望 / 风控拦截 */
export type FoxAction = 'long' | 'short' | 'wait' | 'blocked'

export interface SignalRow {
  instId: string
  name: string
  action: string
  kind: ActionKind
  confidence: number | null
  chg24h: number | null
  regime: string
  gateBlocked: boolean
}

export interface PositionRow {
  instId: string
  side: 'long' | 'short'
  lever: number | null
  upl: number | null
  roiPct: number | null
  notional: number | null
  protected: boolean
  coverage: number | null
  tag: string
}

export interface BootCheck {
  key: 'api' | 'feed' | 'council' | 'account' | 'protection' | 'grid'
  ok: boolean
  pending: boolean
  value: string
  detail: string
}

function actionKindOf(action: unknown): ActionKind {
  const s = String(action ?? '').toUpperCase()
  if (s.includes('BUY') || s.includes('LONG')) return 'long'
  if (s.includes('SELL') || s.includes('SHORT')) return 'short'
  return 'wait'
}

export interface CockpitData {
  hasData: ComputedRef<boolean>
  loading: ComputedRef<boolean>
  error: ComputedRef<string | null>
  isConnected: ComputedRef<boolean>
  lastUpdated: ComputedRef<Date | null>
  // 账户
  equity: ComputedRef<number | null>
  availEq: ComputedRef<number | null>
  marginPct: ComputedRef<number | null>
  upl: ComputedRef<number | null>
  roiPct: ComputedRef<number | null>
  // 主账户读数（始终取 /api/all，不随子账户切换变化）
  mainEquity: ComputedRef<number | null>
  mainUpl: ComputedRef<number | null>
  mainEnvironment: ComputedRef<string>
  // 中央权益轨迹（近 N 笔已平仓累计，末端锚定当前实时总权益）
  equitySeries: ComputedRef<number[]>
  equityDelta: ComputedRef<number | null>
  closedTradeCount: ComputedRef<number>
  // 狐狸动作态
  foxAction: ComputedRef<FoxAction>
  todayNet: ComputedRef<number | null>
  todayPnl: ComputedRef<number | null>
  winTrades: ComputedRef<number | null>
  lossTrades: ComputedRef<number | null>
  winRate: ComputedRef<number | null>
  environment: ComputedRef<string>
  // 持仓 / 因子
  positions: ComputedRef<PositionRow[]>
  longCount: ComputedRef<number>
  shortCount: ComputedRef<number>
  maxPositions: ComputedRef<number | null>
  protectedCount: ComputedRef<number>
  signals: ComputedRef<SignalRow[]>
  factorCount: ComputedRef<number>
  bullCount: ComputedRef<number>
  bearCount: ComputedRef<number>
  chopCount: ComputedRef<number>
  dominantRegime: ComputedRef<string>
  longDecisions: ComputedRef<number>
  shortDecisions: ComputedRef<number>
  waitDecisions: ComputedRef<number>
  // 健康度
  linkState: ComputedRef<LinkState>
  coherence: ComputedRef<number | null>
  cacheAgeSec: ComputedRef<number | null>
  dataStatus: ComputedRef<string>
  dataErrors: ComputedRef<string[]>
  cycleMinutes: ComputedRef<number | null>
  decisionAgeSec: ComputedRef<number | null>
  councilAdvisorsOk: ComputedRef<number | null>
  councilAdvisorsTotal: ComputedRef<number | null>
  cycleId: ComputedRef<string>
  lastCycleTime: ComputedRef<string>
  cycleTimeLabel: ComputedRef<string>
  macro: ComputedRef<string>
  llmModel: ComputedRef<string>
  logs: ComputedRef<string[]>
  // 核心动效参数
  energy: ComputedRef<number>
  pulseKey: ComputedRef<number>
  bootChecks: ComputedRef<BootCheck[]>
  refresh: () => void
}

export function useCockpitData(): CockpitData {
  const store = useDashboardStore()

  const raw = computed<Record<string, any> | null>(() => (store.data as Record<string, any> | null) ?? null)
  const hasData = computed(() => raw.value !== null)
  const loading = computed(() => store.loading)
  const error = computed(() => store.error)
  const isConnected = computed(() => store.isConnected)
  const lastUpdated = computed(() => store.lastUpdated)

  const acct = computed<Record<string, any>>(() => store.account || {})

  const equity = computed(() => num(acct.value.total_eq))
  const availEq = computed(() => num(acct.value.avail_eq))
  const marginPct = computed(() => {
    const v = num(acct.value.margin_usage_pct)
    return v === null ? null : clamp(v, 0, 100)
  })
  const upl = computed(() => num(acct.value.upl ?? acct.value.pos_upl_total))
  const roiPct = computed(() => num(acct.value.cum_roi_pct))

  // 账户条「主账户」卡片的读数：始终取 /api/all 的主账户段，不随子账户切换而变
  const mainAccount = computed<Record<string, any>>(() => {
    const a = raw.value?.account
    return a && typeof a === 'object' ? a : {}
  })
  const mainEquity = computed(() => num(mainAccount.value.total_eq))
  const mainUpl = computed(() => num(mainAccount.value.upl ?? mainAccount.value.pos_upl_total))
  const mainEnvironment = computed(() =>
    String(mainAccount.value.environment ?? raw.value?.environment ?? '').toLowerCase(),
  )

  const today = computed<Record<string, any>>(() => store.todayStats || {})
  const todayNet = computed(() => num(today.value.net_realized))
  const todayPnl = computed(() => num(today.value.total_pnl ?? today.value.total_pnl))
  const winTrades = computed(() => num(today.value.win_trades))
  const lossTrades = computed(() => num(today.value.loss_trades))
  const winRate = computed(() => num(today.value.win_rate))

  const environment = computed(() => {
    // 子账户视图下 overlay 的 account 段不一定带 environment，优先取所选账户自身的环境
    const sel = store.selectedAccount as { environment?: string } | null
    const env = sel?.environment ?? acct.value.environment ?? raw.value?.environment ?? ''
    return String(env || '').toLowerCase()
  })

  const positions = computed<PositionRow[]>(() =>
    (store.positions || []).map((p) => {
      const side: 'long' | 'short' =
        p.side === 'short' || p.posSide === 'short' ? 'short' : 'long'
      const cov = num(p.protectionCoveragePct)
      const prot = String(p.protectionStatus || '').toLowerCase()
      return {
        instId: String(p.instId || ''),
        side,
        lever: num(p.lever),
        upl: num(p.upl),
        roiPct: num(p.roi_pct),
        notional: num(p.notional_usdt),
        protected: prot === 'fully_protected' || (cov !== null && cov >= 100),
        coverage: cov,
        tag: String(p.strategyTag || ''),
      }
    }),
  )

  const ps = computed<Record<string, any>>(() => raw.value?.positions_summary || {})
  const longCount = computed(() => num(ps.value.long_count) ?? positions.value.filter((p) => p.side === 'long').length)
  const shortCount = computed(() => num(ps.value.short_count) ?? positions.value.filter((p) => p.side === 'short').length)
  const maxPositions = computed(() => num(ps.value.max_positions ?? ps.value.max))
  const protectedCount = computed(() => positions.value.filter((p) => p.protected).length)

  const factorList = computed(() => store.factors || [])

  const signals = computed<SignalRow[]>(() => {
    const rows = factorList.value.map((f) => ({
      instId: String(f.instId || ''),
      name: String(f.name || f.instId || ''),
      action: String(f.action || 'WAIT'),
      kind: actionKindOf(f.action),
      confidence: num(f.confidence),
      chg24h: num(f.chg24h ?? (f as any).change24h),
      regime: String(f.market_regime || '--'),
      gateBlocked: !!f.gate_blocked,
    }))
    const rank = (r: SignalRow) => (r.kind === 'wait' ? 0 : 1)
    return rows
      .sort((a, b) => rank(b) - rank(a) || (b.confidence ?? -1) - (a.confidence ?? -1))
      .slice(0, 10)
  })

  const factorCount = computed(() => factorList.value.length)

  const regimeCounts = computed(() => {
    let bull = 0
    let bear = 0
    let chop = 0
    for (const f of factorList.value) {
      const r = String(f.market_regime || '').toUpperCase()
      if (r.includes('BULL')) bull += 1
      else if (r.includes('BEAR')) bear += 1
      else chop += 1
    }
    return { bull, bear, chop }
  })
  const bullCount = computed(() => regimeCounts.value.bull)
  const bearCount = computed(() => regimeCounts.value.bear)
  const chopCount = computed(() => regimeCounts.value.chop)

  const dominantRegime = computed(() => {
    const c = regimeCounts.value
    if (!factorCount.value) return '--'
    const max = Math.max(c.bull, c.bear, c.chop)
    if (c.bull === max && c.bull > 0) return 'BULL_TREND'
    if (c.bear === max && c.bear > 0) return 'BEAR_TREND'
    return 'CHOP'
  })

  const decisions = computed(() => {
    let l = 0
    let s = 0
    let w = 0
    for (const f of factorList.value) {
      const k = actionKindOf(f.action)
      if (k === 'long') l += 1
      else if (k === 'short') s += 1
      else w += 1
    }
    return { l, s, w }
  })
  const longDecisions = computed(() => decisions.value.l)
  const shortDecisions = computed(() => decisions.value.s)
  const waitDecisions = computed(() => decisions.value.w)

  // ---------- 中央权益轨迹 ----------
  // 数据源：当前视图的成交列表（主账户 /api/all.trades，子账户 overlay.trades）里已平仓单的 net_pnl，
  // 按平仓时间升序累加，再以「当前实时总权益」为末端锚点反推每个点的权益，最后补一个实时点。
  const CURVE_MAX_POINTS = 40
  const equitySeries = computed<number[]>(() => {
    const list = Array.isArray(store.trades) ? (store.trades as any[]) : []
    const closed = list
      .filter((tr) => {
        const st = String(tr?.status ?? '').trim().toLowerCase()
        return st === 'closed' || st === 'completed' || st === '已平仓'
      })
      .sort((a, b) => String(a?.close_time ?? '').localeCompare(String(b?.close_time ?? '')))
      .slice(-CURVE_MAX_POINTS)
    if (!closed.length) return []
    const eqNow = equity.value
    if (eqNow === null) return []
    let cum = 0
    const cums: number[] = []
    for (const tr of closed) {
      cum += num(tr?.net_pnl ?? tr?.pnl) ?? 0
      cums.push(cum)
    }
    const values = cums.map((c) => eqNow - (cum - c))
    values.push(eqNow) // 实时点：每轮轮询直接取当前总权益
    return values
  })
  const closedTradeCount = computed(() => Math.max(0, equitySeries.value.length - 1))
  const equityDelta = computed<number | null>(() => {
    const s = equitySeries.value
    if (s.length < 2) return null
    return s[s.length - 1] - s[0]
  })

  // ---------- 狐狸动作态：决策方向优先，其次持仓偏向，都没方向时才看风控拦截 ----------
  const foxAction = computed<FoxAction>(() => {
    const l = longDecisions.value
    const s = shortDecisions.value
    if (l > s) return 'long'
    if (s > l) return 'short'
    if (l === 0 && s === 0) {
      const posLong = positions.value.filter((p) => p.side === 'long').length
      const posShort = positions.value.filter((p) => p.side === 'short').length
      if (posLong > posShort) return 'long'
      if (posShort > posLong) return 'short'
    }
    const blockedCount = factorList.value.filter((f) => !!(f as any).gate_blocked).length
    return blockedCount > 0 ? 'blocked' : 'wait'
  })

  const dataHealth = computed<Record<string, any>>(() => raw.value?.data_health || {})
  // 主账户读 /api/all 的 ai_health；子账户读该账户 overlay 的 ai_health（store 已按视图切换）
  const aiHealth = computed<Record<string, any>>(() => (store.aiHealth as Record<string, any>) || {})
  const council = computed<Record<string, any>>(() => aiHealth.value.last_council_status || {})

  const cacheAgeSec = computed(() => num(dataHealth.value.cache_age_seconds))
  const dataStatus = computed(() => String(dataHealth.value.status || '--'))
  const dataErrors = computed<string[]>(() =>
    Array.isArray(dataHealth.value.errors) ? dataHealth.value.errors.map((x: any) => String(x)) : [],
  )
  const cycleMinutes = computed(() => num(dataHealth.value.cycle_minutes))
  const decisionAgeSec = computed(() => num(aiHealth.value.decision_age_seconds))
  const councilAdvisorsOk = computed(() => num(council.value.advisors_ok))
  const councilAdvisorsTotal = computed(() => num(council.value.advisors_total))

  const history = computed<any[]>(() => store.aiBrainHistory || [])
  const latestCycle = computed<Record<string, any>>(() => history.value[0] || {})
  const cycleId = computed(() => String(latestCycle.value.cycle_id || aiHealth.value.last_cycle_time || '--'))
  const lastCycleTime = computed(() => String(latestCycle.value.time || aiHealth.value.last_cycle_time || '--'))
  const cycleTimeLabel = computed(() => {
    const t = lastCycleTime.value
    const m = /(\d{2}:\d{2}:\d{2})/.exec(t)
    return m ? m[1] : t
  })
  const macro = computed(() => String(latestCycle.value.macro_assessment || ''))
  const llmModel = computed(() => String((store.llmRuntime as any)?.model || '--'))
  const logs = computed<string[]>(() => {
    const arr = store.logs || []
    return arr.slice(-4).map((x: any) => String(x))
  })

  const isStale = computed(() => !!raw.value?.is_stale)

  const linkState = computed<LinkState>(() => {
    if (!hasData.value || !isConnected.value) return 'offline'
    if (isStale.value) return 'stale'
    const st = dataStatus.value.toUpperCase()
    if (st.includes('PARTIAL') || st.includes('DEGRAD')) return 'degraded'
    if (st === 'OK' || st === 'HEALTHY' || st === 'FULL') return 'locked'
    return dataErrors.value.length > 0 ? 'degraded' : 'locked'
  })

  /**
   * 链路一致度：由真实健康字段推导（不是后端原生字段，前端标注为推导值）。
   * cache_age 越新越高；is_stale / 断连 / 数据错误逐项扣分。
   */
  const coherence = computed<number | null>(() => {
    if (!hasData.value) return null
    const age = cacheAgeSec.value ?? 0
    let score = 100
    if (age > 300) score -= 24
    else if (age > 60) score -= 10
    else if (age > 15) score -= 3
    score -= Math.min(18, dataErrors.value.length * 6)
    if (isStale.value) score -= 30
    if (!isConnected.value) score -= 40
    const cycle = cycleMinutes.value
    const dAge = decisionAgeSec.value
    if (cycle && dAge !== null && dAge > cycle * 60 * 1.5) score -= 8
    return Math.round(clamp(score, 0, 100) * 10) / 10
  })

  /** 核心辉光强度：保证金占用率决定（0..1），无数据时 0.25 底光 */
  const energy = computed(() => {
    const m = marginPct.value
    if (m === null) return 0.25
    return clamp(0.25 + (m / 100) * 0.75, 0.25, 1)
  })

  /** 每次成功轮询后递增，核心据此触发一次数据脉冲 */
  const pulseKey = computed(() => {
    const lu = lastUpdated.value
    return lu ? lu.getTime() : 0
  })

  function fmtSec(sec: number | null): string {
    if (sec === null) return '--'
    const s = Math.max(0, Math.round(sec))
    if (s < 60) return `${s}s`
    const m = Math.floor(s / 60)
    if (m < 60) return `${m}m${String(s % 60).padStart(2, '0')}s`
    const h = Math.floor(m / 60)
    return `${h}h${String(m % 60).padStart(2, '0')}m`
  }

  const bootChecks = computed<BootCheck[]>(() => {
    const pending = !hasData.value
    if (pending) {
      const waiting = loading.value ? '...' : '--'
      return (['api', 'feed', 'council', 'account', 'protection', 'grid'] as const).map((key) => ({
        key,
        ok: false,
        pending: true,
        value: waiting,
        detail: '',
      }))
    }
    const errCount = dataErrors.value.length
    return [
      {
        key: 'api',
        ok: isConnected.value && !error.value,
        pending: false,
        value: isConnected.value ? 'ONLINE' : 'OFFLINE',
        detail: error.value || '',
      },
      {
        key: 'feed',
        ok: dataStatus.value.toUpperCase() === 'OK' || (dataStatus.value.toUpperCase() === 'PARTIAL' && errCount === 0),
        pending: false,
        value: `${dataStatus.value} · ${fmtSec(cacheAgeSec.value)}`,
        detail: errCount ? `${errCount}` : '',
      },
      {
        key: 'council',
        ok: decisionAgeSec.value !== null,
        pending: false,
        value: decisionAgeSec.value === null ? '--' : `-${fmtSec(decisionAgeSec.value)}`,
        detail: councilAdvisorsTotal.value ? `${councilAdvisorsOk.value ?? 0}/${councilAdvisorsTotal.value}` : '',
      },
      {
        key: 'account',
        ok: equity.value !== null,
        pending: false,
        value: environment.value ? environment.value.toUpperCase() : '--',
        detail: equity.value === null ? '' : `${equity.value.toFixed(2)}`,
      },
      {
        key: 'protection',
        ok: positions.value.length === 0 || protectedCount.value === positions.value.length,
        pending: false,
        value: `${protectedCount.value}/${positions.value.length}`,
        detail: '',
      },
      {
        key: 'grid',
        ok: factorCount.value > 0,
        pending: false,
        value: `${factorCount.value}`,
        detail: '',
      },
    ]
  })

  function refresh() {
    const anyStore = store as any
    if (typeof anyStore.fetchDashboard === 'function') anyStore.fetchDashboard(true)
  }

  return {
    hasData, loading, error, isConnected, lastUpdated,
    equity, availEq, marginPct, upl, roiPct, todayNet, todayPnl, winTrades, lossTrades, winRate, environment,
    mainEquity, mainUpl, mainEnvironment,
    equitySeries, equityDelta, closedTradeCount, foxAction,
    positions, longCount, shortCount, maxPositions, protectedCount,
    signals, factorCount, bullCount, bearCount, chopCount, dominantRegime,
    longDecisions, shortDecisions, waitDecisions,
    linkState, coherence, cacheAgeSec, dataStatus, dataErrors, cycleMinutes,
    decisionAgeSec, councilAdvisorsOk, councilAdvisorsTotal,
    cycleId, lastCycleTime, cycleTimeLabel, macro, llmModel, logs,
    energy, pulseKey, bootChecks, refresh,
  }
}