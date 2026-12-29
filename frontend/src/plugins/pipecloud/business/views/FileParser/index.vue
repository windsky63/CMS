<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute } from '../../routing.js'
import { useDisplay } from 'vuetify'
import { confirmInitializationFile, fetchParserPreview, uploadInitializationFile } from '../../api/fileParser'
import FileParserHeader from './FileParserHeader.vue'
import DesignParser from './DesignParser.vue'
import DataVTable from '../../components/DataVTable.vue'
import FileUploadDropzone from '../../components/FileUploadDropzone.vue'
import UnsavedChangesDialog from '../../components/UnsavedChangesDialog.vue'
import InitializationImportDialog from './InitializationImportDialog.vue'
import { t, summary, loadSummary, loading as loadingProject } from '../../services/pipecloudState'
import { useApplication } from '../../../../../platform/applications'
import { libraries, libraryError, loadLibraries } from '../../services/weldLibraryState'
import LoadFailure from '../../../../../platform/LoadFailure.vue'
import { publishUiMessage } from '../../services/uiMessages'

const route = useRoute()
const { smAndDown: isMobile } = useDisplay()
const mobileProjectStatusOpen = ref(false)
const parsing = ref(false)
const confirming = ref(false)
const selectedFiles = ref([])
const parseError = ref('')
const result = ref(null)
const activePreviewSheet = ref('')
const activePreviewTable = ref('InitializationWeldRow')
const previewLoading = ref(false)
const { app } = useApplication()
const currentProject = computed(() => app.value && { ...app.value, ...summary.value })
const mode = ref(route.query.tab === 'parse' ? 'parse' : 'upload')
const unsavedChangesDialog = ref(null)
const initializationImportDialog = ref(null)
const uploadProgress = ref(null)

function notify(type, text) {
  publishUiMessage('file-parser', type, text)
}


function clearResult() {
  parseError.value = ''
  result.value = null
  activePreviewSheet.value = ''
  activePreviewTable.value = 'InitializationWeldRow'
  uploadProgress.value = null
}

async function confirmDiscardParserResult(text = t('parserUnsavedLeaveText')) {
  if (!hasUnconfirmedResult.value) return true
  return unsavedChangesDialog.value?.open({
    title: t('parserUnsavedTitle'),
    text,
    confirmText: t('continueDiscard'),
    color: 'warning',
  }) ?? true
}

const modeTitle = computed(() => (mode.value === 'parse' ? t('parseIdfPcf') : t('uploadInitializationData')))
const modeDescription = computed(() => (
  mode.value === 'parse'
    ? t('parseModeDescription')
    : t('uploadModeDescription')
))
const uploadProgressText = computed(() => uploadProgress.value?.phase === 'preparing'
  ? t('initializationUploadPreparing')
  : t('initializationUploadProgress'))
const parserActionsLocked = computed(() => parsing.value || confirming.value || previewLoading.value)
const hasUnconfirmedResult = computed(() => !!result.value?.artifactId && !result.value.confirmed)
const previewTables = computed(() => result.value?.preview?.tables || [])
const selectedPreviewTable = computed(() => previewTables.value.find(table => table.role === activePreviewTable.value) || previewTables.value[0])
const previewRows = computed(() => selectedPreviewTable.value?.rows || result.value?.preview?.rows || [])
const previewColumns = computed(() => selectedPreviewTable.value?.columns || result.value?.preview?.columns || [])
const previewTotal = computed(() => selectedPreviewTable.value?.total ?? result.value?.preview?.total ?? 0)
function tableColumns(columns) {
  return columns.map((column) => ({
    field: column,
    title: column || '-',
    width: Math.max(140, Math.min(String(column || '').length * 16 + 56, 280)),
  }))
}
const previewTableColumns = computed(() => tableColumns(previewColumns.value))
const previewSheets = computed(() => result.value?.preview?.sheets || [])
watch(previewTables, tables => {
  if (!tables.some(table => table.role === activePreviewTable.value)) {
    activePreviewTable.value = tables[0]?.role || 'InitializationWeldRow'
  }
})
const normalization = computed(() => result.value?.normalization || result.value?.preview?.normalization || null)
const canImportResult = computed(() => normalization.value?.canImport !== false)
const hasPreview = computed(() => previewColumns.value.length > 0)
const projectStatusColor = computed(() => (currentProject.value ? 'primary' : 'warning'))
const projectStatusItems = computed(() => {
  const project = currentProject.value
  if (!project) return []
  const prefab = libraries.value.find(item => item.key === 'weld-library')
  return [
    {
      key: 'initialization',
      icon: 'mdi-database-check-outline',
      title: t('weldInitializationData'),
      color: project.hasInitializationData ? 'success' : 'warning',
      status: project.hasInitializationData ? t('ready') : t('notFound'),
      detail: project.initializationHint,
    },
    {
      key: 'prefab',
      icon: 'mdi-source-branch-check',
      title: t('prefabWeldLibrary'),
      color: prefab?.rowCount ? 'success' : 'warning',
      status: prefab?.rowCount ? t('ready') : t('notFound'),
      detail: prefab?.rowCount ? t('totalRows') + ' ' + prefab.rowCount : t('prefabWeldLibraryValidationHint'),
    },
  ]
})

async function changePreviewSheet(sheet) {
  if (parserActionsLocked.value || !result.value?.artifactId || !sheet || sheet === result.value.preview.sheet) return
  previewLoading.value = true
  parseError.value = ''
  try {
    const preview = await fetchParserPreview(result.value.artifactId, sheet)
    result.value = { ...result.value, ...preview }
    activePreviewSheet.value = preview.preview.sheet
  } catch (error) {
    parseError.value = t('parseFailed', { message: error.message })
  } finally {
    previewLoading.value = false
  }
}

async function submitFiles() {
  if (parserActionsLocked.value || mode.value !== 'upload') return
  if (currentProject.value?.hasInitializationData) {
    notify('warning', currentProject.value.initializationHint)
    return
  }
  if (selectedFiles.value.length !== 1) {
    notify('warning', t('uploadModeDescription'))
    return
  }
  if (!(await confirmDiscardParserResult(t('parserUnsavedReparseText')))) return
  clearResult()
  parsing.value = true
  try {
    const payload = await uploadInitializationFile(selectedFiles.value[0], ({ loaded, total }) => {
      const ratio = total > 0 ? Math.min(loaded / total, 1) : 0
      uploadProgress.value = {
        phase: ratio >= 1 ? 'preparing' : 'uploading',
        percent: Math.round(ratio * 100),
      }
    })
    result.value = payload.results[0]
    activePreviewSheet.value = result.value.preview.sheet
    notify('success', t('uploadCompletedConfirmImport'))
  } catch (error) {
    parseError.value = error.uncertain ? error.message : t('uploadFailed', { message: error.message })
  } finally {
    uploadProgress.value = null
    parsing.value = false
  }
}

async function confirmImport() {
  if (parserActionsLocked.value || !hasUnconfirmedResult.value || !canImportResult.value) return
  const confirmed = await initializationImportDialog.value?.open({
    filename: result.value.filename,
    projectName: currentProject.value?.name || currentProject.value?.project_name,
    sheet: result.value.preview?.sheet,
    rowCount: result.value.totalRows ?? result.value.preview?.total,
  })
  if (!confirmed) return
  confirming.value = true
  parseError.value = ''
  try {
    const payload = await confirmInitializationFile(result.value.artifactId)
    result.value = { ...result.value, confirmed: true, confirmMessage: payload.message }
    await loadSummary()
  } catch (error) {
    parseError.value = error.uncertain ? error.message : t('confirmImportFailed', { message: error.message })
  } finally {
    confirming.value = false
  }
}

function resetFilesNow() {
  selectedFiles.value = []
  clearResult()
}

async function resetFiles() {
  if (parserActionsLocked.value) return
  if (!(await confirmDiscardParserResult(t('parserUnsavedClearText')))) return
  resetFilesNow()
}

async function changeMode(nextMode) {
  if (parserActionsLocked.value) return
  if (nextMode === mode.value) return
  if (!(await confirmDiscardParserResult(t('parserUnsavedModeText')))) return
  mode.value = nextMode
  resetFilesNow()
}

async function setFiles(files) {
  if (parserActionsLocked.value) return
  if (!(await confirmDiscardParserResult(t('parserUnsavedReplaceFileText')))) return
  selectedFiles.value = Array.from(files || [])
  clearResult()
}

function handleBeforeUnload(event) {
  if (!hasUnconfirmedResult.value) return
  event.preventDefault()
  event.returnValue = t('parserUnsavedLeaveText')
}

onMounted(() => {
  window.addEventListener('beforeunload', handleBeforeUnload)
})

onBeforeRouteLeave(async () => confirmDiscardParserResult())
onBeforeRouteUpdate(async () => confirmDiscardParserResult())

onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', handleBeforeUnload)
})

watch(() => route.query.tab, (tab) => {
  const nextMode = tab === 'parse' ? 'parse' : 'upload'
  if (nextMode !== mode.value && !hasUnconfirmedResult.value) {
    mode.value = nextMode
    resetFilesNow()
  }
})
</script>

<template>
  <FileParserHeader :title="t('fileParser')" :description="t('fileParserDescription')" />

  <LoadFailure v-if="libraryError && mode === 'upload'" :message="libraryError" :retry="loadLibraries" />
  <v-alert
    v-if="parseError"
    :text="parseError"
    type="error"
    density="compact"
    class="status-alert"
  />

  <v-sheet class="parser-layout" color="transparent">
    <button
      v-if="isMobile"
      class="mobile-parser-status-toggle"
      type="button"
      :aria-expanded="mobileProjectStatusOpen"
      @click="mobileProjectStatusOpen = !mobileProjectStatusOpen"
    >
      <v-icon icon="mdi-folder-information-outline" size="21" />
      <span>
        <small>{{ t('currentProject') }}</small>
        <strong>{{ currentProject?.project_name || t('noProjectSelected') }}</strong>
      </span>
      <v-icon :icon="mobileProjectStatusOpen ? 'mdi-chevron-up' : 'mdi-chevron-down'" size="20" />
    </button>

    <v-card v-show="!isMobile || mobileProjectStatusOpen" class="module-panel parser-status-panel" :loading="loadingProject">
      <div class="parser-project-head">
        <v-avatar :color="projectStatusColor" variant="tonal" rounded="lg">
          <v-icon icon="mdi-folder-information-outline" />
        </v-avatar>
        <div>
          <span>{{ t('currentProject') }}</span>
          <strong>{{ currentProject?.project_name || t('noProjectSelected') }}</strong>
        </div>
      </div>
      <div v-if="projectStatusItems.length" class="parser-project-status-list">
        <div
          v-for="item in projectStatusItems"
          :key="item.key"
          class="parser-project-status-item"
        >
          <v-icon :icon="item.icon" :color="item.color" size="22" />
          <div>
            <div class="parser-project-status-title">
              <strong>{{ item.title }}</strong>
              <v-chip :color="item.color" variant="tonal" size="x-small">{{ item.status }}</v-chip>
            </div>
            <span>{{ item.detail }}</span>
          </div>
        </div>
      </div>
      <InfoTooltip
        :text="currentProject?.initializationHint || t('importHintNoFile')"
        location="bottom"
      />
    </v-card>

    <v-card class="module-panel parser-upload-panel" :loading="parsing">
      <div class="section-head">
        <div>
          <h2>
            {{ modeTitle }}
            <InfoTooltip v-if="mode === 'upload'" :text="modeDescription" location="bottom" />
          </h2>
        </div>
      </div>

      <v-btn-toggle
        :model-value="mode"
        color="primary"
        density="compact"
        mandatory
        class="parser-mode-toggle"
        :disabled="parserActionsLocked"
        @update:model-value="changeMode"
      >
        <v-btn data-tour="initial-upload-mode" value="upload" prepend-icon="mdi-upload">{{ t('initializationUpload') }}</v-btn>
        <v-btn data-tour="idf-mode" value="parse" prepend-icon="mdi-file-search-outline">{{ t('fileParse') }}</v-btn>
      </v-btn-toggle>

      <DesignParser v-if="mode === 'parse'" />
      <template v-else>
        <FileUploadDropzone data-tour="initial-file"
          :files="selectedFiles"
          accept=".xlsx,.xlsm"
          :multiple="false"
          :disabled="parserActionsLocked"
          @files-selected="setFiles"
        />

        <v-alert
          v-if="uploadProgress"
          type="info"
          variant="tonal"
          density="compact"
          class="parser-job-alert"
        >
          <div class="parser-job-head">
            <strong>{{ uploadProgressText }}</strong>
            <span>{{ uploadProgress.percent || 0 }}%</span>
          </div>
          <v-progress-linear
            :model-value="uploadProgress.percent || 0"
            height="8"
            rounded
            color="primary"
            class="parser-job-progress"
          />
        </v-alert>

        <div class="parser-actions">
          <v-btn
            color="primary"
            prepend-icon="mdi-cog-play"
            :loading="parsing"
            :disabled="parserActionsLocked || !selectedFiles?.length"
            data-tour="preview-initial" @click="submitFiles"
          >
            {{ t('uploadAndPreview') }}
          </v-btn>

          <v-btn
            prepend-icon="mdi-refresh"
            :disabled="parserActionsLocked"
            @click="resetFiles"
          >
            {{ t('clear') }}
          </v-btn>

          <v-btn
            v-if="hasUnconfirmedResult"
            color="success"
            prepend-icon="mdi-file-sync-outline"
            :loading="confirming"
            :disabled="parserActionsLocked || !canImportResult"
            data-tour="confirm-initial" @click="confirmImport"
          >
            {{ t('initialImport') }}
          </v-btn>
          <span v-if="result" class="parser-import-hint text-caption">{{ t('singleImportHint') }}</span>
        </div>

        <div class="parser-preview-panel" data-tour="initial-preview">
          <div class="section-head">
            <div>
              <h2>
                {{ t('dataPreview') }}
                <InfoTooltip
                  :text="result
                    ? `${result.preview?.sheet || t('defaultSheet')}，${t('previewRowsSummary', { shown: previewRows.length, total: previewTotal })}`
                    : t('waitForPreview')"
                  location="bottom"
                />
              </h2>
            </div>
            <v-select
              v-if="previewSheets.length > 1"
              :model-value="activePreviewSheet"
              :items="previewSheets"
              :loading="previewLoading"
              density="compact"
              hide-details
              prepend-inner-icon="mdi-table"
              class="parser-sheet-select"
              @update:model-value="changePreviewSheet"
            />
          </div>

          <v-alert
            v-if="result || normalization"
            :type="normalization ? (canImportResult ? 'success' : 'error') : 'success'"
            variant="tonal"
            density="compact"
            class="parser-preview-alert"
          >
            <div v-if="result">{{ result.confirmed ? t('imported') : t('waitingConfirm') }}：{{ result.filename || 'parsed.xlsx' }}</div>
            <div v-if="result?.totalRows !== undefined">{{ t('totalRows') }}：{{ result.totalRows }}</div>
            <div v-if="result?.confirmMessage">{{ result.confirmMessage }}</div>
            <div v-else-if="result?.message">{{ result.message }}</div>
            <div v-if="normalization">
              {{ canImportResult ? t('normalizationCanImport') : t('normalizationCannotImport') }}
            </div>
          </v-alert>

          <v-tabs v-if="previewTables.length" v-model="activePreviewTable" color="primary" show-arrows class="parser-table-tabs" :disabled="parserActionsLocked">
            <v-tab v-for="table in previewTables" :key="table.role" :value="table.role">
              {{ $label(table.name) }}
              <span class="parser-table-count">{{ table.total }}</span>
            </v-tab>
          </v-tabs>
          <DataVTable
            v-if="hasPreview"
            :records="previewRows"
            :columns="previewTableColumns"
            :height="360"
          />
          <div v-else class="parser-preview-empty">
            <v-icon icon="mdi-table-eye-off" size="34" />
            <strong>{{ t('noPreviewData') }}</strong>
            <InfoTooltip :text="t('previewEmptyHint')" location="bottom" />
          </div>
        </div>
      </template>
    </v-card>
  </v-sheet>

  <UnsavedChangesDialog ref="unsavedChangesDialog" />
  <InitializationImportDialog ref="initializationImportDialog" />
</template>

<style scoped>
.parser-layout {
  display: grid;
  grid-template-columns: minmax(260px, 340px) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.mobile-parser-status-toggle {
  display: grid;
  grid-template-columns: 24px minmax(0, 1fr) 22px;
  gap: 9px;
  align-items: center;
  width: 100%;
  min-height: 54px;
  padding: 9px 11px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel);
  color: var(--primary);
  font: inherit;
  text-align: left;
}

.mobile-parser-status-toggle > span {
  display: grid;
  gap: 1px;
  min-width: 0;
}

.mobile-parser-status-toggle small,
.mobile-parser-status-toggle strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mobile-parser-status-toggle small {
  color: var(--muted);
  font-size: 11px;
}

.mobile-parser-status-toggle strong {
  color: var(--strong);
  font-size: 13px;
}

.parser-status-panel,
.parser-upload-panel {
  min-height: 100%;
}

.parser-project-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 14px;
}

.parser-project-head span {
  display: block;
  color: var(--muted);
  font-size: 12px;
}

.parser-project-head strong {
  display: block;
  color: var(--strong);
  font-size: 17px;
  overflow-wrap: anywhere;
}

.parser-project-status-list {
  display: grid;
  gap: 10px;
  margin: 12px 0;
}

.parser-project-status-item {
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr);
  gap: 10px;
  align-items: start;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel-soft);
}

.parser-project-status-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-width: 0;
  margin-bottom: 4px;
}

.parser-project-status-title strong {
  min-width: 0;
  color: var(--strong);
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.parser-project-status-item span,
.parser-project-status-item small {
  display: block;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.parser-project-status-item small {
  margin-top: 2px;
}

.parser-status-panel p {
  margin: 0;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.7;
  overflow-wrap: anywhere;
}

.parser-mode-toggle {
  margin-bottom: 14px;
}

.parser-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
  flex-wrap: wrap;
}

.parser-import-hint {
  color: rgb(var(--v-theme-error));
}

.parser-job-alert {
  margin-top: 14px;
}

.parser-job-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  color: var(--strong);
}

.parser-job-progress {
  margin: 8px 0;
}

.parser-preview-panel {
  margin-top: 16px;
}

.parser-table-tabs { margin-bottom: 12px; border-bottom: 1px solid var(--line); }
.parser-preview-panel .parser-table-tabs,
.parser-preview-panel .parser-table-tabs :deep(.v-slide-group__container) {
  overflow: hidden;
  scrollbar-width: none;
}
.parser-table-tabs::-webkit-scrollbar,
.parser-table-tabs :deep(.v-slide-group__container::-webkit-scrollbar) {
  display: none;
  width: 0;
  height: 0;
}
.parser-table-count { margin-left: 8px; color: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }

.parser-sheet-select {
  width: min(280px, 100%);
  flex: 0 1 280px;
}

.parser-preview-alert {
  margin-top: 12px;
  margin-bottom: 12px;
}

.parser-preview-empty {
  display: grid;
  min-height: 240px;
  align-content: center;
  justify-items: center;
  gap: 8px;
  padding: 26px;
  border: 1px dashed var(--line);
  border-radius: 8px;
  background: var(--panel-soft);
  color: var(--muted);
  text-align: center;
}

.parser-preview-empty strong {
  color: var(--strong);
  font-size: 15px;
}

.parser-preview-empty span {
  max-width: 360px;
  font-size: 13px;
  line-height: 1.6;
}

@media (max-width: 900px) {
  .parser-layout {
    grid-template-columns: 1fr;
  }

  .mobile-parser-status-toggle {
    order: 1;
  }

  .parser-upload-panel {
    order: 2;
  }

  .parser-status-panel {
    order: 3;
  }
}
</style>
