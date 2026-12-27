<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

const scene = ref<HTMLElement | null>(null)
const isVisible = ref(true)
let reduceMotion: MediaQueryList | undefined
let reduced = false
let observer: IntersectionObserver | undefined

function resetPerspective() {
  scene.value?.style.setProperty('--fox-yaw', '0deg')
  scene.value?.style.setProperty('--fox-pitch', '0deg')
}

function syncReduced() {
  reduced = reduceMotion?.matches ?? false
  if (reduced) resetPerspective()
}

function followPointer(event: PointerEvent) {
  if (reduced || event.pointerType === 'touch' || !scene.value) return
  const bounds = scene.value.getBoundingClientRect()
  if (!bounds.width || !bounds.height) return
  const x = (event.clientX - bounds.left) / bounds.width - 0.5
  const y = (event.clientY - bounds.top) / bounds.height - 0.5
  scene.value.style.setProperty('--fox-yaw', `${(x * 14).toFixed(2)}deg`)
  scene.value.style.setProperty('--fox-pitch', `${(-y * 10).toFixed(2)}deg`)
}

onMounted(() => {
  reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
  syncReduced()
  reduceMotion.addEventListener('change', syncReduced)
  if ('IntersectionObserver' in window && scene.value) {
    observer = new IntersectionObserver(([entry]) => {
      isVisible.value = entry?.isIntersecting ?? true
    })
    observer.observe(scene.value)
  }
})

onBeforeUnmount(() => {
  reduceMotion?.removeEventListener('change', syncReduced)
  observer?.disconnect()
})
</script>

<template>
  <div
    ref="scene"
    class="fox-scene"
    :class="{ 'is-idle': !isVisible }"
    @pointermove="followPointer"
    @pointerleave="resetPerspective"
  >
    <svg class="fox-universe" viewBox="0 0 600 600" role="img" aria-labelledby="oldfox-scene-title oldfox-scene-description">
      <title id="oldfox-scene-title">OldFox 立体狐狸</title>
      <desc id="oldfox-scene-description">橙色多面体狐狸悬浮在轨道与数据星点之间，随鼠标轻微转动。</desc>
      <defs>
        <radialGradient id="oldfox-halo">
          <stop offset="0" stop-color="#F46D2D" stop-opacity=".23" />
          <stop offset=".52" stop-color="#BF4A1B" stop-opacity=".08" />
          <stop offset="1" stop-color="#F46D2D" stop-opacity="0" />
        </radialGradient>
        <radialGradient id="oldfox-floor">
          <stop offset="0" stop-color="#FA783A" stop-opacity=".2" />
          <stop offset="1" stop-color="#FA783A" stop-opacity="0" />
        </radialGradient>
        <linearGradient id="oldfox-orbit" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#FFAA6B" stop-opacity=".12" />
          <stop offset=".44" stop-color="#FF8B45" stop-opacity=".6" />
          <stop offset=".74" stop-color="#F17C3F" stop-opacity=".08" />
          <stop offset="1" stop-color="#E89858" stop-opacity=".42" />
        </linearGradient>
        <linearGradient id="oldfox-left-ear" x1="0" y1="0" x2="1" y2="1">
          <stop stop-color="#FBA25D" />
          <stop offset="1" stop-color="#994220" />
        </linearGradient>
        <linearGradient id="oldfox-crown" x1="0" y1="0" x2="1" y2="1">
          <stop stop-color="#FFB474" />
          <stop offset="1" stop-color="#F37630" />
        </linearGradient>
        <linearGradient id="oldfox-left-face" x1="0" y1="0" x2=".9" y2="1">
          <stop stop-color="#F99446" />
          <stop offset="1" stop-color="#BA4A20" />
        </linearGradient>
        <linearGradient id="oldfox-right-face" x1="0" y1="0" x2="1" y2="1">
          <stop stop-color="#D86B2F" />
          <stop offset="1" stop-color="#70311E" />
        </linearGradient>
        <linearGradient id="oldfox-muzzle" x1="0" y1="0" x2="1" y2=".8">
          <stop stop-color="#FFE3B7" />
          <stop offset="1" stop-color="#DB9563" />
        </linearGradient>
        <linearGradient id="oldfox-chin" x1="0" y1="0" x2="1" y2="1">
          <stop stop-color="#914724" />
          <stop offset="1" stop-color="#391F1C" />
        </linearGradient>
        <filter id="oldfox-soft-glow" x="-80%" y="-80%" width="260%" height="260%">
          <feGaussianBlur stdDeviation="4" />
        </filter>
        <filter id="oldfox-sculpture-shadow" x="-50%" y="-40%" width="200%" height="200%">
          <feDropShadow dx="0" dy="25" stdDeviation="22" flood-color="#00050D" flood-opacity=".65" />
          <feDropShadow dx="0" dy="0" stdDeviation="20" flood-color="#F77630" flood-opacity=".1" />
        </filter>
      </defs>

      <circle cx="306" cy="285" r="286" fill="url(#oldfox-halo)" />
      <g class="scene-guides" fill="none" stroke="#B5C9E7">
        <circle cx="302" cy="291" r="224" stroke-opacity=".07" />
        <circle cx="302" cy="291" r="193" stroke-opacity=".05" stroke-dasharray="2 11" />
        <path d="M302 49v25M302 508v25M60 291h25M519 291h25" stroke-opacity=".23" />
        <path d="M125 115h12m-6-6v12M462 440h12m-6-6v12M90 412h8m-4-4v8M496 151h8m-4-4v8" stroke-opacity=".3" />
      </g>
      <ellipse cx="302" cy="488" rx="199" ry="48" fill="url(#oldfox-floor)" />
      <g class="back-orbits" fill="none" stroke="url(#oldfox-orbit)">
        <ellipse cx="302" cy="302" rx="255" ry="110" transform="rotate(-29 302 302)" stroke-width="1" />
        <ellipse cx="302" cy="302" rx="239" ry="104" transform="rotate(-29 302 302)" stroke-width=".5" opacity=".45" />
        <ellipse cx="302" cy="302" rx="224" ry="170" transform="rotate(39 302 302)" stroke-width=".75" opacity=".38" />
      </g>

      <g class="fox-perspective">
        <g class="fox-sculpture" filter="url(#oldfox-sculpture-shadow)" stroke-linejoin="round">
          <!-- The broad polygon planes give the sculpture a distinct, folded silhouette. -->
          <path d="M151 104 249 174 302 160 358 174 454 104 435 280 396 367 302 444 207 367 170 280Z" fill="#B95729" stroke="#F89B61" stroke-opacity=".65" stroke-width="1" />
          <path d="M151 104 249 174 211 248 170 280Z" fill="url(#oldfox-left-ear)" />
          <path d="M151 104 173 143 186 240 170 280Z" fill="#FFB477" />
          <path d="M173 143 226 184 211 248 186 240Z" fill="#46251F" />
          <path d="M173 143 211 248 186 240Z" fill="#72301E" />
          <path d="M454 104 358 174 392 248 435 280Z" fill="#AB4C26" />
          <path d="M454 104 431 144 418 239 435 280Z" fill="#E18647" />
          <path d="M431 144 383 184 392 248 418 239Z" fill="#311E1D" />
          <path d="M431 144 392 248 418 239Z" fill="#5E2C20" />
          <path d="M249 174 302 160 358 174 302 220Z" fill="url(#oldfox-crown)" />
          <path d="M249 174 302 220 278 278 211 248Z" fill="#FC984E" />
          <path d="M358 174 302 220 326 278 392 248Z" fill="#DB702F" />
          <path d="M211 248 278 278 263 309 202 295 170 280Z" fill="url(#oldfox-left-face)" />
          <path d="M392 248 326 278 341 309 402 295 435 280Z" fill="url(#oldfox-right-face)" />
          <path d="M302 220 278 278 263 309 302 373Z" fill="#E97A35" />
          <path d="M302 220 326 278 341 309 302 373Z" fill="#B74E24" />
          <path d="M170 280 202 295 239 335 207 367Z" fill="#974122" />
          <path d="M435 280 402 295 366 335 396 367Z" fill="#5F2D21" />
          <path d="M202 295 263 309 302 373 254 398 207 367 239 335Z" fill="url(#oldfox-muzzle)" />
          <path d="M402 295 341 309 302 373 350 398 396 367 366 335Z" fill="#B7754F" />
          <path d="M207 367 254 398 302 444 244 411Z" fill="#B65F32" />
          <path d="M396 367 350 398 302 444 360 410Z" fill="#733A26" />
          <path d="M254 398 302 390 350 398 302 444Z" fill="url(#oldfox-chin)" />
          <path d="M278 365 302 357 327 365 302 390Z" fill="#1C1C20" />
          <path d="M278 365 302 357 327 365 302 372Z" fill="#493329" />
          <path d="M211 263 268 283 244 298 221 283Z" fill="#281E1C" />
          <path d="M393 263 336 283 359 298 383 283Z" fill="#211B1B" />
          <path d="M223 277 254 285 238 288Z" fill="#FFE2A5" />
          <path d="M381 277 350 285 366 288Z" fill="#F5C681" />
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

      <g class="front-orbit" fill="none" transform="rotate(-29 302 302)">
        <path d="M47 302a255 110 0 0 0 510 0" stroke="url(#oldfox-orbit)" stroke-width="1.1" />
        <path d="M63 302a239 104 0 0 0 478 0" stroke="#FFAD78" stroke-opacity=".11" stroke-width=".5" />
      </g>
      <g class="orbit-satellite">
        <circle cx="94" cy="405" r="12" fill="#FF904D" opacity=".28" filter="url(#oldfox-soft-glow)" />
        <circle cx="94" cy="405" r="3" fill="#FFBF8D" />
        <circle cx="94" cy="405" r="7" fill="none" stroke="#FFB576" stroke-opacity=".35" />
      </g>
      <g class="scene-stars" fill="#D3DAE8">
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
.fox-scene {
  --fox-yaw: 0deg;
  --fox-pitch: 0deg;
  position: relative;
  width: 100%;
  aspect-ratio: 1;
  isolation: isolate;
  -webkit-tap-highlight-color: transparent;
}

.fox-universe {
  display: block;
  width: 100%;
  height: 100%;
  overflow: visible;
}

.fox-perspective {
  transform-origin: 302px 290px;
  transform: perspective(900px) rotateX(var(--fox-pitch)) rotateY(var(--fox-yaw));
  transition: transform var(--dur-slow) var(--ease-out);
}

.fox-sculpture {
  animation: fox-levitate 8s ease-in-out infinite;
}

.orbit-satellite {
  transform-origin: 302px 302px;
  animation: fox-orbit-drift 14s ease-in-out infinite;
}

.is-idle .fox-sculpture,
.is-idle .orbit-satellite {
  animation-play-state: paused;
}

@keyframes fox-levitate {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-9px); }
}

@keyframes fox-orbit-drift {
  0%, 100% { transform: rotate(0deg); opacity: .65; }
  50% { transform: rotate(-8deg); opacity: 1; }
}

@media (prefers-reduced-motion: reduce) {
  .fox-sculpture, .orbit-satellite { animation: none; }
  .fox-perspective { transform: none; transition: none; }
}
</style>
