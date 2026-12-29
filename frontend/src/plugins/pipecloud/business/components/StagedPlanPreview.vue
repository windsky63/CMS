<script setup>
import LoadFailure from '../../../../platform/LoadFailure.vue'
import { computed, ref, watch } from 'vue'
import { useDisplay } from 'vuetify'
import DataVTable from './DataVTable.vue'
import { t } from '../services/pipecloudState'

const props = defineProps({
  stage: { type: Object, default: null },
  preview: { type: Object, default: () => ({}) },
  columns: { type: Array, default: () => [] },
  title: { type: String, required: true },
  saveLabel: { type: String, required: true },
  emptyText: { type: String, default: '' },
  loading: { type: Boolean, default: false },
  error: { type: String, default: '' },
  saving: { type: Boolean, default: false },
  groupByType: { type: Boolean, default: false },
})

const emit = defineEmits(['preview-file', 'change-sheet', 'save'])
const { smAndDown: isMobile } = useDisplay()
const mobileFilePickerOpen = ref(false)

function formatPlanDate(value) {
  const text = String(value || '').trim()
  const compact = text.replaceAll('-', '')
  return compact.length === 8
    ? `${compact.slice(0, 4)}-${compact.slice(4, 6)}-${compact.slice(6)}`
    : (text || t('unselected'))
}

const fileGroups = computed(() => {
  const groups = new Map()
  const files = [...(props.stage?.files || [])].sort((left, right) => {
    const dateOrder = String(left.planDate || '').localeCompare(String(right.planDate || ''))
    if (dateOrder) return dateOrder
    return String(left.name || '').localeCompare(String(right.name || ''), 'zh-CN')
  })
  files.forEach((file) => {
    const rawDate = String(file.planDate || '').trim()
    const key = rawDate || 'undated'
    if (!groups.has(key)) groups.set(key, { key, date: formatPlanDate(rawDate), files: [] })
    groups.get(key).files.push(file)
  })
  return Array.from(groups.values()).map((group) => {
    const types = new Map()
    group.files.forEach((file) => {
      const type = String(file.planType || file.planName || file.planKey || '').trim() || '-'
      if (!types.has(type)) types.set(type, { type, files: [] })
      types.get(type).files.push(file)
    })
    return { ...group, typeGroups: Array.from(types.values()) }
  })
})

const selectedPath = computed(() => props.preview?.file?.path || '')
const expandedDates = ref([])

function toggleDate(key) {
  expandedDates.value = expandedDates.value.includes(key)
    ? expandedDates.value.filter(value => value !== key)
    : [...expandedDates.value, key]
}

watch(fileGroups, (groups) => {
  const keys = groups.map((group) => group.key)
  expandedDates.value = expandedDates.value.filter((key) => keys.includes(key))
  if (!expandedDates.value.length && keys.length) {
    expandedDates.value = [keys.at(-1)]
  }
}, { immediate: true })

function typeIcon(type) {
  const text = String(type || '')
  if (text.includes('防腐') || text.includes('corrosion')) return 'mdi-shield-check-outline'
  if (text.includes('下料') || text.includes('cutting')) return 'mdi-content-cut'
  if (text.includes('焊接') || text.includes('welding')) return 'mdi-flash-outline'
  return 'mdi-folder-outline'
}

function selectPreviewFile(file) {
  emit('preview-file', file)
  mobileFilePickerOpen.value = false
}
const previewKey = computed(() => [
  props.preview?.file?.sourceKey || props.preview?.file?.path || 'empty',
  props.preview?.sheet || '',
  props.columns.length,
  props.preview?.rows?.length || 0,
].join(':'))
</script>

<template>
  <div v-if="stage" class="staged-plan-preview">
    <div class="preview-head">
      <div>
        <h2>{{ title }}</h2>
        <span>{{ t('pendingStagedFiles', { count: stage.files?.length || 0 }) }}</span>
      </div>
      <v-btn
        color="primary"
        prepend-icon="mdi-content-save-outline"
        :loading="saving"
        :disabled="!stage.token || saving || loading"
        data-tour="commit-plan" @click="emit('save')"
      >
        {{ saveLabel }}
      </v-btn>
    </div>

    <div class="preview-browser">
      <button
        v-if="isMobile"
        class="mobile-preview-file-picker"
        type="button"
        :aria-expanded="mobileFilePickerOpen"
        @click="mobileFilePickerOpen = !mobileFilePickerOpen"
      >
        <v-icon icon="mdi-file-tree-outline" size="20" />
        <span>
          <strong>{{ preview.file?.displayName || preview.file?.name || t('selectPendingPlanFile') }}</strong>
          <small>{{ t('pendingStagedFiles', { count: stage.files?.length || 0 }) }}</small>
        </span>
        <v-icon :icon="mobileFilePickerOpen ? 'mdi-chevron-up' : 'mdi-chevron-down'" size="20" />
      </button>

      <div v-show="!isMobile || mobileFilePickerOpen" class="preview-files">
        <div v-if="fileGroups.length" class="date-panels">
          <section v-for="group in fileGroups" :key="group.key">
            <button type="button" class="date-toggle" :aria-expanded="expandedDates.includes(group.key)" @click="toggleDate(group.key)">
              <v-icon :icon="expandedDates.includes(group.key)?'mdi-chevron-down':'mdi-chevron-right'" size="18"/>
              <div class="date-title">
                <strong>{{ group.date }}</strong>
                <span>{{ t('pendingStagedFiles', { count: group.files.length }) }}</span>
              </div>
            </button>
            <div v-if="expandedDates.includes(group.key)">
              <div class="date-files">
                <section
                  v-for="(typeGroup, typeIndex) in group.typeGroups"
                  :key="`${group.key}:${typeGroup.type}`"
                  :class="['type-group', { 'has-divider': typeIndex > 0 }]"
                >
                  <div v-if="groupByType" class="type-title">
                    <v-icon :icon="typeIcon(typeGroup.type)" size="15" />
                    <span>{{ typeGroup.type }}</span>
                    <small>{{ typeGroup.files.length }}</small>
                  </div>
                  <button
                    v-for="file in typeGroup.files"
                    :key="file.sourceKey || file.path"
                    :class="['file-button', { 'is-active': selectedPath === file.path }]"
                    type="button"
                    @click="selectPreviewFile(file)"
                  >
                    <span class="file-icon"><v-icon icon="mdi-file-excel-outline" size="19" /></span>
                    <span class="file-copy">
                      <strong>{{ file.displayName || file.name }}</strong>
                      <small v-if="file.displayName && file.displayName !== file.name">{{ file.name }}</small>
                    </span>
                    <v-icon class="file-arrow" icon="mdi-chevron-right" size="17" />
                  </button>
                </section>
              </div>
            </div>
          </section>
        </div>
        <div v-else class="preview-empty">{{ t('noPendingStagedPlans') }}</div>
      </div>

      <div class="preview-data">
        <v-progress-linear v-if="loading" indeterminate color="primary" height="2" />
        <div v-if="preview.sheets?.length" class="preview-tabs">
          <v-tabs
            :model-value="preview.sheet"
            color="primary"
            @update:model-value="emit('change-sheet', $event)"
          >
            <v-tab v-for="sheet in preview.sheets" :key="sheet" :value="sheet">{{ sheet }}</v-tab>
          </v-tabs>
        </div>
        <div v-if="preview.file" class="library-meta">
          <span>{{ preview.file.displayName || preview.file.name || t('unselected') }}</span>
          <template v-if="!isMobile">
            <span>{{ t('currentSheet') }}：{{ preview.sheet || t('unselected') }}</span>
            <span>{{ t('totalRows') }}：{{ preview.total || 0 }}</span>
            <span>{{ t('columnCount') }}：{{ preview.columns?.length || 0 }}</span>
          </template>
        </div>
        <LoadFailure v-if="error" :message="error" :retry="() => emit('change-sheet', preview.sheet)" />
        <DataVTable
          v-else-if="preview.file"
          :key="previewKey"
          :records="preview.rows || []"
          :columns="columns"
          :height="420"
          :empty-text="loading ? t('loading') : (emptyText || t('currentSheetNoData'))"
          filterable
        />
        <div v-else class="preview-empty">{{ t('selectPendingPlanFile') }}</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.staged-plan-preview {
  display: grid;
  gap: 12px;
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}

.preview-head {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
}

.preview-head > div {
  display: grid;
  gap: 3px;
}

.preview-head h2 {
  margin: 0;
  color: var(--strong);
  font-size: 16px;
}

.preview-head span,
.date-title span {
  color: var(--muted);
  font-size: 12px;
}

.preview-browser {
  display: grid;
  grid-template-columns: minmax(280px, 340px) minmax(0, 1fr);
  gap: 18px;
  align-items: stretch;
  height: clamp(280px, 52vh, 480px);
  min-width: 0;
}

.mobile-preview-file-picker {
  display: grid;
  grid-template-columns: 22px minmax(0, 1fr) 22px;
  gap: 9px;
  align-items: center;
  width: 100%;
  min-height: 54px;
  padding: 9px 11px;
  border: 1px solid color-mix(in srgb, var(--primary) 42%, var(--line));
  border-radius: 8px;
  background: color-mix(in srgb, var(--primary) 7%, var(--panel));
  color: var(--primary);
  font: inherit;
  text-align: left;
}

.mobile-preview-file-picker > span {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.mobile-preview-file-picker strong,
.mobile-preview-file-picker small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mobile-preview-file-picker strong {
  color: var(--strong);
  font-size: 13px;
}

.mobile-preview-file-picker small {
  color: var(--muted);
  font-size: 11px;
}

.preview-files,
.preview-data {
  min-width: 0;
}

.preview-files {
  height: 100%;
  padding: 10px;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-gutter: stable;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: color-mix(in srgb, var(--soft) 82%, var(--panel));
}

.date-panels {
  display: grid;
  gap: 8px;
  width: 100%;
}

.date-toggle{width:100%;display:flex;align-items:center;gap:8px;text-align:left;border-radius:6px;padding:10px}
.date-toggle:hover,.date-toggle[aria-expanded=true]{background:var(--panel-soft);color:rgb(var(--v-theme-primary))}
.date-files{padding:10px}

.date-title,
.date-files,
.type-group {
  display: grid;
  gap: 8px;
}

.date-title {
  gap: 2px;
}

.date-title strong {
  color: var(--strong);
  font-size: 14px;
  letter-spacing: .01em;
}

.type-group.has-divider {
  padding-top: 10px;
  border-top: 1px solid var(--line);
}

.type-title {
  display: grid;
  grid-template-columns: 18px minmax(0, 1fr) auto;
  align-items: center;
  color: var(--muted);
  font-size: 12px;
  font-weight: 800;
}

.type-title small {
  display: grid;
  min-width: 22px;
  height: 20px;
  place-items: center;
  border-radius: 999px;
  background: color-mix(in srgb, #2563eb 10%, var(--panel));
  color: rgb(var(--v-theme-primary));
  font-size: 10px;
}

.file-button {
  appearance: none;
  display: grid;
  position: relative;
  grid-template-columns: 34px minmax(0, 1fr) 18px;
  gap: 9px;
  align-items: center;
  width: 100%;
  min-height: 56px;
  padding: 9px 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel);
  color: var(--text);
  text-align: left;
  cursor: pointer;
  transition: border-color .16s ease, background .16s ease, box-shadow .16s ease, transform .16s ease;
}

.file-button:hover,
.file-button.is-active {
  border-color: #7da4ff;
  background: color-mix(in srgb, #2563eb 9%, var(--panel));
  color: rgb(var(--v-theme-primary));
  box-shadow: 0 5px 15px rgba(var(--v-theme-primary), .12);
  transform: translateX(2px);
}

.file-icon {
  display: grid;
  width: 34px;
  height: 34px;
  place-items: center;
  border-radius: 7px;
  background: color-mix(in srgb, #16a34a 10%, var(--panel));
  color: #15803d;
}

.file-copy {
  display: grid;
  gap: 3px;
  min-width: 0;
}

.file-copy strong,
.file-copy small {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-copy strong {
  color: var(--strong);
  font-size: 13px;
  font-weight: 700;
}

.file-copy small {
  color: var(--muted);
  font-size: 11px;
}

.file-arrow {
  color: var(--muted);
  transition: transform .16s ease;
}

.file-button:hover .file-arrow,
.file-button.is-active .file-arrow {
  color: rgb(var(--v-theme-primary));
  transform: translateX(2px);
}

.preview-data {
  display: grid;
  grid-template-rows: auto auto minmax(0, 1fr);
  gap: 10px;
  min-height: 0;
  overflow: auto;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--panel);
  box-shadow: 0 4px 16px rgba(15, 23, 42, .04);
}

.preview-tabs {
  min-width: 0;
  overflow-x: auto;
}

.preview-empty {
  display: grid;
  min-height: 220px;
  place-items: center;
  border: 1px dashed var(--line);
  border-radius: 6px;
  color: var(--muted);
  font-size: 13px;
}

@media (max-width: 820px) {
  .preview-browser {
    grid-template-columns: minmax(0, 1fr);
    height: auto;
  }

  .preview-files {
    height: auto;
    max-height: min(380px, 52vh);
  }

  .preview-data {
    min-height: 360px;
  }

  .preview-head > .v-btn {
    width: 100%;
  }
}
</style>
