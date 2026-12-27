<script setup lang="ts">
/**
 * CockpitBoot.vue · 座舱开机自检叠层（纸面 HUD 风格）
 * 逐项展示真实自检结果（API / 行情链路 / AI 主脑 / 账户 / 保护 / 因子网格），
 * 全部核对完 → 显示 LINK VERIFIED / LINK PARTIAL → 淡出并通知父级。
 * 点击任意处或 Esc 可跳过；prefers-reduced-motion 下直接结束。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from '../../composables/useI18n'
import { useModalFocus } from '../../composables/useModalFocus'
import type { BootCheck } from './useCockpitData'

const props = defineProps<{
  checks: BootCheck[]
}>()

const emit = defineEmits<{
  (e: 'done'): void
}>()

const { t } = useI18n()

const panel = ref<HTMLElement | null>(null)
const modal = useModalFocus(panel, skip)

const revealed = ref(0)
const leaving = ref(false)
const clock = ref('')
let staggerTimer: ReturnType<typeof setInterval> | null = null
let finishTimer: ReturnType<typeof setTimeout> | null = null
let leaveTimer: ReturnType<typeof setTimeout> | null = null
let clockTimer: ReturnType<typeof setInterval> | null = null
let done = false
let reduced = false

const pending = computed(() => props.checks.some((c) => c.pending))
const ready = computed(() => !pending.value && props.checks.length > 0)
const allOk = computed(() => props.checks.every((c) => c.ok))
const progress = computed(() => {
  if (!props.checks.length) return 0
  const p = ready.value ? revealed.value : Math.min(revealed.value, 1)
  return Math.min(100, Math.round((p / props.checks.length) * 100))
})

function clockText() {
  const d = new Date()
  const pad = (x: number) => String(x).padStart(2, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

function clearTimers() {
  if (staggerTimer) { clearInterval(staggerTimer); staggerTimer = null }
  if (finishTimer) { clearTimeout(finishTimer); finishTimer = null }
  if (leaveTimer) { clearTimeout(leaveTimer); leaveTimer = null }
}

function finish() {
  if (done) return
  done = true
  clearTimers()
  leaving.value = true
  void modal.sync(false)
  leaveTimer = setTimeout(() => emit('done'), 320)
}

function skip() {
  finish()
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') skip()
}

function startStagger() {
  if (staggerTimer || done || reduced) return
  staggerTimer = setInterval(() => {
    if (revealed.value >= props.checks.length) {
      if (staggerTimer) { clearInterval(staggerTimer); staggerTimer = null }
      finishTimer = setTimeout(finish, 560)
      return
    }
    revealed.value += 1
  }, 150)
}

watch(
  ready,
  (ok) => {
    if (ok) startStagger()
  },
  { immediate: true },
)

onMounted(() => {
  void nextTick(() => modal.sync(true))
  clock.value = clockText()
  clockTimer = setInterval(() => { clock.value = clockText() }, 1000)
  window.addEventListener('keydown', onKey)
  reduced = typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduced) {
    if (staggerTimer) { clearInterval(staggerTimer); staggerTimer = null }
    revealed.value = props.checks.length
    leaveTimer = setTimeout(() => emit('done'), 900)
    return
  }
  // 无数据时也允许展示等待态，但 2.6s 后强制收尾，不把用户困在开机页
  finishTimer = setTimeout(() => {
    if (!ready.value) skip()
  }, 2600)
})

onBeforeUnmount(() => {
  clearTimers()
  modal.release()
  if (clockTimer) clearInterval(clockTimer)
  window.removeEventListener('keydown', onKey)
})
</script>

<template>
  <div
    ref="panel"
    class="ck-boot"
    :class="{ 'is-leaving': leaving }"
    role="dialog"
    aria-modal="true"
    tabindex="-1"
    :aria-label="t('cockpit.boot.title')"
    @click="skip"
    @keydown.enter.self="skip"
  >
    <div class="ck-boot-top">
      <span class="ck-boot-code">OLDFOX // {{ t('cockpit.boot.sysCode') }}</span>
      <button type="button" class="ck-boot-skip" @click="skip">{{ t('cockpit.boot.clickSkip') }}</button>
    </div>

    <div class="ck-boot-body">
      <div class="ck-boot-head">
        <div class="ck-boot-kicker">{{ t('cockpit.boot.kicker') }}</div>
        <div class="ck-boot-title">{{ t('cockpit.boot.title') }}</div>
        <div class="ck-boot-sub">{{ t('cockpit.boot.subtitle') }}</div>
      </div>

      <ul class="ck-boot-list">
        <li
          v-for="(c, idx) in checks"
          :key="c.key"
          class="ck-boot-row"
          :class="{ 'is-hidden': idx >= revealed, 'is-ok': c.ok && idx < revealed, 'is-warn': !c.ok && !c.pending && idx < revealed }"
        >
          <span class="ck-boot-idx">{{ String(idx + 1).padStart(2, '0') }}</span>
          <span class="ck-boot-label">{{ t(`cockpit.boot.checks.${c.key}`) }}</span>
          <span class="ck-boot-dots" aria-hidden="true" />
          <span class="ck-boot-val">{{ c.pending ? '···' : c.value }}</span>
          <span class="ck-boot-mark" aria-hidden="true">{{ c.pending ? '○' : c.ok ? '●' : '◐' }}</span>
        </li>
      </ul>

      <div class="ck-boot-verdict" :class="{ 'is-ready': ready && revealed >= checks.length }">
        <span class="ck-boot-verdict-prefix">▸</span>
        <span v-if="!ready">{{ t('cockpit.boot.verdictWaiting') }}</span>
        <span v-else-if="revealed < checks.length">{{ t('cockpit.boot.verdictRunning') }}</span>
        <span v-else-if="allOk">{{ t('cockpit.boot.verdictOk') }}</span>
        <span v-else>{{ t('cockpit.boot.verdictPartial') }}</span>
      </div>

      <div
        class="ck-boot-bar"
        role="progressbar"
        :aria-label="t('cockpit.boot.progressLabel')"
        :aria-valuenow="progress"
        aria-valuemin="0"
        aria-valuemax="100"
        :aria-valuetext="`${progress}%`"
      >
        <span class="ck-boot-bar-fill" :style="{ width: `${progress}%` }" />
      </div>
    </div>

    <div class="ck-boot-bottom">
      <span class="ck-boot-code">ASTRA // COCKPIT // V1</span>
      <span class="ck-boot-clock">{{ clock }}</span>
    </div>
  </div>
</template>

<style scoped>
.ck-boot {
  position: fixed;
  inset: 0;
  z-index: 900;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: var(--sp-7) var(--sp-9);
  background:
    radial-gradient(120% 90% at 50% 0%, #fbfaf6 0%, #f1efe8 58%, #e6e3da 100%);
  color: #16161a;
  font-family: var(--font-mono);
  opacity: 1;
  transition: opacity var(--dur-slow) var(--ease-out);
}

.ck-boot-skip {
  border: 0;
  background: transparent;
  min-height: var(--h-sm);
  padding: var(--sp-1) var(--sp-4);
  font-family: var(--font-mono);
  font-size: var(--text-3xs);
  letter-spacing: 0.14em;
  text-transform: uppercase;
  /* 纸面底上 5.0:1，满足 AA */
  color: #3a3a42;
  cursor: pointer;
  transition: color var(--dur-base) var(--ease-out);
}

.ck-boot-skip:hover {
  color: #b53d12;
}

.ck-boot-skip:focus-visible {
  outline: 2px solid #b53d12;
  outline-offset: 2px;
}

.ck-boot.is-leaving {
  opacity: 0;
  pointer-events: none;
}

.ck-boot-top,
.ck-boot-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-top: 1px solid #1b1b1f;
  padding-top: var(--sp-4);
}

.ck-boot-top {
  border-top: 0;
  border-bottom: 1px solid #1b1b1f;
  padding-top: 0;
  padding-bottom: var(--sp-4);
}

.ck-boot-code {
  font-size: var(--text-3xs);
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: #3a3a42;
}

.ck-boot-clock {
  font-size: var(--text-lg);
  font-weight: 700;
  letter-spacing: 0.08em;
  font-variant-numeric: tabular-nums;
  padding: 0 var(--sp-4);
  border-left: 1px solid #1b1b1f;
  border-right: 1px solid #1b1b1f;
}

.ck-boot-body {
  width: 100%;
  max-width: 760px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: var(--sp-7);
}

.ck-boot-head {
  min-width: 0;
}

.ck-boot-kicker {
  font-size: var(--text-3xs);
  letter-spacing: 0.3em;
  color: #b53d12;
  text-transform: uppercase;
}

.ck-boot-title {
  font-family: var(--font-display);
  font-size: var(--text-4xl);
  font-weight: 800;
  letter-spacing: 0.02em;
  line-height: 1.1;
}

.ck-boot-sub {
  margin-top: var(--sp-2);
  font-size: var(--text-xs);
  color: #5a5a64;
  letter-spacing: 0.08em;
}

.ck-boot-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.ck-boot-row {
  display: flex;
  align-items: baseline;
  gap: var(--sp-4);
  font-size: var(--text-sm);
  padding: var(--sp-3) var(--sp-5);
  border-left: 2px solid #1b1b1f;
  background: rgba(255, 255, 255, 0.55);
  transition: opacity var(--dur-base) var(--ease-out), transform var(--dur-base) var(--ease-out);
}

.ck-boot-row.is-hidden {
  opacity: 0;
  transform: translateY(4px);
}

.ck-boot-row.is-ok {
  border-left-color: #b53d12;
}

.ck-boot-row.is-warn {
  border-left-color: #7d5f00;
  background: rgba(255, 244, 214, 0.7);
}

.ck-boot-idx {
  font-size: var(--text-3xs);
  color: #5f5f6a;
  font-variant-numeric: tabular-nums;
}

.ck-boot-label {
  letter-spacing: 0.06em;
  color: #16161a;
}

.ck-boot-dots {
  flex: 1;
  border-bottom: 1px dotted #9a9aa4;
  transform: translateY(-4px);
}

.ck-boot-val {
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.04em;
}

.ck-boot-mark {
  font-size: var(--text-3xs);
  color: #b53d12;
}

.ck-boot-row.is-warn .ck-boot-mark {
  color: #7d5f00;
}

.ck-boot-verdict {
  display: flex;
  align-items: center;
  gap: var(--sp-4);
  font-size: var(--text-sm);
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: #5a5a64;
  border-top: 1px solid #1b1b1f;
  padding-top: var(--sp-5);
  transition: color var(--dur-base) var(--ease-out);
}

.ck-boot-verdict.is-ready {
  color: #b53d12;
}

.ck-boot-verdict-prefix {
  font-size: var(--text-3xs);
}

.ck-boot-bar {
  height: 4px;
  background: rgba(27, 27, 31, 0.14);
  overflow: hidden;
}

.ck-boot-bar-fill {
  display: block;
  height: 100%;
  background: #e3511e;
  transition: width var(--dur-base) var(--ease-out);
}

@media (prefers-reduced-motion: reduce) {
  .ck-boot,
  .ck-boot-row,
  .ck-boot-verdict,
  .ck-boot-bar-fill {
    transition: none;
  }

  .ck-boot-row.is-hidden {
    opacity: 1;
    transform: none;
  }
}
</style>