<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserAuthStore } from '../../stores/userAuth'
import { useI18n } from '../../composables/useI18n'

const route = useRoute()
const router = useRouter()
const auth = useUserAuthStore()
const { t } = useI18n()
const isRegister = computed(() => route.path === '/user/register')
const username = ref('')
const password = ref('')
const email = ref('')
const error = ref('')
const busy = ref(false)
async function submit() {
  error.value = ''
  busy.value = true
  try {
    await auth.authenticate(isRegister.value ? 'register' : 'login', { username: username.value, password: password.value, ...(isRegister.value && email.value ? { email: email.value } : {}) })
    await router.push('/user')
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally { busy.value = false }
}
</script>

<template>
  <main class="min-h-screen grid place-items-center bg-[var(--surface-1)] px-5 py-10 text-[var(--ink-strong)]">
    <form class="w-full max-w-md rounded-2xl border border-[var(--line)] bg-[var(--surface-0)] p-8 shadow-xl" @submit.prevent="submit">
      <RouterLink to="/" class="text-sm text-[var(--ink-3)]">← OldFox</RouterLink>
      <h1 class="mt-5 text-2xl font-bold">{{ isRegister ? t('user.auth.titleRegister') : t('user.auth.titleLogin') }}</h1>
      <p class="mt-2 text-sm text-[var(--ink-3)]">{{ t('user.auth.subtitle') }}</p>
      <label class="mt-6 block text-sm">{{ t('user.auth.username') }}<input v-model="username" required autocomplete="username" spellcheck="false" class="mt-2 w-full rounded-lg border border-[var(--line)] bg-transparent px-3 py-2.5" /></label>
      <label v-if="isRegister" class="mt-4 block text-sm">{{ t('user.auth.email') }}<input v-model="email" type="email" autocomplete="email" spellcheck="false" class="mt-2 w-full rounded-lg border border-[var(--line)] bg-transparent px-3 py-2.5" /></label>
      <label class="mt-4 block text-sm">{{ t('user.auth.password') }}<input v-model="password" required type="password" autocomplete="current-password" class="mt-2 w-full rounded-lg border border-[var(--line)] bg-transparent px-3 py-2.5" /></label>
      <p v-if="error" role="alert" class="mt-4 text-sm text-red-500">{{ error }}</p>
      <button type="submit" :disabled="busy" class="mt-6 w-full rounded-lg bg-[var(--ds-color-brand)] px-4 py-3 font-semibold text-white disabled:opacity-60">{{ busy ? t('user.auth.busy') : (isRegister ? t('user.auth.submitRegister') : t('user.auth.submitLogin')) }}</button>
      <p class="mt-5 text-center text-sm text-[var(--ink-3)]">{{ isRegister ? t('user.auth.haveAccount') : t('user.auth.noAccount') }} <RouterLink class="text-[var(--ds-color-brand)]" :to="isRegister ? '/user/login' : '/user/register'">{{ isRegister ? t('user.auth.toLogin') : t('user.auth.createAccount') }}</RouterLink></p>
    </form>
  </main>
</template>
