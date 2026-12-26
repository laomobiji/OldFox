<script setup lang="ts">
/** 用户账户中心 · 密码与设备会话 */
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { userDelete, userPost } from '../../api/userHttp'
import { useI18n } from '../../composables/useI18n'
import { useUserCenter } from '../../composables/useUserCenter'
import { useUserAuthStore } from '../../stores/userAuth'
import BaseEmpty from '../../components/base/BaseEmpty.vue'
import BaseLoadingAnnounce from '../../components/base/BaseLoadingAnnounce.vue'

const router = useRouter()
const userAuth = useUserAuthStore()
const { t } = useI18n()
const { sessions, message, loading, ensureLoaded, refresh, logout } = useUserCenter()

const currentPassword = ref('')
const newPassword = ref('')

async function changePassword() {
  try {
    await userPost('/api/v1/user/auth/password', {
      current_password: currentPassword.value,
      new_password: newPassword.value,
    })
    currentPassword.value = newPassword.value = ''
    message.value = t('user.center.msgPasswordChanged')
    await logout()
    await router.push('/user/login')
  } catch (e) {
    message.value = e instanceof Error ? e.message : String(e)
  }
}

async function revokeSession(s: any) {
  const id = s.id || s.session_id
  if (!id || !window.confirm(t('user.center.confirmRevoke'))) return
  try {
    await userDelete(`/api/v1/user/sessions/${id}`)
    if (id === userAuth.sessionId) {
      await logout()
      await router.push('/user/login')
      return
    }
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
    <header>
      <h1 class="text-2xl font-bold text-[var(--ink-strong)]">{{ t('nav.user.security') }}</h1>
      <p class="mt-1 text-sm text-[var(--ink-3)]">{{ t('user.center.securityTitle') }}</p>
    </header>

    <BaseLoadingAnnounce v-if="loading" />

    <section class="card" :aria-label="t('user.center.securityTitle')">
      <div class="card-head">
        <h2 class="card-title">{{ t('user.center.securityTitle') }}</h2>
      </div>
      <form class="grid gap-3 p-4 sm:grid-cols-3" @submit.prevent="changePassword">
        <input
          v-model="currentPassword"
          required
          type="password"
          class="field"
          :aria-label="t('user.center.currentPassword')"
          autocomplete="current-password"
          :placeholder="t('user.center.currentPassword')"
        />
        <input
          v-model="newPassword"
          required
          type="password"
          class="field"
          :aria-label="t('user.center.newPassword')"
          autocomplete="new-password"
          minlength="8"
          :placeholder="t('user.center.newPassword')"
        />
        <button type="submit" class="btn btn-ghost">
          {{ t('user.center.changePassword') }}
        </button>
      </form>
    </section>

    <section class="flex flex-col gap-3" :aria-label="t('user.center.sessionsTitle')">
      <h2 class="text-lg font-semibold text-[var(--ink-strong)]">{{ t('user.center.sessionsTitle') }}</h2>
      <article v-for="s in sessions" :key="s.id || s.session_id" class="card">
        <div class="flex flex-wrap items-start justify-between gap-3 p-4">
          <div class="min-w-0">
            <p class="text-sm text-[var(--ink-strong)]">
              {{ s.device || s.user_agent || s.ip || s.id || JSON.stringify(s) }}
            </p>
            <p class="mt-1 text-xs text-[var(--ink-3)]">
              {{ s.created_at_text || s.created_at || s.last_seen_at || '' }}
            </p>
          </div>
          <button
            v-if="s.id || s.session_id"
            type="button"
            class="btn btn-quiet btn-sm is-danger"
            @click="revokeSession(s)"
          >
            {{ t('user.center.revoke') }}
          </button>
        </div>
      </article>
      <BaseEmpty v-if="!sessions.length && !loading" :text="t('user.center.noSessions')" />
    </section>
  </section>
</template>
