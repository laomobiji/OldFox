<script setup lang="ts">
import { ref, watch } from 'vue';
import { Copy, Download, Shield } from 'lucide-vue-next';
import BaseDialog from '../../../components/base/BaseDialog.vue';
import { editionState } from '../../../config/edition';
import { useApi } from '../../../composables/useApi';
import { useI18n } from '../../../composables/useI18n';
import { useToast } from '../../../composables/useToast';
import type { PackageKind, VenueName } from './strategyHubLogic';

const props = defineProps<{
  open: boolean;
  kind: PackageKind;
  targetId: string;
  defaultName?: string;
}>();

const emit = defineEmits<{ (e: 'close'): void }>();

const { api } = useApi();
const { t } = useI18n();
const toast = useToast();

const name = ref('');
const version = ref('1.0.0');
const summary = ref('');
const style = ref('trend');
const riskTier = ref('balanced');
const tagsText = ref('');
const venues = ref<VenueName[]>([editionState.venue]);
const includePrompt = ref(true);
const includeCouncil = ref(false);
const includeRisk = ref(false);
const generating = ref(false);
const generatedJson = ref('');
const generatedFilename = ref('strategy.astra');

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      name.value = props.defaultName || '';
      version.value = '1.0.0';
      summary.value = '';
      style.value = props.kind === 'prompt' || props.kind === 'council' ? 'discretionary' : 'trend';
      riskTier.value = 'balanced';
      tagsText.value = '';
      venues.value = [editionState.venue];
      includePrompt.value = true;
      includeCouncil.value = false;
      includeRisk.value = false;
      generatedJson.value = '';
    }
  },
);

async function generateExport() {
  generating.value = true;
  try {
    const tags = tagsText.value
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    const res = await api('/api/v1/admin/strategy-hub/export', {
      method: 'POST',
      body: JSON.stringify({
        kind: props.kind,
        target_id: props.targetId,
        include_prompt: includePrompt.value,
        include_council: includeCouncil.value,
        include_advisory_risk: includeRisk.value,
        venues: venues.value,
        version: version.value.trim() || '1.0.0',
        metadata: {
          name: name.value.trim() || undefined,
          summary: summary.value.trim() || undefined,
          style: style.value,
          risk_tier: riskTier.value,
          tags,
        },
      }),
    }) as { filename: string; package: Record<string, unknown> };
    generatedFilename.value = res.filename || 'strategy.astra';
    generatedJson.value = JSON.stringify(res.package, null, 2);
  } catch (err) {
    toast.err(t('admin.strategy.actionFailed', undefined, { msg: err instanceof Error ? err.message : String(err) }));
  } finally {
    generating.value = false;
  }
}

function downloadFile() {
  if (!generatedJson.value) return;
  const blob = new Blob([generatedJson.value], { type: 'application/json;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = generatedFilename.value;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

async function copyJson() {
  if (!generatedJson.value || !navigator.clipboard) return;
  await navigator.clipboard.writeText(generatedJson.value);
  toast.ok(t('admin.strategy.hubExportCopiedToast'));
}
</script>

<template>
  <BaseDialog
    :open="open"
    :title="t('admin.strategy.hubExportTitle')"
    :desc="t('admin.strategy.hubExportDesc')"
    size="lg"
    @close="emit('close')"
  >
    <div class="hub-export-body">
      <div class="hub-safety-note">
        <Shield :size="14" class="shrink-0" />
        <span>{{ t('admin.strategy.hubExportSafetyNote') }}</span>
      </div>

      <div class="hub-grid">
        <label class="hub-field">
          <span class="hub-label">{{ t('admin.strategy.hubExportName') }}</span>
          <input v-model="name" class="field" maxlength="80" />
        </label>
        <label class="hub-field">
          <span class="hub-label">{{ t('admin.strategy.hubExportVersion') }}</span>
          <input v-model="version" class="field mono" maxlength="32" placeholder="1.0.0" />
        </label>
        <label class="hub-field hub-wide">
          <span class="hub-label">{{ t('admin.strategy.hubExportSummary') }}</span>
          <input v-model="summary" class="field" maxlength="240" />
        </label>
        <label class="hub-field">
          <span class="hub-label">{{ t('admin.strategy.hubExportStyle') }}</span>
          <select v-model="style" class="field" :aria-label="t('admin.strategy.hubExportStyle')">
            <option value="trend">trend</option>
            <option value="breakout">breakout</option>
            <option value="mean_reversion">mean_reversion</option>
            <option value="range">range</option>
            <option value="multi_factor">multi_factor</option>
            <option value="discretionary">discretionary</option>
            <option value="custom">custom</option>
          </select>
        </label>
        <label class="hub-field">
          <span class="hub-label">{{ t('admin.strategy.hubExportRiskTier') }}</span>
          <select v-model="riskTier" class="field" :aria-label="t('admin.strategy.hubExportRiskTier')">
            <option value="conservative">conservative</option>
            <option value="balanced">balanced</option>
            <option value="aggressive">aggressive</option>
            <option value="custom">custom</option>
          </select>
        </label>
        <label class="hub-field hub-wide">
          <span class="hub-label">{{ t('admin.strategy.hubExportTags') }}</span>
          <input v-model="tagsText" class="field" placeholder="btc, 4h, trend" />
        </label>
      </div>

      <div class="hub-field">
        <span class="hub-label">{{ t('admin.strategy.hubExportVenues') }}</span>
        <div class="hub-venue-row">
          <span class="badge mono">{{ editionState.venue.toUpperCase() }}</span>
        </div>
      </div>

      <div v-if="kind === 'strategy'" class="hub-options">
        <label class="hub-check">
          <input v-model="includePrompt" type="checkbox" />
          <span>{{ t('admin.strategy.hubExportIncludePrompt') }}</span>
        </label>
        <label class="hub-check">
          <input v-model="includeCouncil" type="checkbox" />
          <span>{{ t('admin.strategy.hubExportIncludeCouncil') }}</span>
        </label>
        <label class="hub-check">
          <input v-model="includeRisk" type="checkbox" />
          <span>{{ t('admin.strategy.hubExportIncludeRisk') }}</span>
        </label>
      </div>

      <div v-if="generatedJson" class="hub-field">
        <div class="hub-preview-actions">
          <span class="mono hub-label">{{ generatedFilename }}</span>
          <div class="hub-btn-group">
            <button type="button" class="btn btn-primary btn-sm" @click="downloadFile">
              <Download :size="14" />
              <span>{{ t('admin.strategy.hubExportDownloadBtn') }}</span>
            </button>
            <button type="button" class="btn btn-ghost btn-sm" @click="copyJson">
              <Copy :size="14" />
              <span>{{ t('admin.strategy.hubExportCopyBtn') }}</span>
            </button>
          </div>
        </div>
        <textarea :value="generatedJson" readonly class="field mono" rows="8" :aria-label="t('admin.strategy.hubExportTitle')" />
      </div>
    </div>

    <template #footer>
      <button type="button" class="btn btn-ghost btn-sm" @click="emit('close')">
        {{ t('common.close') }}
      </button>
      <button type="button" class="btn btn-primary btn-sm" :disabled="generating" @click="generateExport">
        {{ t('admin.strategy.hubExportGenerateBtn') }}
      </button>
    </template>
  </BaseDialog>
</template>

<style scoped>
.hub-export-body {
  display: grid;
  gap: var(--ds-space-3);
}
.hub-safety-note {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-2);
  padding: var(--sp-3) var(--ds-space-3);
  border-radius: var(--r-ctl);
  border: 1px solid var(--line-1);
  background: var(--surface-2);
  font-size: var(--text-xs);
  color: var(--ds-color-text-description);
}
.hub-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: var(--ds-space-3);
}
.hub-wide {
  grid-column: 1 / -1;
}
.hub-field {
  display: grid;
  gap: var(--sp-1);
}
.hub-label {
  font-size: var(--text-xs);
  color: var(--ds-color-text-description);
}
.hub-venue-row,
.hub-btn-group {
  display: flex;
  flex-wrap: wrap;
  gap: var(--ds-space-2);
  align-items: center;
}
.hub-options {
  display: grid;
  gap: var(--sp-2);
}
.hub-check {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  font-size: var(--text-xs);
}
.hub-preview-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: var(--sp-2);
}
</style>
