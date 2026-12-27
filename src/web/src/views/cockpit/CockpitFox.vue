<script setup lang="ts">
/**
 * CockpitFox.vue · 座舱中央狐狸头（复用宣传页 FoxScene 的多面体狐狸造型）
 *
 * 在宣传页静态造型之上叠加由真实数据驱动的动效参数：
 * - spin      → 轨道环进动 / 卫星绕行 / 悬浮的周期（陈旧、断连时明显变慢）
 * - energy    → 光晕与地面投影强度（保证金占用率）
 * - morph     → 双眼高光强度（因子池多头占比，0..1）
 * - state     → 链路状态（stale / offline 时整体去饱和变暗）
 * - coherence → 外圈「链路一致度」弧长（0..100，缺失时不画弧）
 * - pulseKey  → 每次成功轮询触发一次向外扩散的脉冲环
 * - action    → 当前动作态：偏多（暖橙加速呼吸）/ 偏空（冷蓝）/ 观望（慢呼吸）/ 风控拦截（琥珀警戒弧）
 * 另保留宣传页的鼠标跟随 3D 倾斜；prefers-reduced-motion 下关闭全部动画与倾斜。
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { FoxAction, LinkState } from './useCockpitData'

const props = defineProps<{
  spin: number
  morph: number
  energy: number
  coherence: number | null
  state: LinkState
  pulseKey: number
  action: FoxAction
}>()

const scene = ref<HTMLDivElement | null>(null)
const reducedMotion = ref(false)
let mq: MediaQueryList | null = null

const ARC_LEN = Math.round(2 * Math.PI * 224 * 100) / 100
/** 前轨道弧（与宣传页 front-orbit 的 ellipse 等价），卫星沿它绕行 */
const SAT_PATH = 'M78.97 425.63 A255 110 -29 0 0 525.03 178.37'

const satDur = computed(() => {
  const spin = Math.max(0.06, Math.min(1.2, props.spin))
  return `${(16 / spin).toFixed(1)}s`
})

const arcOffset = computed(() => {
  const c = props.coherence
  if (c === null || !Number.isFinite(c)) return ARC_LEN
  const pct = Math.min(100, Math.max(0, c)) / 100
  return Math.round(ARC_LEN * (1 - pct) * 100) / 100
})

const stateClass = computed(() => `is-${props.state}`)
const actionClass = computed(() => `is-${props.action}`)

const rootStyle = computed(() => {
  const spin = Math.max(0.06, Math.min(1.2, props.spin))
  const energy = Math.max(0.05, Math.min(1, props.energy))
  const morph = Math.max(0, Math.min(1, props.morph))
  return {
    '--fox-spin-dur': `${(40 / spin).toFixed(1)}s`,
    '--fox-float-dur': `${(7.5 / (0.55 + spin * 0.45)).toFixed(1)}s`,
    '--fox-glow': energy.toFixed(2),
    '--fox-eye-op': (0.5 + morph * 0.5).toFixed(2),
  }
})

function resetPerspective() {
  scene.value?.style.setProperty('--fox-yaw', '0deg')
  scene.value?.style.setProperty('--fox-pitch', '0deg')
}

function followPointer(event: PointerEvent) {
  if (reducedMotion.value || event.pointerType === 'touch' || !scene.value) return
  const bounds = scene.value.getBoundingClientRect()
  if (!bounds.width || !bounds.height) return
  const x = (event.clientX - bounds.left) / bounds.width - 0.5
  const y = (event.clientY - bounds.top) / bounds.height - 0.5
  scene.value.style.setProperty('--fox-yaw', `${(x * 14).toFixed(2)}deg`)
  scene.value.style.setProperty('--fox-pitch', `${(-y * 10).toFixed(2)}deg`)
}

function syncReduced() {
  reducedMotion.value = mq?.matches ?? false
  if (reducedMotion.value) resetPerspective()
}

onMounted(() => {
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    syncReduced()
    mq.addEventListener('change', syncReduced)
  }
})

onBeforeUnmount(() => {
  mq?.removeEventListener('change', syncReduced)
})

watch(
  () => props.spin,
  () => {
    if (reducedMotion.value) resetPerspective()
  },
)
</script>

<template>
  <div
    ref="scene"
    class="ckfox"
    :class="[stateClass, actionClass]"
    :style="rootStyle"
    aria-hidden="true"
    @pointermove="followPointer"
    @pointerleave="resetPerspective"
  >
    <svg class="ckfox-svg" viewBox="0 0 600 600" preserveAspectRatio="xMidYMid meet">
      <defs>
        <radialGradient id="ckfox-halo">
          <stop offset="0" stop-color="#F46D2D" stop-opacity=".23" />
          <stop offset=".52" stop-color="#BF4A1B" stop-opacity=".08" />
          <stop offset="1" stop-color="#F46D2D" stop-opacity="0" />
        </radialGradient>
        <radialGradient id="ckfox-floor">
          <stop offset="0" stop-color="#FA783A" stop-opacity=".2" />
          <stop offset="1" stop-color="#FA783A" stop-opacity="0" />
        </radialGradient>
        <linearGradient id="ckfox-orbit" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#FFAA6B" stop-opacity=".12" />
          <stop offset=".44" stop-color="#FF8B45" stop-opacity=".6" />
          <stop offset=".74" stop-color="#F17C3F" stop-opacity=".08" />
          <stop offset="1" stop-color="#E89858" stop-opacity=".42" />
        </linearGradient>
        <linearGradient id="ckfox-left-ear" x1="0" y1="0" x2="1" y2="1">
          <stop stop-color="#FBA25D" />
          <stop offset="1" stop-color="#994220" />
        </linearGradient>
        <linearGradient id="ckfox-crown" x1="0" y1="0" x2="1" y2="1">
          <stop stop-color="#FFB474" />
          <stop offset="1" stop-color="#F37630" />
        </linearGradient>
        <linearGradient id="ckfox-left-face" x1="0" y1="0" x2=".9" y2="1">
          <stop stop-color="#F99446" />
          <stop offset="1" stop-color="#BA4A20" />
        </linearGradient>
        <linearGradient id="ckfox-right-face" x1="0" y1="0" x2="1" y2="1">
          <stop stop-color="#D86B2F" />
          <stop offset="1" stop-color="#70311E" />
        </linearGradient>
        <linearGradient id="ckfox-muzzle" x1="0" y1="0" x2="1" y2=".8">
          <stop stop-color="#FFE3B7" />
          <stop offset="1" stop-color="#DB9563" />
        </linearGradient>
        <linearGradient id="ckfox-chin" x1="0" y1="0" x2="1" y2="1">
          <stop stop-color="#914724" />
          <stop offset="1" stop-color="#391F1C" />
        </linearGradient>
        <filter id="ckfox-soft-glow" x="-80%" y="-80%" width="260%" height="260%">
          <feGaussianBlur stdDeviation="4" />
        </filter>
        <filter id="ckfox-shadow" x="-50%" y="-40%" width="200%" height="200%">
          <feDropShadow dx="0" dy="25" stdDeviation="22" flood-color="#00050D" flood-opacity=".65" />
          <feDropShadow dx="0" dy="0" stdDeviation="20" flood-color="#F77630" flood-opacity=".1" />
        </filter>
      </defs>

      <circle class="ckfox-halo" cx="306" cy="285" r="286" fill="url(#ckfox-halo)" />

      <g class="ckfox-guides" fill="none" stroke="#B5C9E7">
        <circle cx="302" cy="291" r="224" stroke-opacity=".07" />
        <circle cx="302" cy="291" r="193" stroke-opacity=".05" stroke-dasharray="2 11" />
        <path d="M302 49v25M302 508v25M60 291h25M519 291h25" stroke-opacity=".23" />
        <path d="M125 115h12m-6-6v12M462 440h12m-6-6v12M90 412h8m-4-4v8M496 151h8m-4-4v8" stroke-opacity=".3" />
      </g>

      <!-- 链路一致度弧：弧长 = 前端推导的一致度（缺失时整圈隐去） -->
      <circle
        v-if="coherence !== null"
        class="ckfox-arc"
        cx="302"
        cy="291"
        r="224"
        transform="rotate(-90 302 291)"
        :stroke-dasharray="ARC_LEN"
        :stroke-dashoffset="arcOffset"
      />

      <ellipse class="ckfox-floor" cx="302" cy="488" rx="199" ry="48" fill="url(#ckfox-floor)" />

      <g class="ckfox-rings ckfox-rings-back" fill="none" stroke="url(#ckfox-orbit)">
        <ellipse cx="302" cy="302" rx="255" ry="110" transform="rotate(-29 302 302)" stroke-width="1" />
        <ellipse cx="302" cy="302" rx="239" ry="104" transform="rotate(-29 302 302)" stroke-width=".5" opacity=".45" />
        <ellipse cx="302" cy="302" rx="224" ry="170" transform="rotate(39 302 302)" stroke-width=".75" opacity=".38" />
      </g>

      <g class="ckfox-perspective">
        <g class="ckfox-sculpture" filter="url(#ckfox-shadow)" stroke-linejoin="round">
          <path d="M151 104 249 174 302 160 358 174 454 104 435 280 396 367 302 444 207 367 170 280Z" fill="#B95729" stroke="#F89B61" stroke-opacity=".65" stroke-width="1" />
          <path d="M151 104 249 174 211 248 170 280Z" fill="url(#ckfox-left-ear)" />
          <path d="M151 104 173 143 186 240 170 280Z" fill="#FFB477" />
          <path d="M173 143 226 184 211 248 186 240Z" fill="#46251F" />
          <path d="M173 143 211 248 186 240Z" fill="#72301E" />
          <path d="M454 104 358 174 392 248 435 280Z" fill="#AB4C26" />
          <path d="M454 104 431 144 418 239 435 280Z" fill="#E18647" />
          <path d="M431 144 383 184 392 248 418 239Z" fill="#311E1D" />
          <path d="M431 144 392 248 418 239Z" fill="#5E2C20" />
          <path d="M249 174 302 160 358 174 302 220Z" fill="url(#ckfox-crown)" />
          <path d="M249 174 302 220 278 278 211 248Z" fill="#FC984E" />
          <path d="M358 174 302 220 326 278 392 248Z" fill="#DB702F" />
          <path d="M211 248 278 278 263 309 202 295 170 280Z" fill="url(#ckfox-left-face)" />
          <path d="M392 248 326 278 341 309 402 295 435 280Z" fill="url(#ckfox-right-face)" />
          <path d="M302 220 278 278 263 309 302 373Z" fill="#E97A35" />
          <path d="M302 220 326 278 341 309 302 373Z" fill="#B74E24" />
          <path d="M170 280 202 295 239 335 207 367Z" fill="#974122" />
          <path d="M435 280 402 295 366 335 396 367Z" fill="#5F2D21" />
          <path d="M202 295 263 309 302 373 254 398 207 367 239 335Z" fill="url(#ckfox-muzzle)" />
          <path d="M402 295 341 309 302 373 350 398 396 367 366 335Z" fill="#B7754F" />
          <path d="M207 367 254 398 302 444 244 411Z" fill="#B65F32" />
          <path d="M396 367 350 398 302 444 360 410Z" fill="#733A26" />
          <path d="M254 398 302 390 350 398 302 444Z" fill="url(#ckfox-chin)" />
          <path d="M278 365 302 357 327 365 302 390Z" fill="#1C1C20" />
          <path d="M278 365 302 357 327 365 302 372Z" fill="#493329" />
          <path d="M211 263 268 283 244 298 221 283Z" fill="#281E1C" />
          <path d="M393 263 336 283 359 298 383 283Z" fill="#211B1B" />
          <path class="ckfox-eye" d="M223 277 254 285 238 288Z" fill="#FFE2A5" />
          <path class="ckfox-eye" d="M381 277 350 285 366 288Z" fill="#F5C681" />
          <g fill="none" stroke="#FFD09C" stroke-width=".8" stroke-opacity=".3">
            <path d="M151 104 249 174 302 160 358 174 454 104M249 174 302 220 358 174M211 248 278 278 302 220 326 278 392 248M263 309 302 373 341 309M207 367 254 398 302 444" />
            <path d="M302 160v60M170 280 202 295 263 309M435 280 402 295 341 309" stroke-opacity=".17" />
          </g>
          <g fill="none" stroke="#FFD3A2" stroke-linecap="round">
            <path d="M151 104 249 174M151 104 162 203M249 174 302 160 327 166" stroke-width="1.4" stroke-opacity=".85" />
            <path d="M207 367 254 398 302 444M454 104 448 160" stroke-opacity=".5" />
          </g>
        </g>
      </g>

      <g transform="rotate(-29 302 302)">
        <g class="ckfox-rings ckfox-rings-front" fill="none">
          <path d="M47 302a255 110 0 0 0 510 0" stroke="url(#ckfox-orbit)" stroke-width="1.1" />
          <path d="M63 302a239 104 0 0 0 478 0" stroke="#FFAD78" stroke-opacity=".11" stroke-width=".5" />
        </g>
      </g>

      <!-- 绕轨卫星：沿前轨道弧绕行，周期由链路新鲜度决定（SMIL animateMotion，reduced-motion 下停用） -->
      <g class="ckfox-sat">
        <animateMotion v-if="!reducedMotion" :dur="satDur" repeatCount="indefinite" :path="SAT_PATH" />
        <circle cx="0" cy="0" r="12" fill="#FF904D" opacity=".28" filter="url(#ckfox-soft-glow)" />
        <circle cx="0" cy="0" r="3" fill="#FFBF8D" />
        <circle cx="0" cy="0" r="7" fill="none" stroke="#FFB576" stroke-opacity=".35" />
      </g>

      <!-- 每次成功轮询向外扩散一次的数据脉冲 -->
      <circle v-if="pulseKey && !reducedMotion" :key="pulseKey" class="ckfox-pulse" cx="302" cy="291" r="150" />

      <g class="ckfox-stars" fill="#D3DAE8">
        <circle cx="91" cy="198" r="1.4" opacity=".6" />
        <circle cx="218" cy="84" r="1" opacity=".35" />
        <circle cx="485" cy="201" r="1.7" opacity=".65" />
        <circle cx="515" cy="346" r="1" opacity=".4" />
        <circle cx="413" cy="487" r="1.3" opacity=".55" />
        <circle cx="155" cy="459" r="1.2" opacity=".6" />
        <circle cx="359" cy="72" r="1" opacity=".3" />
      </g>
      <g fill="#ED8B4E">
        <circle cx="502" cy="192" r="2.5" />
        <circle cx="442" cy="446" r="1.7" opacity=".8" />
        <circle cx="126" cy="329" r="1.2" opacity=".6" />
      </g>
    </svg>
  </div>
</template>

<style scoped>
.ckfox {
  --fox-yaw: 0deg;
  --fox-pitch: 0deg;
  --fox-spin-dur: 40s;
  --fox-float-dur: 7.5s;
  --fox-glow: 0.5;
  --fox-eye-op: 0.8;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  isolation: isolate;
  -webkit-tap-highlight-color: transparent;
}

.ckfox-svg {
  display: block;
  width: 100%;
  height: 100%;
  overflow: visible;
  transition: filter var(--dur-slow) var(--ease-out);
}

.ckfox.is-stale .ckfox-svg,
.ckfox.is-offline .ckfox-svg {
  filter: saturate(0.22) brightness(0.78);
}

.ckfox-halo {
  opacity: calc(0.45 + var(--fox-glow) * 0.55);
  transition: opacity var(--dur-slow) var(--ease-out), filter var(--dur-slow) var(--ease-out);
}

.ckfox-floor {
  opacity: calc(0.35 + var(--fox-glow) * 0.65);
  transition: opacity var(--dur-slow) var(--ease-out), filter var(--dur-slow) var(--ease-out);
}

/* ---------- 动作态：偏多 / 偏空 / 观望 / 风控拦截 ---------- */
.ckfox.is-short {
  --ck-accent: #5aa9ff;
}

.ckfox.is-blocked {
  --ck-accent: var(--ck-warn);
}

.ckfox.is-wait .ckfox-halo {
  animation: ckfox-breathe 5.2s ease-in-out infinite;
}

.ckfox.is-long .ckfox-halo {
  animation: ckfox-breathe 2.8s ease-in-out infinite;
}

.ckfox.is-long .ckfox-rings {
  filter: saturate(1.25) brightness(1.12);
}

.ckfox.is-short .ckfox-halo,
.ckfox.is-short .ckfox-floor,
.ckfox.is-short .ckfox-rings {
  filter: hue-rotate(168deg) saturate(0.95);
}

.ckfox.is-short .ckfox-eye {
  filter: hue-rotate(168deg);
}

.ckfox.is-blocked .ckfox-halo {
  filter: hue-rotate(-38deg) saturate(0.85);
  animation: ckfox-breathe 1.8s ease-in-out infinite;
}

.ckfox.is-blocked .ckfox-arc {
  stroke-dasharray: 5 9;
}

.ckfox-arc {
  fill: none;
  stroke: var(--ck-accent, #ff3b4f);
  stroke-width: 2.2;
  stroke-linecap: round;
  opacity: 0.9;
  transition: stroke-dashoffset var(--dur-slow) var(--ease-out), stroke var(--dur-base) var(--ease-out);
}

.ckfox-rings {
  transform-origin: 302px 302px;
  animation: ckfox-precess var(--fox-spin-dur) linear infinite;
  transition: filter var(--dur-slow) var(--ease-out);
}

.ckfox-rings-front {
  opacity: 0.95;
}

.ckfox-rings-back {
  opacity: 0.6;
}

.ckfox-guides {
  pointer-events: none;
}

.ckfox-stars {
  animation: ckfox-twinkle 5s ease-in-out infinite;
}

.ckfox-perspective {
  transform-origin: 302px 290px;
  transform: perspective(900px) rotateX(var(--fox-pitch)) rotateY(var(--fox-yaw));
  transition: transform var(--dur-slow) var(--ease-out);
}

.ckfox-sculpture {
  animation: ckfox-levitate var(--fox-float-dur) ease-in-out infinite;
}

.ckfox-eye {
  opacity: var(--fox-eye-op);
  transition: opacity var(--dur-slow) var(--ease-out);
}

.ckfox-sat {
  transform: translate(78.97px, 425.63px);
}

.ckfox-pulse {
  fill: none;
  stroke: var(--ck-accent, #ff3b4f);
  stroke-width: 2;
  transform-origin: 302px 291px;
  animation: ckfox-pulse 1.2s var(--ease-out) 1 forwards;
  pointer-events: none;
}

@keyframes ckfox-levitate {
  0%,
  100% {
    transform: translateY(0);
  }

  50% {
    transform: translateY(-9px);
  }
}

@keyframes ckfox-precess {
  from {
    transform: rotate(0deg);
  }

  to {
    transform: rotate(360deg);
  }
}

@keyframes ckfox-breathe {
  0%,
  100% {
    opacity: calc(0.36 + var(--fox-glow) * 0.36);
  }

  50% {
    opacity: calc(0.52 + var(--fox-glow) * 0.6);
  }
}

@keyframes ckfox-twinkle {
  0%,
  100% {
    opacity: 0.6;
  }

  50% {
    opacity: 1;
  }
}

@keyframes ckfox-pulse {
  from {
    transform: scale(0.85);
    opacity: 0.7;
  }

  to {
    transform: scale(1.65);
    opacity: 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .ckfox-rings,
  .ckfox-sculpture,
  .ckfox-stars,
  .ckfox-halo,
  .ckfox-pulse {
    animation: none;
  }

  .ckfox-perspective,
  .ckfox-svg,
  .ckfox-halo,
  .ckfox-floor,
  .ckfox-arc,
  .ckfox-eye {
    transition: none;
  }

  .ckfox-perspective {
    transform: none;
  }
}
</style>