<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  ArrowRight,
  BookOpen,
  Box,
  BrainCircuit,
  Check,
  ChevronDown,
  Container,
  Copy,
  Github,
  Menu,
  Radar,
  Server,
  ShieldCheck,
  Sparkles,
  Terminal,
  X,
} from 'lucide-vue-next'
import FoxScene from './components/FoxScene.vue'
import ParticleField from './components/ParticleField.vue'

/**
 * 终端入口默认跳转到本地实盘看板，可通过 Vite 环境变量 VITE_TERMINAL_URL 覆盖；
 * 文档链接默认指向仓库，可通过 VITE_DOCS_URL 覆盖。
 */
const TERMINAL_URL = import.meta.env.VITE_TERMINAL_URL || 'http://127.0.0.1:8080/'
const DOCS_URL = import.meta.env.VITE_DOCS_URL || 'https://github.com/laomobiji/OldFox'

const navLinks = [
  { id: 'features', label: '核心能力' },
  { id: 'demo', label: '终端演示' },
  { id: 'workflow', label: '工作流' },
  { id: 'deploy', label: '部署' },
  { id: 'faq', label: '常见问题' },
]

const features = [
  {
    icon: Radar,
    title: '行情接入',
    text: '连接 Gate 永续合约实时行情与账户数据，统一视角查看持仓、资金费率与市场异动。',
  },
  {
    icon: BrainCircuit,
    title: '多席位 AI 决策',
    text: '趋势、反转、套利等多个 AI 席位并行分析，输出带理由与置信度的决策时序流。',
  },
  {
    icon: ShieldCheck,
    title: '风控先行',
    text: '单笔风险、杠杆上限与日内回撤阈值全部前置校验，触发即拦截，无需人工盯盘。',
  },
  {
    icon: BookOpen,
    title: '策略复盘',
    text: '交易台账自动归档每一笔成交与决策依据，回看盈亏曲线，持续迭代策略参数。',
  },
]

type DemoKey = 'market' | 'ai' | 'risk'

const demoTabs: { key: DemoKey; label: string }[] = [
  { key: 'market', label: '实时行情' },
  { key: 'ai', label: 'AI 决策流' },
  { key: 'risk', label: '风控面板' },
]

const activeDemo = ref<DemoKey>('market')

const marketRows = [
  { symbol: 'BTCUSDT 永续', price: '98,420.5', change: '+1.84%', up: true },
  { symbol: 'ETHUSDT 永续', price: '3,412.8', change: '+0.92%', up: true },
  { symbol: 'SOLUSDT 永续', price: '176.4', change: '-0.61%', up: false },
  { symbol: 'DOGEUSDT 永续', price: '0.2143', change: '+2.37%', up: true },
]

const marketBars = [34, 48, 41, 62, 55, 73, 66, 88, 79, 95, 84, 100]

const aiSeats = [
  { seat: '趋势席位', side: '做多', confidence: 78, reason: '4H 结构突破前高，量能同步放大' },
  { seat: '反转席位', side: '观望', confidence: 41, reason: '1H RSI 进入超买区间，等待回踩确认' },
  { seat: '套利席位', side: '做多', confidence: 63, reason: '资金费率翻负，基差存在回归空间' },
]

const riskItems = [
  { label: '单笔风险敞口', value: '0.8%', limit: '上限 1.0%', ok: true },
  { label: '日内最大回撤', value: '-2.1%', limit: '警戒 -3.0%', ok: true },
  { label: '当前杠杆', value: '3x', limit: '上限 5x', ok: true },
  { label: '日交易频次', value: '6 笔', limit: '上限 20 笔', ok: true },
]

const workflowSteps = [
  {
    title: '连接交易所',
    text: '填入 Gate API Key，行情与账户数据自动同步，密钥仅保存在本机。',
  },
  {
    title: '配置 AI 席位',
    text: '选择模型与仓位方向，多个席位独立给出判断，避免单一视角偏差。',
  },
  {
    title: '设定风控规则',
    text: '确定单笔风险、杠杆与回撤阈值，所有订单在提交前自动校验。',
  },
  {
    title: '复盘与迭代',
    text: '每笔交易的决策依据与结果自动归档，在交易台账中持续调优。',
  },
]

const deployTabs = [
  {
    key: 'local',
    label: '本地一键',
    icon: Terminal,
    lines: [
      'git clone https://github.com/laomobiji/OldFox.git',
      'cd OldFox',
      'bash setup.sh',
      'bash start.sh',
    ],
  },
  {
    key: 'docker',
    label: 'Docker Compose',
    icon: Container,
    lines: ['docker compose up -d', '# 打开 http://127.0.0.1:8080'],
  },
  {
    key: 'server',
    label: '自托管服务器',
    icon: Server,
    lines: [
      'git clone https://github.com/laomobiji/OldFox.git',
      'cd OldFox',
      'cp .env.example .env',
      'docker compose -f docker-compose.yml up -d',
    ],
  },
]

const activeDeploy = ref(deployTabs[0].key)

const activeDeployTab = computed(
  () => deployTabs.find((tab) => tab.key === activeDeploy.value) ?? deployTabs[0],
)

const demoKeys = demoTabs.map((tab) => tab.key as string)
const deployKeys = deployTabs.map((tab) => tab.key as string)

/** 选项卡键盘导航：方向键 / Home / End 切换并移动焦点（WAI-ARIA Tabs 模式） */
function tabKeyNav(
  event: KeyboardEvent,
  keys: readonly string[],
  current: string,
  select: (key: string) => void,
) {
  const index = keys.indexOf(current)
  let next = -1
  switch (event.key) {
    case 'ArrowRight':
    case 'ArrowDown':
      next = (index + 1) % keys.length
      break
    case 'ArrowLeft':
    case 'ArrowUp':
      next = (index - 1 + keys.length) % keys.length
      break
    case 'Home':
      next = 0
      break
    case 'End':
      next = keys.length - 1
      break
    default:
      return
  }
  event.preventDefault()
  select(keys[next])
  const group = (event.currentTarget as HTMLElement | null)?.parentElement
  group?.querySelectorAll<HTMLElement>('[role="tab"]')[next]?.focus()
}

function selectDemo(key: string) {
  activeDemo.value = key as DemoKey
}

function selectDeploy(key: string) {
  activeDeploy.value = key
}

const faqs = [
  {
    q: 'OldFox 需要把 API Key 上传到云端吗？',
    a: '不需要。服务与密钥都运行在你自己的机器上，密钥只保存在本机配置中，不会上传到第三方服务器。',
  },
  {
    q: 'AI 决策会自动下单吗？',
    a: '取决于你的策略配置。可以在观察模式下只记录决策不下单，也可以开启实盘托管并叠加风控阈值。',
  },
  {
    q: '支持哪些交易所？',
    a: '当前版本聚焦 Gate 永续合约，接口层已按交易所维度抽象，后续可扩展到其他合约交易所。',
  },
  {
    q: '页面上的图表和模型状态是真实数据吗？',
    a: '宣传页中的行情图表、AI 决策流与风控数值均为演示数据，用于展示界面形态；实际数据以部署后的终端为准。',
  },
]

const menuOpen = ref(false)
const copied = ref('')
let copyTimer: ReturnType<typeof setTimeout> | undefined

function toggleMenu() {
  menuOpen.value = !menuOpen.value
}

function closeMenu() {
  menuOpen.value = false
}

async function copyText(text: string, key: string) {
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    const area = document.createElement('textarea')
    area.value = text
    area.setAttribute('readonly', '')
    area.style.position = 'fixed'
    area.style.opacity = '0'
    document.body.appendChild(area)
    area.select()
    document.execCommand('copy')
    document.body.removeChild(area)
  }
  copied.value = key
  if (copyTimer) clearTimeout(copyTimer)
  copyTimer = setTimeout(() => {
    copied.value = ''
  }, 1800)
}



function scrollTo(id: string) {
  closeMenu()
  document.getElementById(id)?.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' })
}

const heroVisual = ref<HTMLElement | null>(null)
let revealObserver: IntersectionObserver | undefined
let motionQuery: MediaQueryList | null = null
let reducedMotion = false

function syncReduced() {
  reducedMotion = motionQuery?.matches ?? false
  if (reducedMotion) resetHeroTilt()
}

/** 首屏视觉随鼠标轻微倾斜，浮动标签产生视差 */
function handleHeroMove(event: PointerEvent) {
  const el = heroVisual.value
  if (!el || reducedMotion || event.pointerType === 'touch') return
  const rect = el.getBoundingClientRect()
  const x = (event.clientX - rect.left) / rect.width - 0.5
  const y = (event.clientY - rect.top) / rect.height - 0.5
  el.style.setProperty('--tilt-x', `${x * 10}deg`)
  el.style.setProperty('--tilt-y', `${-y * 8}deg`)
  el.style.setProperty('--shift-x', `${x * 20}px`)
  el.style.setProperty('--shift-y', `${y * 15}px`)
}

function resetHeroTilt() {
  const el = heroVisual.value
  if (!el) return
  el.style.setProperty('--tilt-x', '0deg')
  el.style.setProperty('--tilt-y', '0deg')
  el.style.setProperty('--shift-x', '0px')
  el.style.setProperty('--shift-y', '0px')
}

/** 卡片跟随指针的 Spotlight 高光 */
function handleGlow(event: PointerEvent) {
  const target = event.currentTarget as HTMLElement | null
  if (!target || reducedMotion || event.pointerType === 'touch') return
  const rect = target.getBoundingClientRect()
  target.style.setProperty('--mx', `${event.clientX - rect.left}px`)
  target.style.setProperty('--my', `${event.clientY - rect.top}px`)
}

/** Magnetic Button：主按钮随指针轻微位移（幅度 ≤5px） */
function handleMagnetic(event: PointerEvent) {
  const target = event.currentTarget as HTMLElement | null
  if (!target || reducedMotion || event.pointerType === 'touch') return
  const rect = target.getBoundingClientRect()
  const x = (event.clientX - rect.left) / rect.width - 0.5
  const y = (event.clientY - rect.top) / rect.height - 0.5
  target.style.setProperty('--mag-x', `${(x * 10).toFixed(2)}px`)
  target.style.setProperty('--mag-y', `${(y * 8).toFixed(2)}px`)
}

function resetMagnetic(event: PointerEvent) {
  const target = event.currentTarget as HTMLElement | null
  if (!target) return
  target.style.setProperty('--mag-x', '0px')
  target.style.setProperty('--mag-y', '0px')
}

onMounted(() => {
  if (typeof window.matchMedia === 'function') {
    motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
    syncReduced()
    motionQuery.addEventListener('change', syncReduced)
  }
  document.documentElement.classList.add('site-ready')

  if (typeof IntersectionObserver !== 'undefined') {
    revealObserver = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-visible')
            revealObserver?.unobserve(entry.target)
          }
        }
      },
      { threshold: 0.12, rootMargin: '0px 0px -40px 0px' },
    )
    document.querySelectorAll('[data-reveal]').forEach((el) => revealObserver?.observe(el))
  } else {
    document.querySelectorAll('[data-reveal]').forEach((el) => el.classList.add('is-visible'))
  }
})

onBeforeUnmount(() => {
  if (copyTimer) clearTimeout(copyTimer)
  revealObserver?.disconnect()
  motionQuery?.removeEventListener('change', syncReduced)
})
</script>

<template>
  <div class="site">
    <header class="site-header">
      <div class="container header-inner">
        <a class="brand" href="#top" @click.prevent="scrollTo('top')">
          <img src="/fox.svg" alt="OldFox 图标" width="36" height="36" />
          <span class="brand-name">老狐狸 <em>OldFox</em></span>
        </a>

        <nav class="nav-desktop" aria-label="主导航">
          <a
            v-for="link in navLinks"
            :key="link.id"
            :href="`#${link.id}`"
            @click.prevent="scrollTo(link.id)"
          >{{ link.label }}</a>
        </nav>

        <div class="header-actions">
          <a
            class="btn btn-primary btn-sm magnetic"
            :href="TERMINAL_URL"
            target="_blank"
            rel="noopener"
            @pointermove="handleMagnetic"
            @pointerleave="resetMagnetic"
          >
            进入终端
            <ArrowRight :size="16" />
          </a>
          <button
            class="menu-toggle"
            type="button"
            :aria-expanded="menuOpen"
            aria-controls="site-mobile-nav"
            aria-label="切换导航菜单"
            @click="toggleMenu"
          >
            <X v-if="menuOpen" :size="22" />
            <Menu v-else :size="22" />
          </button>
        </div>
      </div>

      <div v-if="menuOpen" id="site-mobile-nav" class="nav-mobile">
        <a
          v-for="link in navLinks"
          :key="link.id"
          :href="`#${link.id}`"
          @click.prevent="scrollTo(link.id)"
        >{{ link.label }}</a>
        <a :href="TERMINAL_URL" target="_blank" rel="noopener" @click="closeMenu">进入终端</a>
      </div>
    </header>

    <main id="top">
      <section class="hero">
        <div class="hero-glow" aria-hidden="true"></div>
        <ParticleField />
        <div class="container hero-grid">
          <div class="hero-copy" data-reveal>
            <span class="eyebrow">
              <Sparkles :size="14" />
              Gate 永续合约 · 自托管 AI 量化终端
            </span>
            <h1>交易，<span>自有章法</span></h1>
            <p class="hero-lead">
              老狐狸 OldFox 把行情、多席位 AI 决策、风控与交易复盘收进同一个工作台，
              数据与密钥全程留在你自己的机器上。
            </p>
            <div class="hero-cta">
              <a
                class="btn btn-primary magnetic"
                :href="TERMINAL_URL"
                target="_blank"
                rel="noopener"
                @pointermove="handleMagnetic"
                @pointerleave="resetMagnetic"
              >
                进入交易终端
                <ArrowRight :size="18" />
              </a>
              <a class="btn btn-ghost" :href="DOCS_URL" target="_blank" rel="noopener">
                <Github :size="18" />
                查看文档
              </a>
            </div>
            <ul class="hero-points">
              <li><Check :size="15" /> 本地部署，密钥不出本机</li>
              <li><Check :size="15" /> 风控前置，拦截先于下单</li>
              <li><Check :size="15" /> 决策留痕，每笔都有依据</li>
            </ul>
          </div>

          <div
            ref="heroVisual"
            class="hero-visual"
            data-reveal
            @pointermove="handleHeroMove"
            @pointerleave="resetHeroTilt"
          >
            <div class="orbit-ring orbit-ring-a" aria-hidden="true"></div>
            <div class="orbit-ring orbit-ring-b" aria-hidden="true"></div>
            <FoxScene />
            <div class="hero-chip chip-data">
              <Radar :size="15" />
              行情数据
            </div>
            <div class="hero-chip chip-ai">
              <BrainCircuit :size="15" />
              AI 决策
            </div>
            <div class="hero-chip chip-risk">
              <ShieldCheck :size="15" />
              风控校验
            </div>
          </div>
        </div>
      </section>

      <section id="features" class="section">
        <div class="container">
          <div class="section-head" data-reveal>
            <span class="section-tag">核心能力</span>
            <h2>从行情到复盘，一条完整链路</h2>
            <p>不做花哨的指标堆砌，只把交易真正需要的四件事做扎实。</p>
          </div>
          <div class="feature-grid">
            <article
              v-for="(feature, index) in features"
              :key="feature.title"
              class="panel feature-card"
              data-reveal
              :style="{ animationDelay: `${index * 60}ms` }"
              @pointermove="handleGlow"
            >
              <div class="feature-icon">
                <component :is="feature.icon" :size="22" />
              </div>
              <h3>{{ feature.title }}</h3>
              <p>{{ feature.text }}</p>
            </article>
          </div>
        </div>
      </section>

      <section id="demo" class="section section-alt">
        <div class="container">
          <div class="section-head" data-reveal>
            <span class="section-tag">终端演示</span>
            <h2>像看盘一样看懂 AI 的每一次判断</h2>
            <p>下方为界面形态演示，所有图表与数值均为演示数据。</p>
          </div>

          <div class="panel demo-panel" data-reveal @pointermove="handleGlow">
            <div class="demo-bar">
              <div class="demo-tabs" role="tablist" aria-label="演示面板切换">
                <button
                  v-for="tab in demoTabs"
                  :id="`demo-tab-${tab.key}`"
                  :key="tab.key"
                  type="button"
                  role="tab"
                  aria-controls="demo-panel"
                  :aria-selected="activeDemo === tab.key"
                  :tabindex="activeDemo === tab.key ? 0 : -1"
                  :class="{ active: activeDemo === tab.key }"
                  @click="activeDemo = tab.key"
                  @keydown="tabKeyNav($event, demoKeys, activeDemo, selectDemo)"
                >{{ tab.label }}</button>
              </div>
              <span class="demo-badge">演示数据</span>
            </div>

            <div
              id="demo-panel"
              role="tabpanel"
              :aria-labelledby="`demo-tab-${activeDemo}`"
              tabindex="0"
            >
              <div v-if="activeDemo === 'market'" class="demo-body demo-market">
                <div class="market-chart" aria-hidden="true">
                  <div v-for="(bar, index) in marketBars" :key="index" class="market-bar" :style="{ height: `${bar}%` }"></div>
                </div>
                <ul class="market-list">
                  <li v-for="row in marketRows" :key="row.symbol">
                    <span class="market-symbol">{{ row.symbol }}</span>
                    <span class="market-price">{{ row.price }}</span>
                    <span class="market-change" :class="row.up ? 'up' : 'down'">{{ row.change }}</span>
                  </li>
                </ul>
              </div>

              <div v-else-if="activeDemo === 'ai'" class="demo-body demo-ai">
                <article v-for="seat in aiSeats" :key="seat.seat" class="ai-seat">
                  <div class="ai-seat-head">
                    <span class="ai-seat-name">{{ seat.seat }}</span>
                    <span class="ai-side" :class="seat.side === '做多' ? 'up' : 'neutral'">{{ seat.side }}</span>
                  </div>
                  <p class="ai-reason">{{ seat.reason }}</p>
                  <div class="ai-confidence">
                    <span>置信度 {{ seat.confidence }}%</span>
                    <div class="ai-bar"><i :style="{ width: `${seat.confidence}%` }"></i></div>
                  </div>
                </article>
              </div>

              <div v-else class="demo-body demo-risk">
                <div v-for="item in riskItems" :key="item.label" class="risk-item">
                  <div class="risk-info">
                    <span class="risk-label">{{ item.label }}</span>
                    <span class="risk-limit">{{ item.limit }}</span>
                  </div>
                  <div class="risk-value">
                    <strong>{{ item.value }}</strong>
                    <span class="risk-ok" :class="{ ok: item.ok }">{{ item.ok ? '正常' : '超限' }}</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section id="workflow" class="section">
        <div class="container">
          <div class="section-head" data-reveal>
            <span class="section-tag">工作流</span>
            <h2>四步跑起属于你的量化终端</h2>
            <p>不改变你原有的交易习惯，只是把每个环节变得更可验证。</p>
          </div>
          <ol class="workflow">
            <li
              v-for="(step, index) in workflowSteps"
              :key="step.title"
              class="workflow-step"
              data-reveal
              :style="{ animationDelay: `${index * 60}ms` }"
            >
              <span class="workflow-index">{{ String(index + 1).padStart(2, '0') }}</span>
              <div>
                <h3>{{ step.title }}</h3>
                <p>{{ step.text }}</p>
              </div>
            </li>
          </ol>
        </div>
      </section>

      <section id="deploy" class="section section-alt">
        <div class="container">
          <div class="section-head" data-reveal>
            <span class="section-tag">部署入口</span>
            <h2>一条命令，在你的机器上落地</h2>
            <p>支持本地一键启动、Docker Compose 与自托管服务器三种方式。</p>
          </div>

          <div class="panel deploy-panel" data-reveal @pointermove="handleGlow">
            <div class="demo-tabs" role="tablist" aria-label="部署方式切换">
              <button
                v-for="tab in deployTabs"
                :id="`deploy-tab-${tab.key}`"
                :key="tab.key"
                type="button"
                role="tab"
                aria-controls="deploy-panel"
                :aria-selected="activeDeploy === tab.key"
                :tabindex="activeDeploy === tab.key ? 0 : -1"
                :class="{ active: activeDeploy === tab.key }"
                @click="activeDeploy = tab.key"
                @keydown="tabKeyNav($event, deployKeys, activeDeploy, selectDeploy)"
              >
                <component :is="tab.icon" :size="15" />
                {{ tab.label }}
              </button>
            </div>

            <div
              id="deploy-panel"
              class="code-block"
              role="tabpanel"
              :aria-labelledby="`deploy-tab-${activeDeploy}`"
            >
              <div class="code-head">
                <span><Box :size="14" /> terminal</span>
                <button
                  class="copy-btn"
                  type="button"
                  :aria-label="copied === activeDeployTab.key ? '已复制' : '复制部署命令'"
                  @click="copyText(activeDeployTab.lines.join('\n'), activeDeployTab.key)"
                >
                  <Check v-if="copied === activeDeployTab.key" :size="15" />
                  <Copy v-else :size="15" />
                  {{ copied === activeDeployTab.key ? '已复制' : '复制' }}
                </button>
              </div>
              <pre><code><span v-for="(line, index) in activeDeployTab.lines" :key="index">{{ line }}
</span></code></pre>
            </div>

            <div class="deploy-links">
              <a class="btn btn-primary" :href="TERMINAL_URL" target="_blank" rel="noopener">
                打开终端
                <ArrowRight :size="17" />
              </a>
              <a class="btn btn-ghost" :href="DOCS_URL" target="_blank" rel="noopener">
                <Github :size="17" />
                部署文档
              </a>
            </div>
          </div>
        </div>
      </section>

      <section id="faq" class="section">
        <div class="container">
          <div class="section-head" data-reveal>
            <span class="section-tag">常见问题</span>
            <h2>开始之前，你可能想知道</h2>
          </div>
          <div class="faq-list">
            <details v-for="item in faqs" :key="item.q" class="panel faq-item" data-reveal>
              <summary>
                {{ item.q }}
                <ChevronDown :size="18" />
              </summary>
              <p>{{ item.a }}</p>
            </details>
          </div>
        </div>
      </section>
    </main>

    <footer class="site-footer">
      <div class="container footer-inner">
        <div class="brand">
          <img src="/fox.svg" alt="OldFox 图标" width="30" height="30" />
          <span class="brand-name">老狐狸 <em>OldFox</em></span>
        </div>
        <p class="footer-note">交易，自有章法。自托管 AI 量化交易终端。</p>
        <div class="footer-links">
          <a :href="DOCS_URL" target="_blank" rel="noopener">GitHub 仓库</a>
          <a :href="TERMINAL_URL" target="_blank" rel="noopener">Gate 终端</a>
        </div>
      </div>
    </footer>
  </div>
</template>
