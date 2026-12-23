<script setup lang="ts">
/** 移动端底部标签栏 */
import { useRoute, useRouter } from 'vue-router';
import { computed } from 'vue';
import { publicTabs } from '../../config/nav';
import { useI18n } from '../../composables/useI18n';

const route = useRoute();
const router = useRouter();
const { t } = useI18n();
const activeKey = computed(() => (route.meta?.tab as string) || 'trading');
</script>

<template>
  <nav
    class="mobile-tabbar fixed inset-x-0 bottom-0 z-[var(--z-header)] border-t md:hidden"
    aria-label="mobile primary"
  >
    <div class="mx-auto flex max-w-md items-stretch justify-around">
      <button type="button"
        v-for="tab in publicTabs"
        :key="tab.key"
        class="relative flex flex-1 cursor-pointer flex-col items-center gap-0.5 py-1.5 text-2xs font-medium transition-colors"
        :class="
          activeKey === tab.key ? 'text-[var(--accent)]' : 'text-[var(--ink-2)] hover:text-[var(--ink-1)]'
        "
        :aria-current="activeKey === tab.key ? 'page' : undefined"
        @click="router.push(tab.path)"
      >
        <span
          class="absolute inset-x-4 top-0 h-0.5 rounded-full bg-[var(--accent)] transition-[transform,opacity] duration-200 origin-center"
          :class="activeKey === tab.key ? 'opacity-100 scale-x-100' : 'opacity-0 scale-x-0'"
          aria-hidden="true"
        />
        <component :is="tab.icon" class="h-[18px] w-[18px]" />
        <span>{{ t(tab.labelKey) }}</span>
      </button>
    </div>
  </nav>
</template>
