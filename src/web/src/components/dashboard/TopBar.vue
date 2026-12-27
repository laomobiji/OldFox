<script setup lang="ts">
/** 工作台顶部导航栏：品牌标识、主工作台标签切换、运行状态与全局设置入口 */
import { computed, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import {
  Activity,
  BookOpen,
  ArrowUpCircle,
  ChevronDown,
  Gift,
  Github,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  UserRound,
} from 'lucide-vue-next';
import { publicTabs } from '../../config/nav';
import { editionState } from '../../config/edition';
import { APP_NAME, APP_NAME_EN, OFFICIAL_REPO } from '../../config/version';
import { useI18n } from '../../composables/useI18n';
import { useUi } from '../../composables/useUi';
import { usePopoverFocus } from '../../composables/usePopoverFocus';
import { useUpdateNotice } from '../../composables/useUpdateNotice';
import { useAuthStore } from '../../stores/auth';
import { useUserAuthStore } from '../../stores/userAuth';
import { trackEvent } from '../../utils/analytics';
import DataStatus from './DataStatus.vue';
import EditionSwitcher from './EditionSwitcher.vue';
import SettingsPopover from './SettingsPopover.vue';

defineProps<{
  /** 移动端抽屉是否已打开 */
  navExpanded?: boolean;
}>();

const emit = defineEmits<{
  (e: 'toggleSidebar'): void;
}>();

void emit;

const route = useRoute();
const router = useRouter();
const { t } = useI18n();
const { trajectoryOpen, rebateOpen } = useUi();
const { updateAvailable, behindCount } = useUpdateNotice();
const auth = useAuthStore();
const userAuth = useUserAuthStore();

const repoHref = computed(() => editionState.repo_url || OFFICIAL_REPO);
const strictPromo = computed(() => editionState.strict_promo_mode);
const showUpdate = computed(() => updateAvailable.value && !(auth.isAuthenticated && !auth.isSuperadmin));

async function logoutUser() {
  await userAuth.logout();
}

const activeTabKey = computed(() => {
  const tabKey = (route.meta?.tab as string) || 'trading';
  return tabKey;
});

const extraNavItems = computed(() => [
  { key: 'cockpit', labelKey: 'nav.cockpit', path: '/cockpit', icon: LayoutDashboard },
  { key: 'docs', labelKey: 'dash.shell.nav.docs', path: '/docs', icon: BookOpen },
]);

const menuItems = computed(() => [
  ...publicTabs.map((tab) => ({ key: tab.key, labelKey: tab.labelKey, path: tab.path, icon: tab.icon })),
  ...extraNavItems.value,
]);

const menuOpen = ref(false);
const menuTrigger = ref<HTMLElement | null>(null);
const menuPanel = ref<HTMLElement | null>(null);
const menuId = useId();

const { release: releaseMenuFocus } = usePopoverFocus(menuPanel, menuTrigger, menuOpen);

function onDocDown(e: MouseEvent) {
  const el = e.target as Node;
  if (menuOpen.value && !menuTrigger.value?.contains(el) && !menuPanel.value?.contains(el)) {
    menuOpen.value = false;
  }
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && menuOpen.value) menuOpen.value = false;
}

function onMenuKeydown(e: KeyboardEvent) {
  if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
  e.preventDefault();
  const items = Array.from(menuPanel.value?.querySelectorAll<HTMLElement>('a[role="menuitem"]') || []);
  if (!items.length) return;
  const current = items.indexOf(document.activeElement as HTMLElement);
  const next = e.key === 'ArrowDown'
    ? (current + 1) % items.length
    : (current <= 0 ? items.length - 1 : current - 1);
  items[next]?.focus();
}

function onResize() {
  if (window.innerWidth >= 1024) menuOpen.value = false;
}

watch(() => route.path, () => {
  menuOpen.value = false;
});

const scrolled = ref(false);
function onScroll() {
  scrolled.value = typeof window !== 'undefined' && window.scrollY > 0;
}

onMounted(() => {
  onScroll();
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('keydown', onKeydown);
  window.addEventListener('resize', onResize);
  document.addEventListener('mousedown', onDocDown);
  if (!auth.isAuthenticated) auth.restoreSession();
  if (!userAuth.isAuthenticated) userAuth.restoreSession();
});

onBeforeUnmount(() => {
  window.removeEventListener('scroll', onScroll);
  window.removeEventListener('keydown', onKeydown);
  window.removeEventListener('resize', onResize);
  document.removeEventListener('mousedown', onDocDown);
  releaseMenuFocus();
});
</script>

<template>
  <header
    class="sticky top-0 z-[60] aq-topbar min-h-16 sm:min-h-[72px] w-full shrink-0"
    :class="{ 'is-scrolled': scrolled }"
  >
    <div class="mx-auto flex h-16 sm:h-[72px] w-full max-w-[1440px] items-center justify-between gap-3 px-4 sm:px-6 xl:px-8">
      <!-- 左侧：品牌 Logo 与字标 + 窄桌面导航菜单 + 宽屏全量标签导航 -->
      <div class="flex items-center gap-4 min-w-0 flex-1 h-full">
        <div class="flex items-center gap-2.5 shrink-0">
          <RouterLink
            to="/"
            class="flex items-center gap-2 cursor-pointer no-underline transition-opacity hover:opacity-85 shrink-0"
            style="color: inherit"
            :aria-label="t('brand.name')"
          >
            <img src="/favicon.svg" alt="" class="h-8 w-8 xl:h-9 xl:w-9 rounded-lg shrink-0" />
            <span class="font-bold tracking-[-0.03em] text-base xl:text-lg whitespace-nowrap text-[var(--ink-strong)]">
              {{ APP_NAME }} <span class="text-[var(--ds-color-brand)]">{{ APP_NAME_EN }}</span>
            </span>
          </RouterLink>
          <div class="hidden xl:block shrink-0">
            <EditionSwitcher compact />
          </div>
        </div>

        <!-- 窄屏/平板/低宽度桌面：完整导航下拉菜单，所有入口一眼可见、大命中区可点 -->
        <div class="relative lg:hidden shrink-0">
          <button
            ref="menuTrigger"
            type="button"
            class="inline-flex h-9 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium cursor-pointer transition-colors bg-[var(--surface-2)] border-[var(--line-2)] text-[var(--ink-1)] hover:border-[var(--line-1)] hover:text-[var(--ink-strong)]"
            :class="menuOpen ? 'border-[var(--ds-color-brand)] text-[var(--ink-strong)]' : ''"
            :aria-expanded="menuOpen"
            aria-haspopup="menu"
            :aria-controls="menuOpen ? menuId : undefined"
            :aria-label="menuOpen ? t('dash.shell.nav.closeNav') : t('dash.shell.nav.openNav')"
            @click="menuOpen = !menuOpen"
          >
            <Menu class="h-4 w-4 shrink-0" aria-hidden="true" />
            <span class="hidden sm:inline">{{ t('dash.shell.nav.groupCore') }}</span>
            <ChevronDown
              class="h-3.5 w-3.5 shrink-0 opacity-70 transition-transform duration-150"
              :class="menuOpen ? 'rotate-180' : ''"
              aria-hidden="true"
            />
          </button>

          <Transition name="pop">
            <div
              v-if="menuOpen"
              :id="menuId"
              ref="menuPanel"
              tabindex="-1"
              role="menu"
              :aria-label="t('dash.shell.nav.groupCore')"
              class="float-panel absolute start-0 top-14 z-[var(--z-dialog)] w-60 max-w-[90vw] p-2 outline-none"
              @keydown="onMenuKeydown"
            >
              <RouterLink
                v-for="item in menuItems"
                :key="item.key"
                :to="item.path"
                role="menuitem"
                class="flex min-h-11 items-center gap-3 rounded-lg px-3 py-2 text-sm no-underline transition-colors hover:bg-[var(--surface-2)]"
                :class="(item.key === 'docs' ? route.path === '/docs' : item.key === 'cockpit' ? route.path === '/cockpit' : activeTabKey === item.key)
                  ? 'bg-[var(--surface-2)] text-[var(--ink-strong)] font-semibold'
                  : 'text-[var(--ink-1)]'"
                :aria-current="(item.key === 'docs' ? route.path === '/docs' : item.key === 'cockpit' ? route.path === '/cockpit' : activeTabKey === item.key) ? 'page' : undefined"
                @click="menuOpen = false"
              >
                <component :is="item.icon" class="h-4 w-4 shrink-0 opacity-75" aria-hidden="true" />
                <span>{{ t(item.labelKey) }}</span>
              </RouterLink>
            </div>
          </Transition>
        </div>

        <!-- 宽屏（≥1024px）：7 个导航项完整平铺，不依赖隐藏横向滚动 -->
        <nav class="hidden lg:flex items-center gap-0.5 xl:gap-1 min-w-0 flex-1 h-full overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden" aria-label="Main Navigation">
          <RouterLink
            v-for="tab in publicTabs"
            :key="tab.key"
            :to="tab.path"
            class="relative inline-flex items-center shrink-0 h-full px-2 xl:px-2.5 text-sm font-medium cursor-pointer transition-colors whitespace-nowrap no-underline"
            :class="activeTabKey === tab.key
              ? 'text-[var(--ink-strong)] font-semibold'
              : 'text-[var(--ink-3)] hover:text-[var(--ink-1)]'"
            :aria-current="activeTabKey === tab.key ? 'page' : undefined"
          >
            <span>{{ t(tab.labelKey) }}</span>
            <span
              class="absolute inset-x-2 bottom-3 h-0.5 rounded-full bg-[var(--ds-color-brand)] transition-[transform,opacity] duration-150 origin-center"
              :class="activeTabKey === tab.key ? 'opacity-100 scale-x-100' : 'opacity-0 scale-x-0'"
              aria-hidden="true"
            />
          </RouterLink>

          <RouterLink
            v-for="item in extraNavItems"
            :key="item.key"
            :to="item.path"
            class="relative inline-flex items-center shrink-0 h-full px-2 xl:px-2.5 text-sm font-medium cursor-pointer transition-colors whitespace-nowrap no-underline"
            :class="(item.key === 'docs' ? route.path === '/docs' : route.path === '/cockpit')
              ? 'text-[var(--ink-strong)] font-semibold'
              : 'text-[var(--ink-3)] hover:text-[var(--ink-1)]'"
            :aria-current="(item.key === 'docs' ? route.path === '/docs' : route.path === '/cockpit') ? 'page' : undefined"
          >
            <span>{{ item.key === 'docs' ? t('nav.actions.docs') : t(item.labelKey) }}</span>
            <span
              class="absolute inset-x-2 bottom-3 h-0.5 rounded-full bg-[var(--ds-color-brand)] transition-[transform,opacity] duration-150 origin-center"
              :class="(item.key === 'docs' ? route.path === '/docs' : route.path === '/cockpit') ? 'opacity-100 scale-x-100' : 'opacity-0 scale-x-0'"
              aria-hidden="true"
            />
          </RouterLink>
        </nav>
      </div>

      <!-- 右侧：运行状态 · 工具图标 · 账户与设置 -->
      <div class="flex items-center gap-2 shrink-0">
        <DataStatus class="hidden 2xl:flex rounded-md bg-[var(--surface-2)]/70 px-2.5 h-8 whitespace-nowrap" />

        <div class="flex items-center gap-1">
          <button
            v-if="!strictPromo"
            type="button"
            class="inline-flex h-9 w-9 2xl:w-auto items-center justify-center gap-1.5 rounded-lg border-0 px-0 2xl:px-2.5 text-xs font-medium cursor-pointer transition-colors bg-[var(--surface-2)]/70 2xl:bg-transparent text-[var(--ink-2)] hover:bg-[var(--surface-2)] hover:text-[var(--ink-strong)]"
            :title="t('dash.about.rebateModal.title')"
            :aria-label="t('dash.shell.rebateBtn')"
            @click="rebateOpen = true; trackEvent('rebate_modal_open', { placement: 'dashboard_topbar' })"
          >
            <Gift class="h-4 w-4 shrink-0 text-[var(--ink-3)]" aria-hidden="true" />
            <span class="hidden 2xl:inline">{{ t('dash.shell.rebateBtn') }}</span>
          </button>

          <!-- 远端新版本更新提醒 -->
          <button
            v-if="showUpdate"
            type="button"
            class="inline-flex h-8 items-center gap-1.5 rounded-lg border-0 px-2.5 text-3xs font-semibold cursor-pointer transition-colors bg-[var(--warn-bg)] text-[var(--warn)] hover:bg-[var(--surface-2)]"
            :title="t('dash.shell.updateTooltip', undefined, { n: behindCount })"
            @click="router.push('/admin/backup?tab=version')"
          >
            <ArrowUpCircle class="h-3.5 w-3.5" />
            <span class="hidden sm:inline">{{ t('dash.shell.updateAvailable') }}</span>
            <span class="num text-4xs font-mono">{{ behindCount }}</span>
          </button>

          <!-- 运行记录与决策轨迹入口 -->
          <button
            type="button"
            class="inline-flex h-9 w-9 2xl:w-auto items-center justify-center gap-1.5 rounded-lg border-0 px-0 2xl:px-2.5 text-xs font-medium cursor-pointer transition-colors bg-[var(--surface-2)]/70 2xl:bg-transparent text-[var(--ink-2)] hover:bg-[var(--surface-2)] hover:text-[var(--ink-strong)]"
            :title="t('dash.shell.trajectoryBtn')"
            :aria-label="t('dash.shell.trajectoryBtn')"
            @click="trajectoryOpen = true"
          >
            <Activity class="h-4 w-4 shrink-0 text-[var(--ink-3)]" aria-hidden="true" />
            <span class="hidden 2xl:inline">{{ t('dash.shell.trajectoryBtn') }}</span>
          </button>
        </div>

        <div class="flex items-center gap-1">
          <!-- 开源代码仓库 -->
          <a
            :href="repoHref"
            target="_blank"
            rel="noopener noreferrer"
            class="inline-flex h-9 w-9 items-center justify-center rounded-lg border-0 text-[var(--ink-3)] hover:bg-[var(--surface-2)] hover:text-[var(--ink-strong)] transition-colors"
            :title="t('dash.about.repo.visit')"
            :aria-label="t('dash.about.repo.visit')"
            @click="trackEvent('external_click', { target: 'github', placement: 'dashboard_topbar' })"
          >
            <Github class="h-4 w-4" aria-hidden="true" />
            <span class="sr-only">{{ t('common.opensInNewTab') }}</span>
          </a>

          <!-- 用户端入口：按登录态切换登录 / 账户中心 + 退出 -->
          <RouterLink
            v-if="!userAuth.isAuthenticated"
            to="/user/login"
            class="inline-flex h-9 items-center gap-1.5 rounded-lg px-2 text-sm text-[var(--ink-3)] hover:bg-[var(--surface-2)] hover:text-[var(--ink-strong)]"
            :aria-label="t('nav.user.login')"
          >
            <LogIn class="h-4 w-4 shrink-0" aria-hidden="true" />
            <span class="hidden sm:inline">{{ t('nav.user.login') }}</span>
          </RouterLink>
          <template v-else>
            <RouterLink
              to="/user"
              class="inline-flex h-9 items-center gap-1.5 rounded-lg px-2 text-sm text-[var(--ink-3)] hover:bg-[var(--surface-2)] hover:text-[var(--ink-strong)]"
              :aria-label="t('nav.user.center')"
            >
              <UserRound class="h-4 w-4 shrink-0" aria-hidden="true" />
              <span class="hidden xl:inline">{{ t('nav.user.center') }}</span>
            </RouterLink>
            <button
              type="button"
              class="inline-flex h-9 w-9 items-center justify-center rounded-lg border-0 bg-transparent text-[var(--ink-3)] hover:bg-[var(--surface-2)] hover:text-[var(--ink-strong)] transition-colors"
              :title="t('nav.user.logout')"
              :aria-label="t('nav.user.logout')"
              @click="logoutUser"
            >
              <LogOut class="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </template>

          <!-- 管理后台入口：仅管理员会话已登录时显示 -->
          <RouterLink
            v-if="auth.isAuthenticated"
            to="/admin/agent"
            class="hidden sm:inline-flex h-9 items-center gap-1.5 rounded-lg px-2 text-sm text-[var(--ink-3)] hover:bg-[var(--surface-2)] hover:text-[var(--ink-strong)]"
            :aria-label="t('nav.user.adminConsole')"
          >
            <LayoutDashboard class="h-4 w-4 shrink-0" aria-hidden="true" />
            <span class="hidden xl:inline">{{ t('nav.user.adminConsole') }}</span>
          </RouterLink>

          <!-- 偏好设置 -->
          <SettingsPopover />
        </div>
      </div>
    </div>

    <!-- 全宽三级熔断警示横幅（仅熔断触发时展示，不挤压顶栏导航） -->
    <DataStatus mode="banner" />
  </header>
</template>
