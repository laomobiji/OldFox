<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { userDelete, userGet, userPost, userPut } from '../../api/userHttp'
import { useUserAuthStore } from '../../stores/userAuth'
import { useI18n } from '../../composables/useI18n'

const router = useRouter()
const auth = useUserAuthStore()
const { t } = useI18n()
const profile = ref<any>(null)
const accounts = ref<any[]>([])
const notifications = ref<any[]>([])
const sessions = ref<any[]>([])
const accountName = ref('')
const exchange = ref('gate')
const apiKey = ref('')
const apiSecret = ref('')
const passphrase = ref('')
const mode = ref<'demo' | 'live'>('demo')
const currentPassword = ref('')
const newPassword = ref('')
const message = ref('')
const loading = ref(false)
async function refresh() {
  loading.value = true
  try {
    const [me, acc, notes, sess] = await Promise.all([
      userGet<any>('/api/v1/user/auth/me'), userGet<any>('/api/v1/user/trading-accounts'),
      userGet<any>('/api/v1/user/notifications'), userGet<any>('/api/v1/user/sessions'),
    ])
    profile.value = me
    accounts.value = Array.isArray(acc) ? acc : acc.items || acc.accounts || []
    notifications.value = Array.isArray(notes) ? notes : notes.items || notes.notifications || []
    sessions.value = Array.isArray(sess) ? sess : sess.items || sess.sessions || []
    auth.sessionId = sessions.value[0]?.id ?? null
  } catch (e) { message.value = e instanceof Error ? e.message : String(e) }
  finally { loading.value = false }
}
async function addAccount() {
  if (!profile.value?.risk_accepted) {
    message.value = t('user.center.msgNeedRisk')
    return
  }
  try {
    await userPost('/api/v1/user/trading-accounts', { name: accountName.value, venue: exchange.value, environment: mode.value, api_key: apiKey.value, secret_key: apiSecret.value, passphrase: passphrase.value })
    accountName.value = apiKey.value = apiSecret.value = passphrase.value = ''
    message.value = t('user.center.msgAccountBound')
    await refresh()
  } catch (e) { message.value = e instanceof Error ? e.message : String(e) }
}
async function toggleAccount(a: any) {
  try { await userPut(`/api/v1/user/trading-accounts/${a.id}`, { enabled: !(a.enabled ?? a.is_enabled) }); await refresh() }
  catch (e) { message.value = e instanceof Error ? e.message : String(e) }
}
async function removeAccount(a: any) {
  if (!window.confirm(t('user.center.confirmRemove'))) return
  try { await userDelete(`/api/v1/user/trading-accounts/${a.id}`); await refresh() }
  catch (e) { message.value = e instanceof Error ? e.message : String(e) }
}
async function testConnection(a: any) {
  try { const result = await userPost(`/api/v1/user/trading-accounts/${a.id}/test-connection`, {}); message.value = JSON.stringify(result); }
  catch (e) { message.value = e instanceof Error ? e.message : String(e) }
}
async function snapshot(a: any) {
  try { message.value = JSON.stringify(await userGet(`/api/v1/user/trading-accounts/${a.id}/snapshot`), null, 2) }
  catch (e) { message.value = e instanceof Error ? e.message : String(e) }
}
async function acknowledgeRisk() {
  try { await userPost('/api/v1/user/auth/risk-ack', { accepted: true, version: profile.value?.risk_disclosure_version }); await refresh() }
  catch (e) { message.value = e instanceof Error ? e.message : String(e) }
}
async function changePassword() {
  try {
    await userPost('/api/v1/user/auth/password', { current_password: currentPassword.value, new_password: newPassword.value })
    currentPassword.value = newPassword.value = ''
    message.value = t('user.center.msgPasswordChanged')
    await logout()
  } catch (e) { message.value = e instanceof Error ? e.message : String(e) }
}
async function revokeSession(s: any) {
  const id = s.id || s.session_id
  if (!id || !window.confirm(t('user.center.confirmRevoke'))) return
  try { await userDelete(`/api/v1/user/sessions/${id}`); if (id === auth.sessionId) { await logout(); return }; await refresh() }
  catch (e) { message.value = e instanceof Error ? e.message : String(e) }
}
async function markRead(n: any) {
  try { await userPost('/api/v1/user/notifications/read', { ids: n?.id ? [n.id] : null }); await refresh() }
  catch (e) { message.value = e instanceof Error ? e.message : String(e) }
}
async function logout() { await auth.logout(); await router.push('/user/login') }
onMounted(() => { if (!auth.token) auth.restoreSession(); void refresh() })
</script>

<template>
  <main class="mx-auto min-h-screen max-w-5xl px-5 py-8 text-[var(--ink-strong)]">
    <header class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <RouterLink to="/" class="text-sm text-[var(--ink-3)]">← OldFox</RouterLink>
        <h1 class="mt-3 text-3xl font-bold">{{ t('user.center.title') }}</h1>
        <p class="mt-1 text-sm text-[var(--ink-3)]">{{ profile?.user?.username || auth.user?.username }}</p>
      </div>
      <button type="button" class="rounded-lg border border-[var(--line)] px-4 py-2" @click="logout">
        {{ t('user.center.logout') }}
      </button>
    </header>

    <p v-if="message" role="status" class="my-4 whitespace-pre-wrap rounded-lg bg-[var(--surface-2)] p-3 text-sm">{{ message }}</p>

    <section v-if="profile && !profile.risk_accepted" class="my-5 rounded-xl border border-amber-500/40 bg-amber-500/10 p-5">
      <h2 class="font-semibold">{{ t('user.center.riskTitle') }}</h2>
      <p class="mt-2 text-sm">{{ t('user.center.riskBody') }}</p>
      <button type="button" class="mt-3 rounded-lg bg-amber-600 px-4 py-2 text-white" @click="acknowledgeRisk">
        {{ t('user.center.riskAck') }}
      </button>
    </section>

    <section class="mt-6 rounded-xl border border-[var(--line)] bg-[var(--surface-0)] p-5">
      <h2 class="text-xl font-semibold">{{ t('user.center.bindTitle') }}</h2>
      <p class="mt-1 text-sm text-[var(--ink-3)]">{{ t('user.center.bindHint') }}</p>
      <div class="mt-4 grid gap-3 sm:grid-cols-2">
        <input
          v-model="accountName"
          :aria-label="t('user.center.accountName')"
          :placeholder="t('user.center.accountNamePlaceholder')"
          autocomplete="off"
          spellcheck="false"
          class="rounded-lg border border-[var(--line)] bg-transparent px-3 py-2"
        />
        <select
          v-model="exchange"
          :aria-label="t('user.center.venue')"
          class="rounded-lg border border-[var(--line)] bg-transparent px-3 py-2"
        >
          <option value="gate">Gate</option>
          <option value="binance">Binance</option>
          <option value="okx">OKX</option>
        </select>
        <select
          v-model="mode"
          :aria-label="t('user.center.mode')"
          class="rounded-lg border border-[var(--line)] bg-transparent px-3 py-2"
        >
          <option value="demo">{{ t('user.center.modeDemo') }}</option>
          <option value="live">{{ t('user.center.modeLive') }}</option>
        </select>
        <input
          v-model="apiKey"
          :aria-label="t('user.center.apiKey')"
          placeholder="API Key"
          autocomplete="off"
          spellcheck="false"
          class="rounded-lg border border-[var(--line)] bg-transparent px-3 py-2"
        />
        <input
          v-model="apiSecret"
          type="password"
          :aria-label="t('user.center.apiSecret')"
          placeholder="API Secret"
          autocomplete="new-password"
          class="rounded-lg border border-[var(--line)] bg-transparent px-3 py-2"
        />
        <input
          v-model="passphrase"
          type="password"
          :aria-label="t('user.center.passphrase')"
          :placeholder="t('user.center.passphrase')"
          autocomplete="new-password"
          class="rounded-lg border border-[var(--line)] bg-transparent px-3 py-2"
        />
        <button
          type="button"
          :disabled="!profile?.risk_accepted || loading"
          class="rounded-lg bg-[var(--ds-color-brand)] px-4 py-2 font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"
          @click="addAccount"
        >
          {{ t('user.center.bindSubmit') }}
        </button>
      </div>
    </section>

    <section class="mt-6">
      <h2 class="text-xl font-semibold">{{ t('user.center.accountsTitle') }}</h2>
      <p v-if="loading" role="status" class="py-4 text-sm text-[var(--ink-3)]">{{ t('user.center.loading') }}</p>
      <div v-for="a in accounts" :key="a.id" class="mt-3 rounded-xl border border-[var(--line)] bg-[var(--surface-0)] p-4">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div>
            <strong>{{ a.name || a.label || a.exchange }} </strong>
            <span class="ml-2 rounded-full px-2 py-1 text-xs" :class="a.mode === 'live' || a.is_live ? 'bg-red-500/15 text-red-500' : 'bg-blue-500/15 text-blue-500'">{{ a.mode === 'live' || a.is_live ? t('user.center.modeLive') : t('user.center.modeDemo') }}</span>
            <span class="ml-2 text-xs text-[var(--ink-3)]">{{ (a.enabled ?? a.is_enabled) ? t('user.center.enabled') : t('user.center.disabled') }}</span>
          </div>
          <div class="flex flex-wrap gap-2">
            <button type="button" class="rounded border border-[var(--line)] px-3 py-1.5 text-sm" @click="toggleAccount(a)">{{ (a.enabled ?? a.is_enabled) ? t('user.center.disable') : t('user.center.enable') }}</button>
            <button type="button" class="rounded border border-[var(--line)] px-3 py-1.5 text-sm" @click="testConnection(a)">{{ t('user.center.testConnection') }}</button>
            <button type="button" class="rounded border border-[var(--line)] px-3 py-1.5 text-sm" @click="snapshot(a)">{{ t('user.center.snapshot') }}</button>
            <button type="button" class="rounded border border-red-500/40 px-3 py-1.5 text-sm text-red-500" @click="removeAccount(a)">{{ t('user.center.remove') }}</button>
          </div>
        </div>
        <p class="mt-2 text-xs text-[var(--ink-3)]">{{ t('user.center.keyWarning') }}</p>
      </div>
      <p v-if="!accounts.length && !loading" class="py-5 text-sm text-[var(--ink-3)]">{{ t('user.center.noAccounts') }}</p>
    </section>

    <section class="mt-6 rounded-xl border border-[var(--line)] bg-[var(--surface-0)] p-5">
      <h2 class="text-xl font-semibold">{{ t('user.center.securityTitle') }}</h2>
      <form class="mt-3 grid gap-3 sm:grid-cols-3" @submit.prevent="changePassword">
        <input
          v-model="currentPassword"
          required
          type="password"
          :aria-label="t('user.center.currentPassword')"
          autocomplete="current-password"
          :placeholder="t('user.center.currentPassword')"
          class="rounded-lg border border-[var(--line)] bg-transparent px-3 py-2"
        />
        <input
          v-model="newPassword"
          required
          type="password"
          :aria-label="t('user.center.newPassword')"
          autocomplete="new-password"
          minlength="8"
          :placeholder="t('user.center.newPassword')"
          class="rounded-lg border border-[var(--line)] bg-transparent px-3 py-2"
        />
        <button type="submit" class="rounded-lg border border-[var(--line)] px-4 py-2">
          {{ t('user.center.changePassword') }}
        </button>
      </form>
    </section>

    <section class="mt-6 grid gap-6 md:grid-cols-2">
      <div>
        <div class="flex items-center justify-between">
          <h2 class="text-xl font-semibold">{{ t('user.center.noticesTitle') }}</h2>
          <button type="button" class="text-sm text-[var(--ds-color-brand)]" @click="markRead(null)">{{ t('user.center.markAllRead') }}</button>
        </div>
        <article v-for="n in notifications" :key="n.id" class="mt-3 rounded-lg border border-[var(--line)] p-3">
          <p class="font-medium">{{ n.title || n.message || n.content || t('user.center.noticeFallback') }}</p>
          <p class="mt-1 text-xs text-[var(--ink-3)]">{{ n.created_at || '' }}</p>
          <button v-if="n.id" type="button" class="mt-2 text-xs text-[var(--ds-color-brand)]" @click="markRead(n)">{{ t('user.center.markRead') }}</button>
        </article>
        <p v-if="!notifications.length" class="mt-3 text-sm text-[var(--ink-3)]">{{ t('user.center.noNotices') }}</p>
      </div>
      <div>
        <h2 class="text-xl font-semibold">{{ t('user.center.sessionsTitle') }}</h2>
        <article v-for="s in sessions" :key="s.id || s.session_id" class="mt-3 rounded-lg border border-[var(--line)] p-3 text-sm">
          {{ s.device || s.user_agent || s.ip || s.id || JSON.stringify(s) }}
          <p class="mt-1 text-xs text-[var(--ink-3)]">{{ s.created_at || s.last_seen_at || '' }}</p>
          <button v-if="s.id || s.session_id" type="button" class="mt-2 text-xs text-red-500" @click="revokeSession(s)">{{ t('user.center.revoke') }}</button>
        </article>
        <p v-if="!sessions.length" class="mt-3 text-sm text-[var(--ink-3)]">{{ t('user.center.noSessions') }}</p>
      </div>
    </section>
  </main>
</template>
