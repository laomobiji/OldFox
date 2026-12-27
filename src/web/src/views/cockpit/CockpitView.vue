<script setup lang="ts">
/**
 * CockpitView.vue · 交易座舱（/cockpit）
 *
 * 独立于既有工作台的全屏 HUD 视图（方案 C：现有界面一律不动）。
 * 所有读数、动效参数都来自 useDashboardStore 轮询的 /api/all 真实字段：
 * - 狐狸头轨道进动/悬浮周期 ← 数据新鲜度（linkState）
 * - 狐狸双眼高光 ← 因子池多头体制占比
 * - 光晕/地面投影强度 ← 保证金占用率
 * - 数据脉冲 ← 每轮成功轮询（lastUpdated 变化）
 * 顶部账户条展示主账户 + 全部子账户余额，点击即切换数据视图（store.selectAccount）。
 * 缺失值统一渲染为「--」，不造 0。
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from '../../composables/useI18n'
import { useRouteFocus } from '../../composables/useRouteFocus'
import { useDashboardStore } from '../../stores/dashboard'
import SkipLink from '../../components/base/SkipLink.vue'
import CockpitBoot from './CockpitBoot.vue'
import CockpitFox from './CockpitFox.vue'
import { useCockpitData } from './useCockpitData'
import { useSubAccounts } from './useSubAccounts'

const { t } = useI18n()
useRouteFocus()
const store = useDashboardStore()
const ck = useCockpitData()
const subs = useSubAccounts()

const BOOT_KEY = 'astra_cockpit_booted_v1'
const bootActive = ref(false)
const clock = ref('')
let clockTimer: ReturnType<typeof setInterval> | null = null

function pad2(n: number): string {
  return String(n).padStart(2, '0')
}

function tickClock() {
  const d = new Date()
  clock.value = `${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`
}

function prefersReduced(): boolean {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

function onBootDone() {
  bootActive.value = false
  try {
    sessionStorage.setItem(BOOT_KEY, '1')
  } catch {
    // ignore storage errors
  }
}

function replayBoot() {
  bootActive.value = true
}

function onRefresh() {
  ck.refresh()
}

// store 未导出页内 refresh 的忙碌态：用短延迟本地反馈，避免重复点击并发拉取
const refreshBusy = ref(false)
let refreshBusyTimer: ReturnType<typeof setTimeout> | null = null
function onRefreshClick() {
  if (refreshBusy.value) return
  refreshBusy.value = true
  onRefresh()
  refreshBusyTimer = setTimeout(() => {
    refreshBusy.value = false
    refreshBusyTimer = null
  }, 600)
}

onMounted(() => {
  tickClock()
  clockTimer = setInterval(tickClock, 1000)
  store.startPolling(3000)
  // 座舱是独立路由、不经 DashboardLayout，需自行拉取可切换账户列表（store 内会先恢复管理员会话）
  void store.loadAccounts()
  let seen = false
  try {
    seen = sessionStorage.getItem(BOOT_KEY) === '1'
  } catch {
    seen = false
  }
  bootActive.value = !seen && !prefersReduced()
})

onBeforeUnmount(() => {
  store.stopPolling()
  if (clockTimer) clearInterval(clockTimer)
  clockTimer = null
  if (refreshBusyTimer) clearTimeout(refreshBusyTimer)
  refreshBusyTimer = null
})

// ---------- 数值格式化（缺失一律 '--'） ----------
function fmtNum(v: number | null, digits = 2): string {
  return v === null ? '--' : v.toFixed(digits)
}

function fmtSigned(v: number | null, digits = 2): string {
  if (v === null) return '--'
  const s = v.toFixed(digits)
  return v > 0 ? `+${s}` : s
}

function fmtPct(v: number | null, digits = 2, signed = false): string {
  if (v === null) return '--'
  const s = v.toFixed(digits)
  return `${signed && v > 0 ? '+' : ''}${s}%`
}

function fmtAge(sec: number | null): string {
  if (sec === null) return '--'
  return `${Math.max(0, Math.round(sec))}s`
}

function toneClass(v: number | null): string {
  if (v === null || v === 0) return 'ck-flat'
  return v > 0 ? 'ck-pos' : 'ck-neg'
}

// ---------- 头部 / 阶段状态 ----------
const envKey = computed<'live' | 'demo' | 'unknown'>(() => {
  const e = ck.environment.value
  if (e === 'live') return 'live'
  if (e === 'demo') return 'demo'
  return 'unknown'
})
const envLabel = computed(() => t(`cockpit.env.${envKey.value}`))
const linkLabel = computed(() => t(`cockpit.link.${ck.linkState.value}`))
const linkClass = computed(() => `is-${ck.linkState.value}`)

const coherenceText = computed(() =>
  ck.coherence.value === null ? '--' : `${ck.coherence.value.toFixed(1)}%`,
)

const regimeKey = computed<'bull' | 'bear' | 'chop' | 'unknown'>(() => {
  const r = ck.dominantRegime.value
  if (r === 'BULL_TREND') return 'bull'
  if (r === 'BEAR_TREND') return 'bear'
  if (r === 'CHOP') return 'chop'
  return 'unknown'
})
const regimeLabel = computed(() => t(`cockpit.stage.regime.${regimeKey.value}`))

const twistText = computed(() => `${ck.longCount.value}L / ${ck.shortCount.value}S`)
const surfaceText = computed(() => fmtPct(ck.marginPct.value, 1))

// ---------- 中央权益轨迹（近 N 笔已平仓累计，末端实时锚定总权益） ----------
const CURVE_W = 260
const CURVE_H = 56
const CURVE_PAD = 4
const curveGeom = computed(() => {
  const ys = ck.equitySeries.value
  if (ys.length < 2) return null
  const min = Math.min(...ys)
  const max = Math.max(...ys)
  const span = max - min || Math.max(1, Math.abs(max) * 0.01)
  const n = ys.length
  const pts = ys.map((v, i) => {
    const x = CURVE_PAD + (i / (n - 1)) * (CURVE_W - CURVE_PAD * 2)
    const y = CURVE_PAD + (1 - (v - min) / span) * (CURVE_H - CURVE_PAD * 2)
    return [Math.round(x * 100) / 100, Math.round(y * 100) / 100] as [number, number]
  })
  const line = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x} ${y}`).join(' ')
  const area = `${line} L${pts[n - 1][0]} ${CURVE_H} L${pts[0][0]} ${CURVE_H} Z`
  const tone = ys[n - 1] >= ys[0] ? 'ck-pos' : 'ck-neg'
  return { line, area, last: pts[n - 1], tone }
})

// ---------- 狐狸动作态：文案与色调 ----------
const actionLabel = computed(() => t(`cockpit.stage.action.${ck.foxAction.value}`))
const actionToneClass = computed(() => {
  switch (ck.foxAction.value) {
    case 'long':
      return 'ck-pos'
    case 'short':
      return 'ck-neg'
    case 'blocked':
      return 'ck-warn'
    default:
      return 'ck-flat'
  }
})

// ---------- 核心动效参数（全部由真实数据推导） ----------
const coreSpin = computed(() => {
  switch (ck.linkState.value) {
    case 'locked':
      return 1
    case 'degraded':
      return 0.72
    case 'stale':
      return 0.22
    default:
      return 0.06
  }
})

const coreMorph = computed(() => {
  const total = ck.factorCount.value
  if (!total) return 0.2
  return Math.min(1, Math.max(0, ck.bullCount.value / total))
})

// ---------- 账户条：主账户 + 全部子账户余额与切换 ----------
interface AccountCard {
  id: string
  name: string
  env: 'live' | 'demo' | 'unknown'
  totalEq: number | null
  upl: number | null
}

function envOf(raw: string | null | undefined): 'live' | 'demo' | 'unknown' {
  const e = String(raw || '').toLowerCase()
  if (e === 'live') return 'live'
  if (e === 'demo') return 'demo'
  return 'unknown'
}

const accountCards = computed<AccountCard[]>(() => {
  // 主账户卡片固定读 /api/all 的主账户段：切到子账户后它不能变成子账户的数值
  const cards: AccountCard[] = [
    {
      id: '',
      name: t('cockpit.accounts.main'),
      env: envOf(ck.mainEnvironment.value),
      totalEq: ck.mainEquity.value,
      upl: ck.mainUpl.value,
    },
  ]
  for (const r of subs.rows.value) {
    cards.push({ id: r.id, name: r.name, env: envOf(r.environment), totalEq: r.totalEq, upl: r.upl })
  }
  return cards
})

const activeAccountId = computed(() => store.selectedAccountId || '')
const accountSwitching = computed(() => !!store.accountContextLoading)
const accountTotals = computed(() => {
  let sum = 0
  let known = 0
  for (const c of accountCards.value) {
    if (c.totalEq !== null) {
      sum += c.totalEq
      known += 1
    }
  }
  return { sum, known, count: accountCards.value.length }
})

function selectAccount(id: string) {
  const next = id || ''
  if (next === activeAccountId.value) return
  store.selectAccount(next)
}

function envShort(env: 'live' | 'demo' | 'unknown'): string {
  if (env === 'live') return t('cockpit.accounts.live')
  if (env === 'demo') return t('cockpit.accounts.demo')
  return t('cockpit.env.unknown')
}

// ---------- 信号 / 持仓 / 日志视图辅助 ----------
function kindLabel(kind: 'long' | 'short' | 'wait'): string {
  if (kind === 'long') return t('cockpit.signals.kindLong')
  if (kind === 'short') return t('cockpit.signals.kindShort')
  return t('cockpit.signals.kindWait')
}

function kindClass(kind: 'long' | 'short' | 'wait'): string {
  if (kind === 'long') return 'is-long'
  if (kind === 'short') return 'is-short'
  return 'is-wait'
}

function barWidth(v: number | null): string {
  if (v === null) return '0%'
  return `${Math.max(0, Math.min(100, v)).toFixed(1)}%`
}

function posSideLabel(side: 'long' | 'short'): string {
  return side === 'long' ? t('cockpit.positions.long') : t('cockpit.positions.short')
}

function posSideClass(side: 'long' | 'short'): string {
  return side === 'long' ? 'is-long' : 'is-short'
}

function shortInst(instId: string): string {
  return instId.replace(/_USDT$/i, '')
}

// ---------- Spotlight：面板高光跟随指针（仅悬停设备，触屏跳过） ----------
function onPanelGlow(event: PointerEvent) {
  if (event.pointerType === 'touch') return
  const target = event.target as HTMLElement | null
  const panel = target?.closest<HTMLElement>('.ck-panel')
  if (!panel) return
  const rect = panel.getBoundingClientRect()
  if (!rect.width || !rect.height) return
  panel.style.setProperty('--ck-mx', `${(event.clientX - rect.left).toFixed(0)}px`)
  panel.style.setProperty('--ck-my', `${(event.clientY - rect.top).toFixed(0)}px`)
}
</script>

<template>
  <div class="ck-root" :class="linkClass">
    <div class="ck-bg" aria-hidden="true" />
    <SkipLink />

    <CockpitBoot v-if="bootActive" :checks="ck.bootChecks.value" @done="onBootDone" />

    <!-- 顶部状态条 -->
    <header class="ck-top">
      <div class="ck-brand">
        <span class="ck-logo">OLDFOX</span>
        <span class="ck-top-slash" aria-hidden="true">//</span>
        <span class="ck-top-title">{{ t('cockpit.header.core') }}</span>
        <span class="ck-chip ck-chip-env">{{ envLabel }}</span>
      </div>

      <div class="ck-top-status">
        <span class="ck-chip ck-link" :class="linkClass">
          <i class="ck-dot" aria-hidden="true" />
          {{ linkLabel }}
        </span>
        <span class="ck-top-meta">{{ t('cockpit.header.feedCache', undefined, { age: fmtAge(ck.cacheAgeSec.value) }) }}</span>
        <span class="ck-top-meta">{{ t('cockpit.header.cycleAt', undefined, { time: ck.cycleTimeLabel.value }) }}</span>
      </div>

      <div class="ck-top-right">
        <span class="ck-clock" :aria-label="t('cockpit.header.clockLabel')">{{ clock }}</span>
        <RouterLink class="ck-back" to="/trading">{{ t('cockpit.actions.back') }}</RouterLink>
      </div>
    </header>

    <!-- 账户条：主账户 + 全部子账户余额，点击切换当前数据视图 -->
    <section class="ck-accounts" :aria-label="t('cockpit.accounts.label')">
      <span class="ck-accounts-label">{{ t('cockpit.accounts.label') }}</span>
      <div class="ck-accounts-list" role="group" :aria-label="t('cockpit.accounts.label')">
        <button
          v-for="c in accountCards"
          :key="c.id || 'main'"
          type="button"
          class="ck-account"
          :class="{ 'is-active': c.id === activeAccountId }"
          :aria-pressed="c.id === activeAccountId"
          :title="`${c.name} · ${t('cockpit.accounts.totalEq')}`"
          @click="selectAccount(c.id)"
        >
          <span class="ck-account-name">{{ c.name }}</span>
          <span class="ck-account-env" :class="'is-' + c.env">{{ envShort(c.env) }}</span>
          <b class="ck-account-eq">{{ fmtNum(c.totalEq) }}</b>
          <span class="ck-account-upl" :class="toneClass(c.upl)">{{ fmtSigned(c.upl) }}</span>
        </button>
      </div>
      <div class="ck-accounts-side">
        <span v-if="accountSwitching" class="ck-accounts-sync" role="status">{{ t('cockpit.accounts.syncing') }}</span>
        <span v-else-if="subs.status.value === 'guest'" class="ck-accounts-hint">{{ t('cockpit.accounts.guestHint') }}</span>
        <span v-else-if="subs.status.value === 'error'" class="ck-accounts-hint ck-neg">{{ t('cockpit.accounts.loadFailed') }}</span>
        <span v-else-if="subs.status.value === 'ready' && accountTotals.count > 1" class="ck-accounts-total">
          <span>{{ t('cockpit.accounts.grandTotal', undefined, { n: accountTotals.known }) }}</span>
          <b>{{ fmtNum(accountTotals.sum) }}</b>
        </span>
      </div>
    </section>

    <main id="main-content" class="ck-main" tabindex="-1" @pointermove="onPanelGlow">
      <!-- 左栏：账户 / KPI -->
      <aside
        class="ck-col"
        tabindex="0"
        role="region"
        :aria-label="t('cockpit.cols.account')"
      >
        <section class="ck-panel ck-panel-hero">
          <div class="ck-panel-label">{{ t('cockpit.kpi.equity') }}</div>
          <div class="ck-hero-num">{{ fmtNum(ck.equity.value) }}</div>
          <div class="ck-kv">
            <span>{{ t('cockpit.kpi.avail') }}</span>
            <b>{{ fmtNum(ck.availEq.value) }}</b>
          </div>
          <div class="ck-kv">
            <span>{{ t('cockpit.kpi.roi') }}</span>
            <b :class="toneClass(ck.roiPct.value)">{{ fmtPct(ck.roiPct.value) }}</b>
          </div>
        </section>

        <section class="ck-panel">
          <div class="ck-panel-label">{{ t('cockpit.kpi.upl') }}</div>
          <div class="ck-mid-num" :class="toneClass(ck.upl.value)">{{ fmtSigned(ck.upl.value) }}</div>
          <div class="ck-kv">
            <span>{{ t('cockpit.kpi.todayNet') }}</span>
            <b :class="toneClass(ck.todayNet.value)">{{ fmtSigned(ck.todayNet.value) }}</b>
          </div>
          <div class="ck-kv">
            <span>{{ t('cockpit.kpi.todayPnl') }}</span>
            <b :class="toneClass(ck.todayPnl.value)">{{ fmtSigned(ck.todayPnl.value) }}</b>
          </div>
          <div class="ck-kv">
            <span>{{ t('cockpit.kpi.wins') }}</span>
            <b>{{ ck.winTrades.value ?? '--' }} / {{ ck.lossTrades.value ?? '--' }}</b>
          </div>
          <div class="ck-kv">
            <span>{{ t('cockpit.kpi.winRate') }}</span>
            <b>{{ fmtPct(ck.winRate.value, 1) }}</b>
          </div>
        </section>

        <section class="ck-panel">
          <div class="ck-panel-head">
            <span class="ck-panel-label">{{ t('cockpit.kpi.margin') }}</span>
            <b class="ck-panel-val">{{ fmtPct(ck.marginPct.value, 1) }}</b>
          </div>
          <div
            class="ck-meter"
            role="progressbar"
            :aria-label="t('cockpit.kpi.margin')"
            :aria-valuenow="ck.marginPct.value ?? undefined"
            aria-valuemin="0"
            aria-valuemax="100"
            :aria-valuetext="ck.marginPct.value === null ? '--' : `${ck.marginPct.value.toFixed(1)}%`"
          >
            <span class="ck-meter-fill" :style="{ width: barWidth(ck.marginPct.value) }" />
          </div>
          <div class="ck-kv">
            <span>{{ t('cockpit.kpi.positions') }}</span>
            <b>{{ ck.positions.value.length }}<template v-if="ck.maxPositions.value !== null"> / {{ ck.maxPositions.value }}</template></b>
          </div>
          <div class="ck-kv">
            <span>{{ t('cockpit.kpi.factors') }}</span>
            <b>{{ ck.factorCount.value }}</b>
          </div>
        </section>

        <section class="ck-panel">
          <div class="ck-kv">
            <span>{{ t('cockpit.kpi.decisionAge') }}</span>
            <b>{{ fmtAge(ck.decisionAgeSec.value) }}</b>
          </div>
          <div class="ck-kv">
            <span>{{ t('cockpit.kpi.cacheAge') }}</span>
            <b>{{ fmtAge(ck.cacheAgeSec.value) }}</b>
          </div>
          <div class="ck-kv">
            <span>{{ t('cockpit.kpi.errors') }}</span>
            <b :class="ck.dataErrors.value.length ? 'ck-neg' : 'ck-flat'">{{ ck.dataErrors.value.length }}</b>
          </div>
          <div class="ck-kv">
            <span>{{ t('cockpit.kpi.model') }}</span>
            <b class="ck-model">{{ ck.llmModel.value }}</b>
          </div>
        </section>
      </aside>

      <!-- 中央舞台：宣传页多面体狐狸头（数据驱动动效） -->
      <section class="ck-stage" :aria-label="t('cockpit.title')">
        <div class="ck-stage-head">
          <div class="ck-stage-tag">
            <i class="ck-dot" aria-hidden="true" />
            {{ t('cockpit.stage.liveTag') }}
          </div>
          <div class="ck-stage-state" :class="linkClass">{{ linkLabel }}</div>
          <div class="ck-stage-sub">
            <span class="ck-stage-bars" aria-hidden="true"><i /><i /><i /><i /></span>
            <span class="ck-coh">{{ coherenceText }}</span>
            <span class="ck-coh-label">{{ t('cockpit.stage.coherence') }}</span>
            <span class="ck-coh-tag">{{ t('cockpit.stage.derived') }}</span>
          </div>
        </div>

        <div class="ck-core-box">
          <CockpitFox
            class="ck-core"
            :spin="coreSpin"
            :morph="coreMorph"
            :energy="ck.energy.value"
            :coherence="ck.coherence.value"
            :state="ck.linkState.value"
            :pulse-key="ck.pulseKey.value"
            :action="ck.foxAction.value"
          />
          <span class="ck-corner ck-corner-tl" aria-hidden="true" />
          <span class="ck-corner ck-corner-tr" aria-hidden="true" />
          <span class="ck-corner ck-corner-bl" aria-hidden="true" />
          <span class="ck-corner ck-corner-br" aria-hidden="true" />

          <div v-if="!ck.hasData.value" class="ck-core-pending">{{ t('cockpit.stage.pending') }}</div>

          <!-- 权益轨迹：近 N 笔已平仓累计，末端锚定当前实时总权益 -->
          <div class="ck-curve">
            <div class="ck-curve-head">
              <span class="ck-curve-title">{{ t('cockpit.stage.curve.title') }}</span>
              <span class="ck-curve-sub">{{ t('cockpit.stage.curve.window', undefined, { n: ck.closedTradeCount.value }) }}</span>
              <b class="ck-curve-delta" :class="toneClass(ck.equityDelta.value)">{{ fmtSigned(ck.equityDelta.value) }}</b>
            </div>
            <svg
              v-if="curveGeom"
              class="ck-curve-svg"
              :class="curveGeom.tone"
              viewBox="0 0 260 56"
              preserveAspectRatio="none"
              role="img"
              :aria-label="t('cockpit.stage.curve.title')"
            >
              <defs>
                <linearGradient id="ck-curve-fill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0" stop-color="currentColor" stop-opacity="0.3" />
                  <stop offset="1" stop-color="currentColor" stop-opacity="0" />
                </linearGradient>
              </defs>
              <path class="ck-curve-area" :d="curveGeom.area" fill="url(#ck-curve-fill)" />
              <path class="ck-curve-line" :d="curveGeom.line" />
              <circle class="ck-curve-dot" :cx="curveGeom.last[0]" :cy="curveGeom.last[1]" r="2.5" />
            </svg>
            <div v-else class="ck-curve-empty">{{ t('cockpit.stage.curve.empty') }}</div>
          </div>

          <dl class="ck-params">
            <div class="ck-param">
              <dt>{{ t('cockpit.stage.params.form') }}</dt>
              <dd>{{ regimeLabel }}</dd>
            </div>
            <div class="ck-param">
              <dt>{{ t('cockpit.stage.params.twist') }}</dt>
              <dd>{{ twistText }}</dd>
            </div>
            <div class="ck-param">
              <dt>{{ t('cockpit.stage.params.surface') }}</dt>
              <dd>{{ surfaceText }}</dd>
            </div>
            <div class="ck-param">
              <dt>{{ t('cockpit.stage.params.action') }}</dt>
              <dd :class="actionToneClass">{{ actionLabel }}</dd>
            </div>
            <div class="ck-param">
              <dt>{{ t('cockpit.stage.params.core') }}</dt>
              <dd>{{ ck.cycleTimeLabel.value }}</dd>
            </div>
          </dl>
        </div>

        <div class="ck-stage-foot">
          <span class="ck-foot-label">{{ t('cockpit.stage.macroLabel') }}</span>
          <span class="ck-foot-text">{{ ck.macro.value || '--' }}</span>
        </div>
      </section>

      <!-- 右栏：信号 / 持仓 / 日志 -->
      <aside
        class="ck-col"
        tabindex="0"
        role="region"
        :aria-label="t('cockpit.cols.market')"
      >
        <section class="ck-panel">
          <div class="ck-panel-head">
            <span class="ck-panel-label">{{ t('cockpit.signals.title') }}</span>
            <span class="ck-panel-hint">{{ t('cockpit.signals.confidence') }}</span>
          </div>
          <p v-if="!ck.signals.value.length" class="ck-empty">{{ t('cockpit.signals.empty') }}</p>
          <ul v-else class="ck-signals">
            <li v-for="s in ck.signals.value" :key="s.instId" class="ck-signal">
              <span class="ck-kind" :class="kindClass(s.kind)" :title="s.action">{{ kindLabel(s.kind) }}</span>
              <span class="ck-signal-id" :title="s.instId">{{ shortInst(s.instId) }}</span>
              <span class="ck-signal-bar" aria-hidden="true">
                <i :class="kindClass(s.kind)" :style="{ width: barWidth(s.confidence) }" />
              </span>
              <span class="ck-signal-conf">{{ s.confidence === null ? '--' : s.confidence.toFixed(0) }}</span>
              <span class="ck-signal-chg" :class="toneClass(s.chg24h)">{{ fmtPct(s.chg24h, 2, true) }}</span>
              <span v-if="s.gateBlocked" class="ck-gate" :title="t('cockpit.signals.gateBlocked')" :aria-label="t('cockpit.signals.gateBlocked')" role="img">⊘</span>
            </li>
          </ul>
        </section>

        <section class="ck-panel">
          <div class="ck-panel-head">
            <span class="ck-panel-label">{{ t('cockpit.positions.title') }}</span>
            <span class="ck-panel-hint">{{ ck.protectedCount.value }}/{{ ck.positions.value.length }}</span>
          </div>
          <p v-if="!ck.positions.value.length" class="ck-empty">{{ t('cockpit.positions.empty') }}</p>
          <ul v-else class="ck-pos">
            <li v-for="p in ck.positions.value" :key="p.instId" class="ck-pos-row">
              <span class="ck-kind" :class="posSideClass(p.side)">{{ posSideLabel(p.side) }}</span>
              <span class="ck-pos-id">{{ shortInst(p.instId) }}</span>
              <span class="ck-pos-lev">{{ p.lever === null ? '--' : `${p.lever.toFixed(0)}x` }}</span>
              <span class="ck-pos-upl" :class="toneClass(p.upl)">{{ fmtSigned(p.upl) }}</span>
              <span
                class="ck-pos-prot"
                :class="p.protected ? 'is-ok' : 'is-warn'"
                :title="p.protected ? t('cockpit.positions.protected') : t('cockpit.positions.unprotected')"
              >{{ p.protected ? t('cockpit.positions.protected') : t('cockpit.positions.unprotected') }}</span>
            </li>
          </ul>
        </section>

        <section class="ck-panel ck-panel-logs">
          <div class="ck-panel-label">{{ t('cockpit.logs.title') }}</div>
          <p v-if="!ck.logs.value.length" class="ck-empty">{{ t('cockpit.logs.empty') }}</p>
          <ul v-else class="ck-logs">
            <li v-for="(line, i) in ck.logs.value" :key="i" class="ck-log" :title="line">{{ line }}</li>
          </ul>
        </section>
      </aside>
    </main>

    <!-- 底部胶囊操作栏 -->
    <footer class="ck-foot">
      <nav class="ck-pills" :aria-label="t('cockpit.actions.group')">
        <button type="button" class="ck-pill" @click="replayBoot">{{ t('cockpit.actions.selfCheck') }}</button>
        <button type="button" class="ck-pill" :disabled="refreshBusy" :aria-busy="refreshBusy" @click="onRefreshClick">{{ t('cockpit.actions.refresh') }}</button>
        <RouterLink class="ck-pill" to="/factors">{{ t('cockpit.actions.decisions') }}</RouterLink>
        <RouterLink class="ck-pill" to="/history">{{ t('cockpit.actions.ledger') }}</RouterLink>
        <RouterLink class="ck-pill" to="/trading">{{ t('cockpit.actions.workbench') }}</RouterLink>
      </nav>
      <div class="ck-foot-meta">
        <span>{{ ck.cycleId.value }}</span>
        <span class="ck-foot-sep" aria-hidden="true">/</span>
        <span>{{ ck.lastCycleTime.value }}</span>
      </div>
    </footer>
  </div>
</template>

<style scoped>
/* Border Beam 的角度变量（宣传页同款边缘流光，需 @property 才能对角度做补间） */
@property --ck-beam {
  syntax: '<angle>';
  inherits: false;
  initial-value: 0deg;
}

.ck-root {
  --ck-bg: #050608;
  --ck-panel: rgba(12, 14, 19, 0.72);
  --ck-line: rgba(255, 255, 255, 0.09);
  --ck-line-strong: rgba(255, 255, 255, 0.18);
  --ck-ink: #e9eaf0;
  --ck-ink-2: #9aa0ab;
  /* 深色底上 ≥4.5:1（原 #666c78 仅 3.8:1，12px 小字不达 AA） */
  --ck-ink-3: #8a909c;
  --ck-accent: #ff3b4f;
  --ck-accent-soft: rgba(255, 59, 79, 0.16);
  --ck-warn: #ffb454;
  --ck-up: #5fe0a5;
  --ck-down: #ff7278;

  position: relative;
  display: flex;
  flex-direction: column;
  height: 100vh;
  min-height: 100vh;
  overflow: hidden;
  background: var(--ck-bg);
  color: var(--ck-ink);
  font-family: var(--font-ui);
  font-size: var(--text-xs);
  isolation: isolate;
}

.ck-root.is-offline {
  --ck-accent: #8a909c;
  --ck-accent-soft: rgba(138, 144, 156, 0.16);
}

.ck-root.is-stale {
  --ck-accent: #a9adb8;
  --ck-accent-soft: rgba(169, 173, 184, 0.14);
}

.ck-root.is-degraded {
  --ck-accent: #ff6a3d;
  --ck-accent-soft: rgba(255, 106, 61, 0.16);
}

.ck-bg {
  position: absolute;
  inset: 0;
  z-index: -1;
  overflow: hidden;
  pointer-events: none;
  background-image:
    radial-gradient(60% 55% at 50% 46%, rgba(255, 59, 79, 0.08), transparent 70%),
    linear-gradient(rgba(255, 255, 255, 0.028) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.028) 1px, transparent 1px);
  background-size: 100% 100%, 52px 52px, 52px 52px;
  box-shadow: inset 0 0 180px 30px rgba(0, 0, 0, 0.55);
}

/* 缓慢漂移的环境光：只动 transform/opacity，不触发重排 */
.ck-bg::after {
  content: '';
  position: absolute;
  inset: -20%;
  background:
    radial-gradient(38% 32% at 22% 30%, rgba(255, 59, 79, 0.1), transparent 68%),
    radial-gradient(34% 30% at 78% 68%, rgba(255, 106, 61, 0.08), transparent 70%);
  animation: ck-aurora 26s var(--ease-out) infinite alternate;
  will-change: transform;
}

@keyframes ck-aurora {
  from {
    transform: translate3d(-2%, -1%, 0) scale(1);
  }

  to {
    transform: translate3d(2%, 2%, 0) scale(1.06);
  }
}

/* ---------- 顶部状态条 ---------- */
.ck-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-7);
  padding: var(--sp-5) var(--sp-7);
  border-bottom: 1px solid var(--ck-line);
  font-family: var(--font-mono);
  flex-shrink: 0;
}

.ck-brand,
.ck-top-status,
.ck-top-right {
  display: flex;
  align-items: center;
  gap: var(--sp-5);
  min-width: 0;
}

.ck-logo {
  font-family: var(--font-display);
  font-weight: 800;
  font-size: var(--text-md);
  letter-spacing: 0.06em;
  color: var(--ck-ink);
}

.ck-top-slash {
  color: var(--ck-accent);
}

.ck-top-title {
  font-size: var(--text-3xs);
  letter-spacing: 0.22em;
  color: var(--ck-ink-2);
}

.ck-chip {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-3);
  padding: var(--sp-1) var(--sp-4);
  border: 1px solid var(--ck-line-strong);
  border-radius: var(--r-xs);
  font-size: var(--text-3xs);
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--ck-ink);
  white-space: nowrap;
}

.ck-chip-env {
  border-color: var(--ck-accent);
  color: var(--ck-accent);
}

.ck-link {
  border-color: currentColor;
}

.ck-link.is-locked {
  color: var(--ck-accent);
}

.ck-link.is-degraded {
  color: var(--ck-warn);
}

.ck-link.is-stale,
.ck-link.is-offline {
  color: var(--ck-ink-3);
}

.ck-dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
  box-shadow: 0 0 8px currentColor;
  animation: ck-blink 1.8s ease-in-out infinite;
}

.ck-top-meta {
  font-size: var(--text-3xs);
  color: var(--ck-ink-2);
  letter-spacing: 0.06em;
  white-space: nowrap;
}

.ck-clock {
  font-size: var(--text-sm);
  font-weight: 700;
  letter-spacing: 0.12em;
  font-variant-numeric: tabular-nums;
}

.ck-back {
  display: inline-flex;
  align-items: center;
  height: var(--sp-10);
  padding: 0 var(--sp-6);
  border: 1px solid var(--ck-line-strong);
  border-radius: var(--r-pill);
  color: var(--ck-ink);
  font-size: var(--text-3xs);
  letter-spacing: 0.08em;
  text-decoration: none;
  transition: border-color var(--dur-base) var(--ease-out), color var(--dur-base) var(--ease-out);
}

.ck-back:hover {
  border-color: var(--ck-accent);
  color: var(--ck-accent);
}

/* ---------- 账户条（主账户 + 子账户余额与切换） ---------- */
.ck-accounts {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: var(--sp-5);
  padding: var(--sp-4) var(--sp-7);
  border-bottom: 1px solid var(--ck-line);
  background: rgba(6, 7, 10, 0.35);
  min-width: 0;
}

.ck-accounts-label {
  flex-shrink: 0;
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--ck-ink-3);
}

.ck-accounts-list {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: none;
}

.ck-accounts-list::-webkit-scrollbar {
  display: none;
}

.ck-account {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  gap: var(--sp-3);
  height: var(--sp-10);
  padding: 0 var(--sp-5);
  border: 1px solid var(--ck-line-strong);
  border-radius: var(--r-pill);
  background: transparent;
  color: var(--ck-ink-2);
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  letter-spacing: 0.04em;
  white-space: nowrap;
  cursor: pointer;
  transition: border-color var(--dur-base) var(--ease-out), background-color var(--dur-base) var(--ease-out), color var(--dur-base) var(--ease-out), transform var(--dur-base) var(--ease-out), box-shadow var(--dur-base) var(--ease-out);
}

/* Hover Lift：悬停上浮 1px + 轻微投影，只在悬停设备生效 */
@media (hover: hover) {
  .ck-account:hover {
    border-color: var(--ck-accent);
    color: var(--ck-ink);
    transform: translateY(-1px);
    box-shadow: 0 6px 18px rgba(0, 0, 0, 0.35);
  }

  .ck-account.is-active:hover {
    transform: none;
  }
}

.ck-account:focus-visible {
  outline: 2px solid var(--ck-accent);
  outline-offset: 2px;
}

.ck-account.is-active {
  border-color: var(--ck-accent);
  background: var(--ck-accent-soft);
  color: var(--ck-ink);
}

.ck-account-name {
  font-weight: 600;
  letter-spacing: 0.06em;
}

.ck-account-env {
  padding: 0 var(--sp-2);
  border: 1px solid currentColor;
  border-radius: var(--r-xs);
  font-size: var(--text-3xs);
  letter-spacing: 0.08em;
}

.ck-account-env.is-live {
  color: var(--ck-accent);
}

.ck-account-env.is-demo {
  color: var(--ck-warn);
}

.ck-account-env.is-unknown {
  color: var(--ck-ink-3);
}

.ck-account-eq {
  font-weight: 700;
  color: var(--ck-ink);
  font-variant-numeric: tabular-nums;
}

.ck-account-upl {
  font-variant-numeric: tabular-nums;
}

.ck-accounts-side {
  flex-shrink: 0;
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: var(--sp-4);
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  color: var(--ck-ink-2);
  letter-spacing: 0.06em;
  white-space: nowrap;
}

.ck-accounts-sync {
  color: var(--ck-warn);
  animation: ck-blink 1.8s ease-in-out infinite;
}

.ck-accounts-hint {
  color: var(--ck-ink-3);
}

.ck-accounts-hint.ck-neg {
  color: var(--ck-down);
}

.ck-accounts-total {
  display: inline-flex;
  align-items: baseline;
  gap: var(--sp-3);
  color: var(--ck-ink-2);
}

.ck-accounts-total b {
  color: var(--ck-ink);
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

/* ---------- 主体三栏 ---------- */
.ck-main {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 268px minmax(0, 1fr) 312px;
  gap: var(--sp-6);
  padding: var(--sp-6) var(--sp-7) var(--sp-5);
}

.ck-main:focus-visible,
.ck-col:focus-visible {
  outline: 2px solid var(--ck-accent);
  outline-offset: -2px;
}

.ck-col {
  display: flex;
  flex-direction: column;
  gap: var(--sp-5);
  min-height: 0;
  overflow-y: auto;
  scrollbar-width: thin;
  scrollbar-color: var(--ck-line-strong) transparent;
}

/* ---------- 入场：面板错峰淡入（Stagger，总链 ≤ 400ms） ---------- */
.ck-top,
.ck-accounts,
.ck-panel,
.ck-stage,
.ck-foot {
  animation: ck-rise var(--dur-slow) var(--ease-out) both;
}

.ck-col > .ck-panel:nth-child(2) {
  animation-delay: 40ms;
}

.ck-col > .ck-panel:nth-child(3) {
  animation-delay: 80ms;
}

.ck-col > .ck-panel:nth-child(4) {
  animation-delay: 120ms;
}

.ck-stage {
  animation-delay: 60ms;
}

@keyframes ck-rise {
  from {
    opacity: 0;
    transform: translate3d(0, 10px, 0);
  }

  to {
    opacity: 1;
    transform: none;
  }
}

.ck-panel {
  --ck-mx: -999px;
  --ck-my: -999px;
  background-color: var(--ck-panel);
  background-image:
    radial-gradient(120px circle at var(--ck-mx) var(--ck-my), var(--ck-accent-soft), transparent 72%),
    radial-gradient(280px circle at var(--ck-mx) var(--ck-my), rgba(255, 59, 79, 0.09), transparent 70%);
  background-repeat: no-repeat;
  border: 1px solid var(--ck-line);
  border-radius: var(--r-card);
  padding: var(--sp-5) var(--sp-6);
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  flex-shrink: 0;
}

/* 悬停时描边提亮，给没有指针事件的设备也留一处可见反馈 */
@media (hover: hover) {
  .ck-panel:hover {
    border-color: var(--ck-line-strong);
  }
}

.ck-panel-hero {
  border-color: var(--ck-line-strong);
  background-image:
    radial-gradient(120px circle at var(--ck-mx) var(--ck-my), var(--ck-accent-soft), transparent 72%),
    radial-gradient(280px circle at var(--ck-mx) var(--ck-my), rgba(255, 59, 79, 0.09), transparent 70%),
    linear-gradient(180deg, var(--ck-accent-soft), transparent 72%);
}

.ck-panel-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--sp-4);
}

.ck-panel-label {
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--ck-ink-2);
}

.ck-panel-val {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  font-variant-numeric: tabular-nums;
}

.ck-panel-hint {
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  color: var(--ck-ink-3);
  letter-spacing: 0.08em;
}

.ck-hero-num {
  font-family: var(--font-mono);
  font-size: var(--text-3xl);
  font-weight: 700;
  line-height: 1.05;
  letter-spacing: -0.01em;
  font-variant-numeric: tabular-nums;
}

.ck-mid-num {
  font-family: var(--font-mono);
  font-size: var(--text-xl);
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.ck-kv {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--sp-4);
  font-size: var(--text-3xs);
  color: var(--ck-ink-2);
}

.ck-kv b {
  font-family: var(--font-mono);
  font-weight: 600;
  color: var(--ck-ink);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.ck-model {
  max-width: 150px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ck-pos,
.ck-neg,
.ck-flat {
  font-variant-numeric: tabular-nums;
}

b.ck-pos,
.ck-mid-num.ck-pos,
.ck-signal-chg.ck-pos,
.ck-pos-upl.ck-pos,
.ck-account-upl.ck-pos {
  color: var(--ck-up);
}

b.ck-neg,
.ck-mid-num.ck-neg,
.ck-signal-chg.ck-neg,
.ck-pos-upl.ck-neg,
.ck-account-upl.ck-neg {
  color: var(--ck-down);
}

b.ck-flat,
.ck-mid-num.ck-flat,
.ck-signal-chg.ck-flat,
.ck-pos-upl.ck-flat,
.ck-account-upl.ck-flat {
  color: var(--ck-ink-2);
}

.ck-meter {
  height: 6px;
  border-radius: var(--r-pill);
  background: rgba(255, 255, 255, 0.08);
  overflow: hidden;
}

.ck-meter-fill {
  display: block;
  height: 100%;
  border-radius: var(--r-pill);
  background: linear-gradient(90deg, var(--ck-accent), #ff9a7a);
  transition: width var(--dur-slow) var(--ease-out);
}

/* ---------- 中央舞台 ---------- */
.ck-stage {
  display: flex;
  flex-direction: column;
  min-height: 0;
  min-width: 0;
  gap: var(--sp-3);
}

.ck-stage-head {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  flex-shrink: 0;
}

.ck-stage-tag {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-3);
  align-self: flex-start;
  padding: var(--sp-1) var(--sp-4);
  border: 1px solid var(--ck-line-strong);
  border-radius: var(--r-xs);
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  letter-spacing: 0.18em;
  color: var(--ck-ink-2);
}

.ck-stage-tag .ck-dot {
  color: var(--ck-accent);
}

.ck-stage-state {
  font-family: var(--font-display);
  font-size: var(--text-2xl);
  font-weight: 800;
  letter-spacing: 0.08em;
  color: var(--ck-accent);
  line-height: 1.1;
}

.ck-stage-state.is-degraded {
  color: var(--ck-warn);
}

.ck-stage-state.is-stale,
.ck-stage-state.is-offline {
  color: var(--ck-ink-2);
}

.ck-stage-sub {
  display: flex;
  align-items: center;
  gap: var(--sp-4);
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  color: var(--ck-ink-2);
  letter-spacing: 0.08em;
}

.ck-stage-bars {
  display: inline-flex;
  gap: 2px;
}

.ck-stage-bars i {
  display: block;
  width: 10px;
  height: 6px;
  background: var(--ck-accent);
}

.ck-stage-bars i:nth-child(1) {
  opacity: 1;
}

.ck-stage-bars i:nth-child(2) {
  opacity: 0.7;
}

.ck-stage-bars i:nth-child(3) {
  opacity: 0.45;
}

.ck-stage-bars i:nth-child(4) {
  opacity: 0.22;
}

.ck-coh {
  font-size: var(--text-md);
  font-weight: 700;
  color: var(--ck-ink);
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.02em;
}

.ck-coh-label {
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  letter-spacing: 0.12em;
  color: var(--ck-ink-3);
}

.ck-coh-tag {
  padding: 0 var(--sp-3);
  border: 1px solid var(--ck-line);
  border-radius: var(--r-xs);
  color: var(--ck-ink-3);
  font-size: var(--text-3xs);
  letter-spacing: 0.06em;
}

.ck-core-box {
  position: relative;
  flex: 1;
  min-height: 0;
  border: 1px solid var(--ck-line);
  border-radius: var(--r-card);
  background:
    radial-gradient(70% 70% at 50% 50%, rgba(255, 59, 79, 0.06), transparent 72%),
    rgba(6, 7, 10, 0.45);
  overflow: hidden;
}

/* Border Beam：一道光沿舞台边框循环，营造「系统在跑」的存在感 */
.ck-core-box::before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: 2;
  padding: var(--sp-hair);
  border-radius: var(--r-card);
  background: conic-gradient(
    from var(--ck-beam),
    transparent 0 72%,
    var(--ck-accent) 86%,
    var(--ck-accent-soft) 92%,
    transparent 100%
  );
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  -webkit-mask-composite: xor;
  mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  mask-composite: exclude;
  animation: ck-beam 9s linear infinite;
  pointer-events: none;
}

@keyframes ck-beam {
  to {
    --ck-beam: 360deg;
  }
}

.ck-core {
  position: absolute;
  inset: 0;
}

.ck-core-pending {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  letter-spacing: 0.24em;
  color: var(--ck-ink-3);
  pointer-events: none;
}

.ck-corner {
  position: absolute;
  width: 10px;
  height: 10px;
  border-color: var(--ck-ink-3);
  border-style: solid;
  border-width: 0;
  pointer-events: none;
}

.ck-corner-tl {
  top: 8px;
  left: 8px;
  border-top-width: 1px;
  border-left-width: 1px;
}

.ck-corner-tr {
  top: 8px;
  right: 8px;
  border-top-width: 1px;
  border-right-width: 1px;
}

.ck-corner-bl {
  bottom: 8px;
  left: 8px;
  border-bottom-width: 1px;
  border-left-width: 1px;
}

.ck-corner-br {
  bottom: 8px;
  right: 8px;
  border-bottom-width: 1px;
  border-right-width: 1px;
}

.ck-params {
  position: absolute;
  right: var(--sp-9);
  bottom: var(--sp-9);
  margin: 0;
  display: grid;
  grid-template-columns: auto auto;
  column-gap: var(--sp-7);
  row-gap: var(--sp-2);
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  letter-spacing: 0.1em;
  pointer-events: none;
}

.ck-param {
  display: contents;
}

.ck-param dt {
  color: var(--ck-ink-3);
  text-transform: uppercase;
}

.ck-param dd {
  margin: 0;
  color: var(--ck-ink);
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.ck-param dd.ck-pos {
  color: var(--ck-up);
}

.ck-param dd.ck-neg {
  color: var(--ck-down);
}

.ck-param dd.ck-warn {
  color: var(--ck-warn);
}

/* ---------- 权益轨迹（中央左下角迷你曲线） ---------- */
.ck-curve {
  position: absolute;
  left: var(--sp-9);
  bottom: var(--sp-9);
  width: 288px;
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-3) var(--sp-4) var(--sp-2);
  border: 1px solid var(--ck-line);
  border-radius: var(--r-xs);
  background: rgba(6, 7, 10, 0.55);
  font-family: var(--font-mono);
  pointer-events: none;
}

.ck-curve-head {
  display: flex;
  align-items: baseline;
  gap: var(--sp-3);
  font-size: var(--text-3xs);
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--ck-ink-3);
  white-space: nowrap;
}

.ck-curve-title {
  color: var(--ck-ink-2);
}

.ck-curve-sub {
  color: var(--ck-ink-3);
  letter-spacing: 0.04em;
}

.ck-curve-delta {
  margin-left: auto;
  font-size: var(--text-xs);
  font-weight: 700;
  letter-spacing: 0.02em;
}

.ck-curve-svg {
  display: block;
  width: 100%;
  height: 56px;
  overflow: visible;
  color: var(--ck-ink-3);
}

.ck-curve-svg.ck-pos {
  color: var(--ck-up);
}

.ck-curve-svg.ck-neg {
  color: var(--ck-down);
}

.ck-curve-line {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.6;
  stroke-linecap: round;
  stroke-linejoin: round;
  vector-effect: non-scaling-stroke;
}

.ck-curve-area {
  stroke: none;
}

.ck-curve-dot {
  fill: currentColor;
}

.ck-curve-empty {
  display: flex;
  align-items: center;
  height: 56px;
  font-size: var(--text-3xs);
  letter-spacing: 0.08em;
  color: var(--ck-ink-3);
}

.ck-stage-foot {
  display: flex;
  align-items: baseline;
  gap: var(--sp-5);
  flex-shrink: 0;
  padding: var(--sp-3) var(--sp-5);
  border-left: 2px solid var(--ck-accent);
  background: rgba(12, 14, 19, 0.6);
  border-radius: var(--r-xs);
  font-size: var(--text-3xs);
  min-width: 0;
}

.ck-foot-label {
  font-family: var(--font-mono);
  letter-spacing: 0.12em;
  color: var(--ck-ink-3);
  text-transform: uppercase;
  flex-shrink: 0;
}

.ck-foot-text {
  color: var(--ck-ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  line-height: 1.5;
}

/* ---------- 右栏列表 ---------- */
.ck-empty {
  margin: 0;
  padding: var(--sp-5) 0;
  text-align: center;
  color: var(--ck-ink-3);
  font-size: var(--text-3xs);
  letter-spacing: 0.08em;
}

.ck-signals,
.ck-pos,
.ck-logs {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.ck-signal {
  display: grid;
  grid-template-columns: 36px minmax(0, 64px) minmax(0, 1fr) 24px 52px 12px;
  align-items: center;
  gap: var(--sp-3);
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
}

.ck-kind {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 18px;
  padding: 0 var(--sp-2);
  border-radius: var(--r-xs);
  font-size: var(--text-3xs);
  font-weight: 700;
  letter-spacing: 0.02em;
  white-space: nowrap;
  border: 1px solid var(--ck-line-strong);
  color: var(--ck-ink-2);
}

/* 多空方向与涨跌色一致：多=涨绿、空=跌红，不再随链路状态变色 */
.ck-kind.is-long {
  border-color: rgba(95, 224, 165, 0.4);
  color: var(--ck-up);
  background: rgba(95, 224, 165, 0.12);
}

.ck-kind.is-short {
  border-color: rgba(255, 114, 120, 0.4);
  color: var(--ck-down);
  background: rgba(255, 114, 120, 0.12);
}

.ck-kind.is-wait {
  color: var(--ck-ink-3);
}

.ck-signal-id {
  color: var(--ck-ink);
  letter-spacing: 0.04em;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ck-signal-bar {
  height: 4px;
  border-radius: var(--r-pill);
  background: rgba(255, 255, 255, 0.08);
  overflow: hidden;
}

.ck-signal-bar i {
  display: block;
  height: 100%;
  border-radius: var(--r-pill);
  background: var(--ck-ink-3);
  transition: width var(--dur-slow) var(--ease-out);
}

.ck-signal-bar i.is-long {
  background: var(--ck-up);
}

.ck-signal-bar i.is-short {
  background: var(--ck-down);
}

.ck-signal-bar i.is-wait {
  background: var(--ck-ink-2);
}

.ck-signal-conf {
  color: var(--ck-ink-2);
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.ck-signal-chg {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.ck-gate {
  color: var(--ck-warn);
  text-align: center;
}

.ck-pos-row {
  display: grid;
  grid-template-columns: 36px 46px 24px minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--sp-3);
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
}

.ck-pos-id {
  color: var(--ck-ink);
  letter-spacing: 0.04em;
}

.ck-pos-lev {
  color: var(--ck-ink-3);
  text-align: right;
}

.ck-pos-upl {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.ck-pos-prot {
  padding: 0 var(--sp-3);
  border-radius: var(--r-xs);
  border: 1px solid var(--ck-line-strong);
  font-size: var(--text-3xs);
  white-space: nowrap;
}

.ck-pos-prot.is-ok {
  color: var(--ck-up);
  border-color: rgba(95, 224, 165, 0.4);
}

.ck-pos-prot.is-warn {
  color: var(--ck-warn);
  border-color: rgba(255, 180, 84, 0.45);
  background: rgba(255, 180, 84, 0.08);
}

.ck-panel-logs {
  min-height: 0;
}

.ck-log {
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  line-height: 1.5;
  color: var(--ck-ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding-left: var(--sp-4);
  border-left: 1px solid var(--ck-line);
}

/* ---------- 底部胶囊栏 ---------- */
.ck-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-7);
  padding: var(--sp-5) var(--sp-7);
  border-top: 1px solid var(--ck-line);
  flex-shrink: 0;
  font-family: var(--font-mono);
}

.ck-pills {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.ck-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: var(--sp-10);
  padding: 0 var(--sp-6);
  border: 1px solid var(--ck-line-strong);
  border-radius: var(--r-pill);
  background: transparent;
  color: var(--ck-ink);
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  letter-spacing: 0.08em;
  text-decoration: none;
  cursor: pointer;
  transition: border-color var(--dur-base) var(--ease-out), color var(--dur-base) var(--ease-out), background-color var(--dur-base) var(--ease-out), transform var(--dur-base) var(--ease-out), box-shadow var(--dur-base) var(--ease-out);
}

@media (hover: hover) {
  .ck-pill:hover:not(:disabled) {
    border-color: var(--ck-accent);
    color: var(--ck-accent);
    background: var(--ck-accent-soft);
    transform: translateY(-1px);
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.35);
  }
}

.ck-pill:disabled {
  opacity: 0.45;
  cursor: progress;
}

.ck-pill:focus-visible,
.ck-back:focus-visible {
  outline: 2px solid var(--ck-accent);
  outline-offset: 2px;
}

.ck-foot-meta {
  display: flex;
  align-items: center;
  gap: var(--sp-4);
  font-size: var(--text-3xs);
  color: var(--ck-ink-3);
  letter-spacing: 0.06em;
  white-space: nowrap;
}

.ck-foot-sep {
  color: var(--ck-line-strong);
}

@keyframes ck-blink {
  0%,
  100% {
    opacity: 1;
  }

  50% {
    opacity: 0.35;
  }
}

/* ---------- 窄屏回退：纵向堆叠，允许整页滚动 ---------- */
@media (max-width: 1180px) {
  .ck-root {
    height: auto;
    overflow: visible;
  }

  .ck-main {
    grid-template-columns: minmax(0, 1fr);
    padding: var(--sp-6);
  }

  .ck-col {
    overflow: visible;
  }

  .ck-core-box {
    min-height: 420px;
  }

  .ck-top {
    flex-wrap: wrap;
    gap: var(--sp-4);
  }

  .ck-accounts {
    flex-wrap: wrap;
    gap: var(--sp-3) var(--sp-4);
    padding: var(--sp-4) var(--sp-6);
  }

  .ck-accounts-list {
    flex: 1 1 auto;
    max-width: 100%;
  }

  .ck-accounts-side {
    margin-left: 0;
    flex-wrap: wrap;
    white-space: normal;
  }

  /* 窄屏下曲线与参数表不再同挤底部，避免相互遮挡或裁切 */
  .ck-curve {
    left: var(--sp-6);
    bottom: var(--sp-6);
    width: min(288px, calc(100% - var(--sp-6) * 2));
  }

  .ck-params {
    top: var(--sp-6);
    right: var(--sp-6);
    bottom: auto;
  }

  .ck-foot {
    flex-wrap: wrap;
    gap: var(--sp-4) var(--sp-7);
    padding: var(--sp-5) var(--sp-6);
  }

  .ck-foot-meta {
    flex-wrap: wrap;
    white-space: normal;
  }
}

@media (prefers-reduced-motion: reduce) {
  .ck-dot,
  .ck-accounts-sync,
  .ck-bg::after,
  .ck-core-box::before,
  .ck-top,
  .ck-accounts,
  .ck-panel,
  .ck-stage,
  .ck-foot {
    animation: none;
  }

  .ck-back,
  .ck-pill,
  .ck-account,
  .ck-meter-fill,
  .ck-signal-bar i {
    transition: none;
  }

  .ck-account:hover,
  .ck-pill:hover:not(:disabled) {
    transform: none;
  }
}
</style>