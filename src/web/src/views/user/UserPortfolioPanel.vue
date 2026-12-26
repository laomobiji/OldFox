<script setup lang="ts">
/** 用户账户中心 · 交易账户与持仓挂单入口 */
import { onMounted, ref } from 'vue'
import { userDelete, userGet, userPost, userPut } from '../../api/userHttp'
import { useI18n } from '../../composables/useI18n'
import { useUserCenter } from '../../composables/useUserCenter'
import BaseEmpty from '../../components/base/BaseEmpty.vue'
import BaseLoadingAnnounce from '../../components/base/BaseLoadingAnnounce.vue'

const { t } = useI18n()
const { profile, accounts, message, loading, ensureLoaded, refresh } = useUserCenter()

const accountName = ref('')
const exchange = ref('gate')
const apiKey = ref('')
const apiSecret = ref('')
const passphrase = ref('')
const mode = ref<'demo' | 'live'>('demo')

async function addAccount() {
  if (!profile.value?.risk_accepted) {
    message.value = t('user.center.msgNeedRisk')
    return
  }
  try {
    await userPost('/api/v1/user/trading-accounts', {
      name: accountName.value,
      venue: exchange.value,
      environment: mode.value,
      api_key: apiKey.value,
      secret_key: apiSecret.value,
      passphrase: passphrase.value,
    })
    accountName.value = apiKey.value = apiSecret.value = passphrase.value = ''
    message.value = t('user.center.msgAccountBound')
    await refresh()
  } catch (e) {
    message.value = e instanceof Error ? e.message : String(e)
  }
}

async function toggleAccount(a: any) {
  try {
    await userPut(`/api/v1/user/trading-accounts/${a.id}`, { enabled: !(a.enabled ?? a.is_enabled) })
    await refresh()
  } catch (e) {
    message.value = e instanceof Error ? e.message : String(e)
  }
}

async function removeAccount(a: any) {
  if (!window.confirm(t('user.center.confirmRemove'))) return
  try {
    await userDelete(`/api/v1/user/trading-accounts/${a.id}`)
    await refresh()
  } catch (e) {
    message.value = e instanceof Error ? e.message : String(e)
  }
}

async function testConnection(a: any) {
  try {
    const result = await userPost(`/api/v1/user/trading-accounts/${a.id}/test-connection`, {})
    message.value = JSON.stringify(result)
  } catch (e) {
    message.value = e instanceof Error ? e.message : String(e)
  }
}

async function snapshot(a: any) {
  try {
    message.value = JSON.stringify(await userGet(`/api/v1/user/trading-accounts/${a.id}/snapshot`), null, 2)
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
      <h1 class="text-2xl font-bold text-[var(--ink-strong)]">{{ t('nav.user.portfolio') }}</h1>
      <p class="mt-1 text-sm text-[var(--ink-3)]">{{ t('user.center.bindHint') }}</p>
    </header>

    <BaseLoadingAnnounce v-if="loading" />

    <section class="card" :aria-label="t('user.center.bindTitle')">
      <div class="card-head">
        <h2 class="card-title">{{ t('user.center.bindTitle') }}</h2>
      </div>
      <form class="grid gap-3 p-4 sm:grid-cols-2" @submit.prevent="addAccount">
        <input
          v-model="accountName"
          class="field"
          :aria-label="t('user.center.accountName')"
          :placeholder="t('user.center.accountNamePlaceholder')"
          autocomplete="off"
          spellcheck="false"
        />
        <select v-model="exchange" class="field" :aria-label="t('user.center.venue')">
          <option value="gate">Gate</option>
          <option value="binance">Binance</option>
          <option value="okx">OKX</option>
        </select>
        <select v-model="mode" class="field" :aria-label="t('user.center.mode')">
          <option value="demo">{{ t('user.center.modeDemo') }}</option>
          <option value="live">{{ t('user.center.modeLive') }}</option>
        </select>
        <input
          v-model="apiKey"
          class="field"
          :aria-label="t('user.center.apiKey')"
          placeholder="API Key"
          autocomplete="off"
          spellcheck="false"
        />
        <input
          v-model="apiSecret"
          type="password"
          class="field"
          :aria-label="t('user.center.apiSecret')"
          placeholder="API Secret"
          autocomplete="new-password"
        />
        <input
          v-model="passphrase"
          type="password"
          class="field"
          :aria-label="t('user.center.passphrase')"
          :placeholder="t('user.center.passphrase')"
          autocomplete="new-password"
        />
        <button
          type="submit"
          class="btn btn-primary sm:col-span-2"
          :disabled="!profile?.risk_accepted || loading"
        >
          {{ t('user.center.bindSubmit') }}
        </button>
      </form>
    </section>

    <section class="flex flex-col gap-3" :aria-label="t('user.center.accountsTitle')">
      <h2 class="text-lg font-semibold text-[var(--ink-strong)]">{{ t('user.center.accountsTitle') }}</h2>
      <article v-for="a in accounts" :key="a.id" class="card">
        <div class="flex flex-wrap items-center justify-between gap-3 p-4">
          <div class="flex flex-wrap items-center gap-2">
            <strong class="text-[var(--ink-strong)]">{{ a.name || a.venue || a.id }}</strong>
            <span class="badge" :class="a.environment === 'live' ? 'badge-down' : 'badge-info'">
              {{ a.environment === 'live' ? t('user.center.modeLive') : t('user.center.modeDemo') }}
            </span>
            <span class="text-xs text-[var(--ink-3)]">
              {{ (a.enabled ?? a.is_enabled) ? t('user.center.enabled') : t('user.center.disabled') }}
            </span>
          </div>
          <div class="flex flex-wrap gap-2">
            <button type="button" class="btn btn-ghost btn-sm" @click="toggleAccount(a)">
              {{ (a.enabled ?? a.is_enabled) ? t('user.center.disable') : t('user.center.enable') }}
            </button>
            <button type="button" class="btn btn-ghost btn-sm" @click="testConnection(a)">
              {{ t('user.center.testConnection') }}
            </button>
            <button type="button" class="btn btn-ghost btn-sm" @click="snapshot(a)">
              {{ t('user.center.snapshot') }}
            </button>
            <button type="button" class="btn btn-quiet btn-sm is-danger" @click="removeAccount(a)">
              {{ t('user.center.remove') }}
            </button>
          </div>
        </div>
        <p class="px-4 pb-4 text-xs text-[var(--ink-3)]">{{ t('user.center.keyWarning') }}</p>
      </article>
      <BaseEmpty v-if="!accounts.length && !loading" :text="t('user.center.noAccounts')" />
    </section>
  </section>
</template>
