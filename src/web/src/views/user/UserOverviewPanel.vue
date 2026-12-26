<script setup lang="ts">
/** 用户账户中心 · 我的账户概览 */
import { computed, onMounted } from 'vue'
import { userPost } from '../../api/userHttp'
import { useI18n } from '../../composables/useI18n'
import { useUserCenter } from '../../composables/useUserCenter'
import { userNav } from '../../config/nav'
import BaseStat from '../../components/base/BaseStat.vue'
import BaseLoadingAnnounce from '../../components/base/BaseLoadingAnnounce.vue'

const { t } = useI18n()
const { profile, accounts, notifications, sessions, message, loading, ensureLoaded, refresh } = useUserCenter()

const username = computed(
  () => profile.value?.user?.username || profile.value?.username || '',
)
const unreadCount = computed(() => notifications.value.filter((n) => !n.read).length)
const quickLinks = userNav.filter((item) => item.path !== '/user')

async function acknowledgeRisk() {
  try {
    await userPost('/api/v1/user/auth/risk-ack', {
      accepted: true,
      version: profile.value?.risk_disclosure_version,
    })
    await refresh()
  } catch (e) {
    message.value = e instanceof Error ? e.message : String(e)
  }
}

onMounted(() => {
  void ensureLoaded()
})
</script>

<template>
  <section class="flex flex-col gap-4">
    <header class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold text-[var(--ink-strong)]">{{ t('nav.user.overview') }}</h1>
        <p class="mt-1 text-sm text-[var(--ink-3)]">{{ username || t('user.center.overviewHint') }}</p>
      </div>
      <span
        v-if="profile"
        class="badge"
        :class="profile.risk_accepted ? 'badge-up' : 'badge-warn'"
      >
        {{ t('user.center.statRisk') }} · {{ profile.risk_accepted ? t('user.center.riskDone') : t('user.center.riskPending') }}
      </span>
    </header>

    <BaseLoadingAnnounce v-if="loading" />

    <div
      v-if="profile && !profile.risk_accepted"
      class="card"
      role="region"
      :aria-label="t('user.center.riskTitle')"
    >
      <div class="p-5">
        <h2 class="text-lg font-semibold text-[var(--ink-strong)]">{{ t('user.center.riskTitle') }}</h2>
        <p class="mt-2 text-sm text-[var(--ink-3)]">{{ t('user.center.riskBody') }}</p>
        <button type="button" class="btn btn-primary mt-3" @click="acknowledgeRisk">
          {{ t('user.center.riskAck') }}
        </button>
      </div>
    </div>

    <div class="grid gap-3 sm:grid-cols-3">
      <div class="card">
        <BaseStat :label="t('user.center.statAccounts')" :value="String(accounts.length)" />
      </div>
      <div class="card">
        <BaseStat
          :label="t('user.center.statNotices')"
          :value="unreadCount ? `${unreadCount} / ${notifications.length}` : String(notifications.length)"
        />
      </div>
      <div class="card">
        <BaseStat :label="t('user.center.statSessions')" :value="String(sessions.length)" />
      </div>
    </div>

    <section class="card" :aria-label="t('user.center.quickLinksTitle')">
      <div class="card-head">
        <h2 class="card-title">{{ t('user.center.quickLinksTitle') }}</h2>
      </div>
      <div class="grid gap-2 p-4 sm:grid-cols-2">
        <RouterLink
          v-for="item in quickLinks"
          :key="item.key"
          :to="item.path"
          class="btn btn-ghost justify-start"
        >
          <component :is="item.icon" :size="15" aria-hidden="true" />
          <span>{{ t(item.labelKey) }}</span>
        </RouterLink>
      </div>
    </section>
  </section>
</template>
