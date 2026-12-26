<script setup lang="ts">
/** 用户账户中心 · 通知列表 */
import { onMounted } from 'vue'
import { userPost } from '../../api/userHttp'
import { useI18n } from '../../composables/useI18n'
import { useUserCenter } from '../../composables/useUserCenter'
import BaseEmpty from '../../components/base/BaseEmpty.vue'
import BaseLoadingAnnounce from '../../components/base/BaseLoadingAnnounce.vue'

const { t } = useI18n()
const { notifications, message, loading, ensureLoaded, refresh } = useUserCenter()

async function markRead(n: any) {
  try {
    await userPost('/api/v1/user/notifications/read', { ids: n?.id ? [n.id] : null })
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
    <header class="flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-2xl font-bold text-[var(--ink-strong)]">{{ t('nav.user.notifications') }}</h1>
      <button
        type="button"
        class="btn btn-ghost btn-sm"
        :disabled="!notifications.length || loading"
        @click="markRead(null)"
      >
        {{ t('user.center.markAllRead') }}
      </button>
    </header>

    <BaseLoadingAnnounce v-if="loading" />

    <div v-if="notifications.length" class="flex flex-col gap-2">
      <article v-for="n in notifications" :key="n.id" class="card">
        <div class="flex flex-col gap-1 p-4">
          <div class="flex flex-wrap items-center gap-2">
            <p class="font-medium text-[var(--ink-strong)]">
              {{ n.title || n.message || n.content || t('user.center.noticeFallback') }}
            </p>
            <span v-if="n.read === false" class="badge badge-accent">{{ t('user.center.unread') }}</span>
          </div>
          <p v-if="n.body" class="text-sm text-[var(--ink-2)]">{{ n.body }}</p>
          <p class="text-xs text-[var(--ink-3)]">{{ n.created_at_text || n.created_at || '' }}</p>
          <div v-if="n.id && n.read === false">
            <button type="button" class="btn btn-quiet btn-sm" @click="markRead(n)">
              {{ t('user.center.markRead') }}
            </button>
          </div>
        </div>
      </article>
    </div>
    <BaseEmpty v-else-if="!loading" :text="t('user.center.noNotices')" />
  </section>
</template>
