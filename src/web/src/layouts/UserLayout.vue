<script setup lang="ts">
/** 用户端账户中心外壳：桌面侧栏 + 移动端横向导航，与后台控制台物理隔离 */
import { computed, onMounted } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ArrowLeft, LayoutDashboard, LogOut } from 'lucide-vue-next';
import { userNav } from '../config/nav';
import { APP_NAME, APP_NAME_EN } from '../config/version';
import { useI18n } from '../composables/useI18n';
import { useRouteFocus } from '../composables/useRouteFocus';
import { useUserCenter } from '../composables/useUserCenter';
import { useAuthStore } from '../stores/auth';
import { useUserAuthStore } from '../stores/userAuth';
import SkipLink from '../components/base/SkipLink.vue';

const route = useRoute();
const router = useRouter();
const { t } = useI18n();
const adminAuth = useAuthStore();
const userAuth = useUserAuthStore();
const { profile, message, ensureLoaded, logout } = useUserCenter();
useRouteFocus();

const username = computed(
  () => profile.value?.user?.username || profile.value?.username || userAuth.user?.username || '',
);
const initial = computed(() => (username.value || 'U').slice(0, 1).toUpperCase());

function isActive(path: string) {
  if (path === '/user') return route.path === '/user' || route.path === '/user/';
  return route.path === path || route.path.startsWith(`${path}/`);
}

async function onLogout() {
  await logout();
  await router.push('/user/login');
}

onMounted(() => {
  if (!adminAuth.isAuthenticated) adminAuth.restoreSession();
  void ensureLoaded();
});
</script>

<template>
  <div class="ul">
    <SkipLink />

    <!-- ═══ 桌面侧边导航 ═══ -->
    <aside class="ul-rail">
      <RouterLink to="/" class="ul-brand" :aria-label="t('brand.name')">
        <img src="/favicon.svg" class="ul-logo" alt="" />
        <span class="ul-brand-text">
          <span class="ul-brand-name">
            {{ APP_NAME }} <span class="ul-brand-accent">{{ APP_NAME_EN }}</span>
          </span>
          <span class="ul-brand-sub">{{ t('nav.user.center') }}</span>
        </span>
      </RouterLink>

      <nav class="ul-nav" :aria-label="t('nav.user.menu')">
        <RouterLink
          v-for="item in userNav"
          :key="item.key"
          :to="item.path"
          class="ul-item"
          :class="{ 'is-active': isActive(item.path) }"
          :aria-current="isActive(item.path) ? 'page' : undefined"
        >
          <component :is="item.icon" :size="16" class="ul-item-icon" aria-hidden="true" />
          <span class="ul-item-text">{{ t(item.labelKey) }}</span>
        </RouterLink>
      </nav>

      <div class="ul-foot">
        <div v-if="username" class="ul-user">
          <span class="ul-avatar" aria-hidden="true">{{ initial }}</span>
          <span class="ul-username">{{ username }}</span>
        </div>
        <RouterLink to="/" class="ul-item">
          <ArrowLeft :size="16" class="ul-item-icon" aria-hidden="true" />
          <span class="ul-item-text">{{ t('nav.user.backToWorkbench') }}</span>
        </RouterLink>
        <RouterLink v-if="adminAuth.isAuthenticated" to="/admin/agent" class="ul-item">
          <LayoutDashboard :size="16" class="ul-item-icon" aria-hidden="true" />
          <span class="ul-item-text">{{ t('nav.user.adminConsole') }}</span>
        </RouterLink>
        <button type="button" class="ul-item ul-item-danger" @click="onLogout">
          <LogOut :size="16" class="ul-item-icon" aria-hidden="true" />
          <span class="ul-item-text">{{ t('nav.user.logout') }}</span>
        </button>
      </div>
    </aside>

    <!-- ═══ 主工位 ═══ -->
    <div class="ul-stage">
      <header class="ul-topbar aq-topbar">
        <RouterLink to="/" class="ul-brand" :aria-label="t('brand.name')">
          <img src="/favicon.svg" class="ul-logo" alt="" />
          <span class="ul-brand-name">
            {{ APP_NAME }} <span class="ul-brand-accent">{{ APP_NAME_EN }}</span>
          </span>
        </RouterLink>
        <div class="ul-top-actions">
          <RouterLink to="/" class="ul-back">
            <ArrowLeft :size="15" aria-hidden="true" />
            <span class="hidden sm:inline">{{ t('nav.user.backToWorkbench') }}</span>
          </RouterLink>
          <button
            type="button"
            class="ul-icon-btn"
            :title="t('nav.user.logout')"
            :aria-label="t('nav.user.logout')"
            @click="onLogout"
          >
            <LogOut :size="15" aria-hidden="true" />
          </button>
        </div>
      </header>

      <nav class="ul-mobile-nav" :aria-label="t('nav.user.menu')">
        <RouterLink
          v-for="item in userNav"
          :key="item.key"
          :to="item.path"
          class="ul-chip"
          :class="{ 'is-active': isActive(item.path) }"
          :aria-current="isActive(item.path) ? 'page' : undefined"
        >
          <component :is="item.icon" :size="15" aria-hidden="true" />
          <span>{{ t(item.labelKey) }}</span>
        </RouterLink>
      </nav>

      <main id="main-content" tabindex="-1" class="ul-main outline-none">
        <p v-if="message" role="status" class="ul-message">{{ message }}</p>
        <div class="ul-content">
          <router-view />
        </div>
      </main>
    </div>
  </div>
</template>

<style scoped>
.ul {
  display: flex;
  min-height: 100svh;
  width: 100%;
  background-color: transparent;
  color: var(--ds-color-text-secondary);
}

/* ══ 侧边导航 ══ */
.ul-rail {
  display: none;
  flex-direction: column;
  flex-shrink: 0;
  width: 224px;
  position: sticky;
  top: 0;
  align-self: flex-start;
  height: 100svh;
  border-right: 1px solid var(--ds-glass-border);
  background-color: var(--ds-glass-bg);
  box-shadow: inset 0 1px 0 var(--ds-edge-highlight);
}
@media (min-width: 768px) {
  .ul-rail {
    display: flex;
  }
}

.ul-brand {
  display: flex;
  align-items: center;
  gap: var(--ds-space-2);
  height: var(--h-topbar);
  padding: 0 var(--ds-space-3);
  flex-shrink: 0;
  text-decoration: none;
}
.ul-logo {
  width: 28px;
  height: 28px;
  border-radius: var(--r-ctl);
  flex-shrink: 0;
}
.ul-brand-text {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  min-width: 0;
}
.ul-brand-name {
  font-size: var(--text-sm);
  font-weight: 600;
  letter-spacing: var(--track-title);
  color: var(--ds-color-text-primary);
  white-space: nowrap;
}
.ul-brand-accent {
  color: var(--ds-color-brand);
}
.ul-brand-sub {
  font-size: var(--text-4xs);
  letter-spacing: var(--track-label);
  color: var(--ds-color-text-placeholder);
  white-space: nowrap;
}

.ul-nav {
  flex: 1;
  padding: var(--ds-space-4) var(--ds-space-2);
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  overflow-y: auto;
}

.ul-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: var(--sp-4);
  width: 100%;
  height: var(--h-lg);
  padding: 0 var(--ds-space-3);
  border: 1px solid transparent;
  border-radius: var(--r-ctl);
  background-color: transparent;
  color: var(--ds-color-text-description);
  font-family: inherit;
  font-size: var(--text-xs);
  font-weight: 500;
  text-align: left;
  text-decoration: none;
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease-out),
    color var(--dur-fast) var(--ease-out),
    border-color var(--dur-fast) var(--ease-out);
}
.ul-item:hover {
  background-color: var(--ds-color-bg-hover);
  color: var(--ds-color-text-primary);
}
.ul-item.is-active {
  background-color: var(--astra-brand-bg);
  color: var(--ds-color-text-primary);
  font-weight: 600;
  border-color: var(--astra-brand-line);
}
.ul-item-icon {
  flex-shrink: 0;
  opacity: 0.72;
}
.ul-item.is-active .ul-item-icon {
  opacity: 1;
  color: var(--ds-color-brand);
}
.ul-item-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ul-item-danger:hover {
  background-color: var(--down-bg);
  color: var(--down);
}

.ul-foot {
  flex-shrink: 0;
  padding: var(--ds-space-3) var(--ds-space-2);
  border-top: 1px solid var(--ds-color-border-subtle);
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
}
.ul-user {
  display: flex;
  align-items: center;
  gap: var(--sp-4);
  padding: var(--ds-space-2) var(--ds-space-3);
  margin-bottom: var(--ds-space-1);
  border-radius: var(--r-ctl);
  background-color: var(--ds-color-bg-surface-2);
}
.ul-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: var(--r-pill);
  background-color: var(--astra-brand-bg);
  color: var(--ds-color-brand);
  font-size: var(--text-xs);
  font-weight: 600;
  flex-shrink: 0;
}
.ul-username {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ds-color-text-primary);
}

/* ══ 主工位 ══ */
.ul-stage {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
}

.ul-topbar {
  position: sticky;
  top: 0;
  z-index: var(--z-header);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--ds-space-2);
  height: var(--h-topbar);
  padding: 0 var(--ds-space-4);
  flex-shrink: 0;
}
@media (min-width: 768px) {
  .ul-topbar {
    display: none;
  }
}
.ul-top-actions {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}
.ul-back {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-2);
  height: var(--h-md);
  padding: 0 var(--ds-space-2);
  border-radius: var(--r-ctl);
  color: var(--ds-color-text-description);
  font-size: var(--text-xs);
  text-decoration: none;
  transition: background-color var(--dur-fast) var(--ease-out),
    color var(--dur-fast) var(--ease-out);
}
.ul-back:hover {
  background-color: var(--ds-color-bg-hover);
  color: var(--ds-color-text-primary);
}
.ul-icon-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: var(--h-md);
  height: var(--h-md);
  border: 1px solid transparent;
  border-radius: var(--r-ctl);
  background: transparent;
  color: var(--ds-color-text-description);
  cursor: pointer;
  flex-shrink: 0;
  transition: background-color var(--dur-fast) var(--ease-out),
    color var(--dur-fast) var(--ease-out),
    border-color var(--dur-fast) var(--ease-out);
}
.ul-icon-btn:hover {
  background-color: var(--ds-btn-ghost-hover-bg);
  border-color: var(--ds-btn-ghost-hover-border);
  color: var(--ds-color-text-primary);
}

/* 移动端横向子导航：无抽屉/遮罩，避免焦点陷阱与滚动锁定 */
.ul-mobile-nav {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  padding: var(--ds-space-2) var(--ds-space-4) var(--ds-space-3);
  overflow-x: auto;
  border-bottom: 1px solid var(--ds-color-border-subtle);
  scrollbar-width: none;
}
.ul-mobile-nav::-webkit-scrollbar {
  display: none;
}
@media (min-width: 768px) {
  .ul-mobile-nav {
    display: none;
  }
}
.ul-chip {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-2);
  flex-shrink: 0;
  height: var(--h-lg);
  padding: 0 var(--ds-space-3);
  border: 1px solid var(--ds-color-border-subtle);
  border-radius: var(--r-pill);
  color: var(--ds-color-text-description);
  font-size: var(--text-xs);
  font-weight: 500;
  text-decoration: none;
  white-space: nowrap;
  transition: background-color var(--dur-fast) var(--ease-out),
    color var(--dur-fast) var(--ease-out),
    border-color var(--dur-fast) var(--ease-out);
}
.ul-chip:hover {
  background-color: var(--ds-color-bg-hover);
  color: var(--ds-color-text-primary);
}
.ul-chip.is-active {
  background-color: var(--astra-brand-bg);
  border-color: var(--astra-brand-line);
  color: var(--ds-color-text-primary);
  font-weight: 600;
}

.ul-main {
  flex: 1 0 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
  padding: var(--ds-space-4) var(--ds-space-4) var(--ds-space-5);
}
@media (min-width: 768px) {
  .ul-main {
    padding: var(--ds-space-5);
  }
}
.ul-message {
  max-width: 960px;
  width: 100%;
  margin: 0 auto var(--ds-space-4);
  padding: var(--ds-space-3);
  border: 1px solid var(--ds-color-border-subtle);
  border-radius: var(--r-ctl);
  background-color: var(--ds-color-bg-surface-2);
  color: var(--ds-color-text-primary);
  font-size: var(--text-sm);
  white-space: pre-wrap;
}
.ul-content {
  flex: 1;
  min-height: 0;
  max-width: 960px;
  width: 100%;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: var(--ds-space-5);
}
</style>
