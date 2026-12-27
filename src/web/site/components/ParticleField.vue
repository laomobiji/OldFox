<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

/**
 * 首屏粒子背景：缓慢漂浮、邻近连线，并响应指针产生排斥与高亮。
 * 尊重 prefers-reduced-motion：仅绘制一帧静态星点。
 */
const canvas = ref<HTMLCanvasElement | null>(null)

interface Particle {
  x: number
  y: number
  vx: number
  vy: number
  radius: number
  alpha: number
  hue: 'orange' | 'white' | 'mint'
  phase: number
}

const POINTER_RADIUS = 150
const LINK_DISTANCE = 120

let ctx: CanvasRenderingContext2D | null = null
let particles: Particle[] = []
let width = 0
let height = 0
let rafId = 0
let lastTime = 0
let running = false
let reduceMotion = false
let inView = true
let motionQuery: MediaQueryList | null = null
let observer: IntersectionObserver | undefined
let resizeObserver: ResizeObserver | undefined
let pointer = { x: -9999, y: -9999, active: false }

function randomBetween(min: number, max: number) {
  return min + Math.random() * (max - min)
}

function buildParticles() {
  const area = width * height
  const count = Math.max(28, Math.min(96, Math.round(area / 14000)))
  particles = Array.from({ length: count }, () => {
    const roll = Math.random()
    const hue: Particle['hue'] = roll > 0.82 ? 'orange' : roll > 0.74 ? 'mint' : 'white'
    return {
      x: Math.random() * width,
      y: Math.random() * height,
      vx: randomBetween(-0.16, 0.16),
      vy: randomBetween(-0.14, 0.14),
      radius: hue === 'orange' ? randomBetween(1, 2.2) : randomBetween(0.6, 1.6),
      alpha: randomBetween(0.25, 0.75),
      hue,
      phase: Math.random() * Math.PI * 2,
    }
  })
}

function resize() {
  const el = canvas.value
  if (!el) return
  const parent = el.parentElement
  if (!parent) return
  const rect = parent.getBoundingClientRect()
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  width = Math.max(1, rect.width)
  height = Math.max(1, rect.height)
  el.width = Math.floor(width * dpr)
  el.height = Math.floor(height * dpr)
  el.style.width = `${width}px`
  el.style.height = `${height}px`
  ctx = el.getContext('2d')
  ctx?.setTransform(dpr, 0, 0, dpr, 0, 0)
  buildParticles()
  if (reduceMotion) draw(0)
}

const hueColor = {
  orange: '255, 122, 74',
  white: '226, 232, 244',
  mint: '120, 214, 173',
}

function draw(dt: number) {
  if (!ctx) return
  ctx.clearRect(0, 0, width, height)

  const step = Math.min(dt, 32) / 16.667

  for (const p of particles) {
    p.phase += 0.01 * step
    if (!reduceMotion) {
      p.x += p.vx * step
      p.y += p.vy * step

      if (p.x < -10) p.x = width + 10
      if (p.x > width + 10) p.x = -10
      if (p.y < -10) p.y = height + 10
      if (p.y > height + 10) p.y = -10

      if (pointer.active) {
        const dx = p.x - pointer.x
        const dy = p.y - pointer.y
        const dist = Math.hypot(dx, dy)
        if (dist < POINTER_RADIUS && dist > 0.001) {
          const force = (1 - dist / POINTER_RADIUS) * 1.15
          p.x += (dx / dist) * force * step
          p.y += (dy / dist) * force * step
        }
      }
    }

    let boost = 0
    if (pointer.active) {
      const d = Math.hypot(p.x - pointer.x, p.y - pointer.y)
      if (d < POINTER_RADIUS) boost = (1 - d / POINTER_RADIUS) * 0.9
    }

    const pulse = 0.72 + Math.sin(p.phase) * 0.28
    const alpha = Math.min(1, p.alpha * pulse + boost)
    const rgb = hueColor[p.hue]

    if (boost > 0.12) {
      ctx.beginPath()
      ctx.arc(p.x, p.y, p.radius * (2.4 + boost * 2), 0, Math.PI * 2)
      ctx.fillStyle = `rgba(${rgb}, ${0.12 * boost})`
      ctx.fill()
    }

    ctx.beginPath()
    ctx.arc(p.x, p.y, p.radius, 0, Math.PI * 2)
    ctx.fillStyle = `rgba(${rgb}, ${alpha})`
    ctx.fill()
  }

  // 邻近粒子连线
  for (let i = 0; i < particles.length; i++) {
    const a = particles[i]
    if (!a) continue
    for (let j = i + 1; j < particles.length; j++) {
      const b = particles[j]
      if (!b) continue
      const dx = a.x - b.x
      const dy = a.y - b.y
      const distSq = dx * dx + dy * dy
      if (distSq > LINK_DISTANCE * LINK_DISTANCE) continue
      const dist = Math.sqrt(distSq)
      const opacity = (1 - dist / LINK_DISTANCE) * 0.22
      ctx.beginPath()
      ctx.moveTo(a.x, a.y)
      ctx.lineTo(b.x, b.y)
      ctx.strokeStyle = `rgba(255, 138, 92, ${opacity})`
      ctx.lineWidth = 0.6
      ctx.stroke()
    }
  }

  // 指针附近到粒子的连线，增强交互手感
  if (pointer.active) {
    for (const p of particles) {
      const dx = p.x - pointer.x
      const dy = p.y - pointer.y
      const dist = Math.hypot(dx, dy)
      if (dist > POINTER_RADIUS || dist < 0.001) continue
      const opacity = (1 - dist / POINTER_RADIUS) * 0.28
      ctx.beginPath()
      ctx.moveTo(pointer.x, pointer.y)
      ctx.lineTo(p.x, p.y)
      ctx.strokeStyle = `rgba(255, 122, 74, ${opacity})`
      ctx.lineWidth = 0.7
      ctx.stroke()
    }
  }
}

function loop(now: number) {
  if (!running) return
  const dt = now - lastTime
  lastTime = now
  draw(dt)
  rafId = requestAnimationFrame(loop)
}

function start() {
  if (running || reduceMotion) return
  running = true
  lastTime = performance.now()
  rafId = requestAnimationFrame(loop)
}

function stop() {
  running = false
  cancelAnimationFrame(rafId)
}

function handlePointerMove(event: PointerEvent) {
  if (event.pointerType === 'touch') return
  const el = canvas.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  pointer = {
    x: event.clientX - rect.left,
    y: event.clientY - rect.top,
    active: true,
  }
}

function handlePointerLeave() {
  pointer = { x: -9999, y: -9999, active: false }
}

function handleVisibility() {
  if (document.hidden) stop()
  else if (inView) start()
}

function handleMotionChange() {
  reduceMotion = motionQuery?.matches ?? false
  handlePointerLeave()
  if (reduceMotion) {
    stop()
    draw(0)
  } else if (inView && !document.hidden) {
    start()
  }
}

onMounted(() => {
  motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
  reduceMotion = motionQuery.matches
  motionQuery.addEventListener('change', handleMotionChange)

  resize()

  const parent = canvas.value?.parentElement
  if (parent) {
    parent.addEventListener('pointermove', handlePointerMove)
    parent.addEventListener('pointerleave', handlePointerLeave)
  }

  if (typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => resize())
    if (canvas.value) resizeObserver.observe(canvas.value)
  } else {
    window.addEventListener('resize', resize)
  }

  if (typeof IntersectionObserver !== 'undefined' && canvas.value) {
    observer = new IntersectionObserver(([entry]) => {
      inView = entry?.isIntersecting ?? true
      if (inView) start()
      else stop()
    })
    observer.observe(canvas.value)
  } else {
    start()
  }

  if (reduceMotion) draw(0)
  document.addEventListener('visibilitychange', handleVisibility)
})

onBeforeUnmount(() => {
  stop()
  motionQuery?.removeEventListener('change', handleMotionChange)
  observer?.disconnect()
  resizeObserver?.disconnect()
  window.removeEventListener('resize', resize)
  document.removeEventListener('visibilitychange', handleVisibility)
  const parent = canvas.value?.parentElement
  if (parent) {
    parent.removeEventListener('pointermove', handlePointerMove)
    parent.removeEventListener('pointerleave', handlePointerLeave)
  }
})
</script>

<template>
  <canvas ref="canvas" class="particle-field" aria-hidden="true"></canvas>
</template>
