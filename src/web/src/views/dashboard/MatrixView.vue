<script setup lang="ts">
/** 实盘矩阵核心交易工位（资金概览、核心指标、主图表/持仓挂单及因子矩阵） */
import { computed, onMounted, ref } from 'vue';
import { useDashboardStore } from '../../stores/dashboard';
import DataGate from '../../components/dashboard/DataGate.vue';
import { symOf } from '../../utils/instId';
import { useI18n } from '../../composables/useI18n';

import KpiRibbon from '../../components/dashboard/KpiRibbon.vue';
import ChartWorkstation from '../../components/dashboard/ChartWorkstation.vue';
import PositionsOrdersPanel from '../../components/dashboard/PositionsOrdersPanel.vue';
import CouncilVerdictRail from '../../components/dashboard/CouncilVerdictRail.vue';
import FactorMatrix from '../../components/dashboard/FactorMatrix.vue';
import RadarDrawer from '../../components/dashboard/RadarDrawer.vue';

const store = useDashboardStore();
const { t } = useI18n();

const chart = ref<InstanceType<typeof ChartWorkstation> | null>(null);
const selectedCycle = ref<any>(null);

/** 初始选中：优先当前持仓，其次 BTC */
const initialSymbol = computed(() => {
  const p = store.positions[0];
  return p ? symOf(String(p.instId)) : 'BTC';
});

function pick(instId: string) {
  const sym = String(instId || '').split('-')[0].toUpperCase();
  if (sym) chart.value?.selectSymbol(sym);
}

onMounted(() => {
  // 仅管理员登录后可见可切换子账户；未登录/无权限时静默隐藏
  store.loadAccounts();
});
</script>

<template>
  <div class="w-full">
    <h1 class="sr-only">{{ t('dash.matrix.title') }}</h1>

    <DataGate>
      <!-- 多账户视图切换：主账户 = /api/all；子账户 = 按账户直连交易所快照 -->
      <div
        v-if="store.accounts.length"
        class="flex flex-wrap items-center gap-2.5 mb-4"
      >
        <label for="matrix-account-switch" class="text-3xs font-mono text-[var(--ink-3)]">
          {{ t('dash.matrix.accountView.label') }}
        </label>
        <select
          id="matrix-account-switch"
          class="h-8 rounded-md border-0 px-2.5 text-xs font-medium cursor-pointer transition-colors focus:outline-none focus:ring-1 focus:ring-[var(--ds-color-border-input-focus)]"
          style="background-color: var(--surface-2); color: var(--ink-1)"
          :value="store.selectedAccountId"
          :aria-label="t('dash.matrix.accountView.label')"
          @change="store.selectAccount(($event.target as HTMLSelectElement).value)"
        >
          <option value="">{{ t('dash.matrix.accountView.primary') }}</option>
          <option v-for="a in store.accounts" :key="a.id" :value="a.id">
            {{ a.name }} · {{ a.venue.toUpperCase() }} · {{ a.environment === 'live' ? t('dash.matrix.accountView.live') : t('dash.matrix.accountView.demo') }}
          </option>
        </select>
        <span v-if="store.accountContextLoading" class="text-3xs font-mono text-[var(--ink-3)]">
          {{ t('dash.matrix.accountView.loading') }}
        </span>
        <span v-else-if="store.accountContextError" role="alert" class="text-3xs font-mono text-[var(--warn)]">
          {{ store.accountContextError }}
        </span>
      </div>

      <!-- 无边框开放式 Portfolio Hero Strip -->
      <KpiRibbon />

      <!-- 舒展留白双区工作台：色调分层区块 + 大间距留白取代硬切线 -->
      <div class="space-y-6 mt-6">
        <div class="grid grid-cols-1 gap-6 xl:grid-cols-12 items-stretch">
          <div class="xl:col-span-8 flex flex-col min-h-[440px] xl:min-h-[660px]">
            <ChartWorkstation
              ref="chart"
              :initial-symbol="initialSymbol"
              :fill="true"
              chart-height="100%"
            />
          </div>
          <div class="xl:col-span-4 flex flex-col gap-5">
            <PositionsOrdersPanel class="flex-1" @pick-symbol="pick" />
            <CouncilVerdictRail class="shrink-0" @open-cycle="selectedCycle = $event" />
          </div>
        </div>

        <!-- 7 梯队微观结构因子矩阵（独立色调面板） -->
        <FactorMatrix @pick-symbol="pick" />
      </div>
    </DataGate>

    <!-- 决策白盒审计抽屉（支持从主屏 AI 裁决直达完整多席位辩论） -->
    <RadarDrawer :cycle="selectedCycle" @close="selectedCycle = null" />
  </div>
</template>
