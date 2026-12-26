<script setup lang="ts">
/** 用户账户中心 · 个人资料 */
import { computed, onMounted } from 'vue'
import { useI18n } from '../../composables/useI18n'
import { useUserCenter } from '../../composables/useUserCenter'
import BaseLoadingAnnounce from '../../components/base/BaseLoadingAnnounce.vue'

const { t } = useI18n()
const { profile, loading, ensureLoaded } = useUserCenter()

const user = computed(() => profile.value?.user || profile.value || null)
const notSet = computed(() => t('user.center.profileNotSet'))

onMounted(() => {
  void ensureLoaded()
})
</script>

<template>
  <section class="flex flex-col gap-4">
    <header>
      <h1 class="text-2xl font-bold text-[var(--ink-strong)]">{{ t('nav.user.profile') }}</h1>
    </header>

    <BaseLoadingAnnounce v-if="loading" />

    <section v-if="user" class="card" :aria-label="t('nav.user.profile')">
      <dl>
        <div class="kv-row">
          <dt class="text-sm text-[var(--ink-3)]">{{ t('user.center.profileUsername') }}</dt>
          <dd class="text-sm text-[var(--ink-strong)]">{{ user.username || notSet }}</dd>
        </div>
        <div class="kv-row">
          <dt class="text-sm text-[var(--ink-3)]">{{ t('user.center.profileEmail') }}</dt>
          <dd class="text-sm text-[var(--ink-strong)]">{{ user.email || notSet }}</dd>
        </div>
        <div class="kv-row">
          <dt class="text-sm text-[var(--ink-3)]">{{ t('user.center.profileUserId') }}</dt>
          <dd class="num font-mono text-sm text-[var(--ink-strong)]">{{ user.id ?? notSet }}</dd>
        </div>
        <div class="kv-row">
          <dt class="text-sm text-[var(--ink-3)]">{{ t('user.center.profileStatus') }}</dt>
          <dd>
            <span class="badge" :class="user.enabled === false ? 'badge-warn' : 'badge-up'">
              {{ user.enabled === false ? t('user.center.profileDisabled') : t('user.center.profileActive') }}
            </span>
          </dd>
        </div>
        <div class="kv-row">
          <dt class="text-sm text-[var(--ink-3)]">{{ t('user.center.profileCreatedAt') }}</dt>
          <dd class="text-sm text-[var(--ink-strong)]">{{ user.created_at || notSet }}</dd>
        </div>
        <div class="kv-row">
          <dt class="text-sm text-[var(--ink-3)]">{{ t('user.center.profileLastLogin') }}</dt>
          <dd class="text-sm text-[var(--ink-strong)]">{{ user.last_login_at || notSet }}</dd>
        </div>
        <div class="kv-row">
          <dt class="text-sm text-[var(--ink-3)]">{{ t('user.center.profileRiskVersion') }}</dt>
          <dd class="text-sm text-[var(--ink-strong)]">
            {{ profile?.risk_disclosure_version || user.risk_accepted_version || notSet }}
          </dd>
        </div>
      </dl>
    </section>
  </section>
</template>
