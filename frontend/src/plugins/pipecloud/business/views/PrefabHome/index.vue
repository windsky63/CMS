<script setup>
import * as VTable from '@visactor/vtable'
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from '../../routing.js'
import { useDisplay } from 'vuetify'
import {
  fetchAntiCorrosionDashboard,
  fetchArrivalDashboard,
  fetchCuttingDashboard,
  fetchInitializationStats,
  fetchWeldingDashboard,
} from '../../api/workflow'
import {
  fetchProjectConstraints,
  fetchProjectWelds,
  updateProjectConstraints,
} from '../../api/projects'
import PageHeader from '../../components/PageHeader.vue'
import ArrivalDashboardPanel from '../../components/ArrivalDashboardPanel.vue'
import InitializationDashboardPanel from '../../components/InitializationDashboardPanel.vue'
import ScheduleDashboardPanel from '../../components/ScheduleDashboardPanel.vue'
import { useApplication } from '../../../../../platform/applications'
import WeldingDashboardPanel from '../../components/WeldingDashboardPanel.vue'
import {
  displayDataPath,
  homeComponentVisibility,
  setHomeComponentVisibility,
  summary,
  t,
} from '../../services/pipecloudState'
import { selectedProjectId, selectedProjectParams } from '../../../../../services/projectState'
import { getBasicVTableTheme, vTableThemeKey } from '../../services/vtableTheme'
import { attachVTableColumnSelectionCount, createVTableSelectionLayout } from '../../services/vtableSelectionCount'
import { watchUiMessageSources } from '../../services/uiMessages'

const { smAndDown: isMobile } = useDisplay()
const { app: selectedProject, hasPermission } = useApplication()
const { edit } = inject('erpApps')
const constraint = ref(null)
const canSetSequence = computed(() => constraint.value && hasPermission('pipecloud.configure') &&
  hasPermission('project.edit') && hasPermission(constraint.value.id ? 'form.record.edit' : 'form.record.create'))
const weldRows = shallowRef([])
const weldColumns = ref([])
const weldMeta = ref({
  dataPath: '',
  file: null,
  total: 0,
  page: 1,
  pageSize: 100,
  totalPages: 0,
})
const weldLoading = ref(false)
const initializationDashboardLoading = ref(false)
const weldingDashboardLoading = ref(false)
const antiCorrosionDashboardLoading = ref(false)
const cuttingDashboardLoading = ref(false)
const arrivalDashboardLoading = ref(false)
const saving = ref(false)
const errorMessage = ref('')
const weldErrorMessage = ref('')
const initializationDashboardError = ref('')
const weldingDashboardError = ref('')
const antiCorrosionDashboardError = ref('')
const cuttingDashboardError = ref('')
const arrivalDashboardError = ref('')
const weldTableContainer = ref(null)
const weldPage = ref(1)
const weldPageSize = ref(isMobile.value ? 50 : 100)
watchUiMessageSources([
  ['home-project-error', 'error', errorMessage],
  ['home-weld-error', 'error', weldErrorMessage],
  ['home-initialization-dashboard-error', 'error', initializationDashboardError],
  ['home-welding-dashboard-error', 'error', weldingDashboardError],
  ['home-anti-corrosion-dashboard-error', 'error', antiCorrosionDashboardError],
  ['home-cutting-dashboard-error', 'error', cuttingDashboardError],
  ['home-arrival-dashboard-error', 'error', arrivalDashboardError],
])
const initializationDashboardCollapsed = ref(false)
const weldingDashboardCollapsed = ref(false)
const antiCorrosionDashboardCollapsed = ref(false)
const cuttingDashboardCollapsed = ref(false)
const arrivalDashboardCollapsed = ref(false)
const initializationDashboard = ref(emptyInitializationDashboard())
const weldingDashboard = ref(emptyWeldingDashboard())
const antiCorrosionDashboard = ref(emptyAntiCorrosionDashboard())
const cuttingDashboard = ref(emptyCuttingDashboard())
const arrivalDashboard = ref(emptyArrivalDashboard())
let weldTableInstance = null
let weldRenderedColumns = ''
let weldRequestController = null
let weldRequestId = 0
let releaseWeldSelectionCount = null
let homeProjectLoadController = null
const weldPageSizeOptions = [50, 100, 200, 500]
const router = useRouter()

const processSequenceOptions = computed(() => [
  { title: t('coatingBeforeWelding'), value: 'coating_before_welding', icon: 'mdi-format-vertical-align-top' },
  { title: t('weldingBeforeCoating'), value: 'welding_before_coating', icon: 'mdi-format-vertical-align-bottom' },
  { title: t('noFixedProcessOrder'), value: 'no_fixed_order', icon: 'mdi-swap-vertical' },
])
const weldTotalPages = computed(() => Math.max(Number(weldMeta.value.totalPages) || 0, weldMeta.value.total ? 1 : 0))
const selectedProjectNeedsInitialization = computed(() => summary.value.hasInitializationData === false)
const selectedProjectInitializationHint = computed(() => (
  summary.value.initializationHint || t('noInitializationDataHint')
))
const showInitializationDashboard = computed(() => homeComponentVisibility.value.initializationDashboard)
const showAntiCorrosionDashboard = computed(() => homeComponentVisibility.value.antiCorrosionDashboard)
const showCuttingDashboard = computed(() => homeComponentVisibility.value.cuttingDashboard)
const showWeldingDashboard = computed(() => homeComponentVisibility.value.weldingDashboard)
const showArrivalDashboard = computed(() => homeComponentVisibility.value.arrivalDashboard)
const showProjectData = computed(() => homeComponentVisibility.value.projectData)
const showProjectWeldInfo = computed(() => homeComponentVisibility.value.projectWeldInfo)
const showHomeProjectLayout = computed(() => showProjectData.value || showProjectWeldInfo.value)

function emptyInitializationDashboard() {
  return {
    totalWeldCount: 0,
    prefabWeldCount: 0,
    autoWeldCount: 0,
    prefabRate: 0,
    autoRate: 0,
    unitCount: 0,
    units: [],
    sources: {},
  }
}

function emptyWeldingDashboard() {
  return {
    planCount: 0,
    historyPlanCount: 0,
    todayPlanCount: 0,
    totalRows: 0,
    completedRows: 0,
    completionRate: 0,
    historyTotalRows: 0,
    historyCompletedRows: 0,
    historyCompletionRate: 0,
    todayTotalRows: 0,
    todayCompletedRows: 0,
    todayCompletionRate: 0,
    recentPlans: [],
    cachePath: '',
    fromCache: false,
  }
}

function emptyAntiCorrosionDashboard() {
  return {
    planCount: 0,
    todayPlanCount: 0,
    commissionCount: 0,
    segmentCount: 0,
    totalArea: 0,
    preSchedule: { path: '', totalRows: 0, schedulableRows: 0, rejectedRows: 0, statusRows: [] },
    rows: [],
    recentPlans: [],
  }
}

function emptyCuttingDashboard() {
  return {
    planCount: 0,
    todayPlanCount: 0,
    orderCount: 0,
    todayOrderCount: 0,
    weldCount: 0,
    todayWeldCount: 0,
    diameterTotal: 0,
    preSchedule: { path: '', totalRows: 0, schedulableRows: 0, rejectedRows: 0, statusRows: [] },
    rows: [],
  }
}

function emptyArrivalDashboard() {
  return {
    summaries: {
      pipe: { expectedQty: 0, actualQty: 0, differenceQty: 0, arrivalRate: 0, materialCount: 0 },
      other: { expectedQty: 0, actualQty: 0, differenceQty: 0, arrivalRate: 0, materialCount: 0 },
    },
    rows: [],
  }
}

function releaseWeldTable() {
  weldRenderedColumns = ''
  if (weldTableInstance) {
    weldTableInstance.release()
    weldTableInstance = null
  }
  releaseWeldSelectionCount?.()
  releaseWeldSelectionCount = null
}

function buildWeldRecords() {
  return weldRows.value.map((row, index) => ({
    __index: (weldPage.value - 1) * weldPageSize.value + index + 1,
    ...row,
  }))
}

function buildWeldColumns() {
  return [
    {
      field: '__index',
      title: '#',
      width: 58,
      fixed: 'left',
      style: { textAlign: 'center', color: '#64748b', fontWeight: 600 },
      headerStyle: { textAlign: 'center', fontWeight: 700 },
    },
    ...weldColumns.value.map((column) => ({
      field: column,
      title: column,
      width: 150,
      minWidth: 120,
      sort: true,
      headerStyle: { fontWeight: 700 },
    })),
  ]
}

function tableTheme() {
  return getBasicVTableTheme()
}

function buildWeldOptions() {
  return {
    records: buildWeldRecords(),
    columns: buildWeldColumns(),
    widthMode: 'standard',
    heightMode: 'standard',
    defaultRowHeight: 36,
    defaultHeaderRowHeight: 40,
    frozenColCount: 1,
    autoWrapText: false,
    keyboardOptions: { copySelected: true },
    tooltip: { isShowOverflowTextTooltip: true },
    theme: tableTheme(),
  }
}

async function renderWeldTable() {
  await nextTick()
  if (!weldTableContainer.value || !weldColumns.value.length) {
    releaseWeldTable()
    return
  }
  const columnKey = JSON.stringify(weldColumns.value)
  if (weldTableInstance && weldRenderedColumns === columnKey) {
    weldTableInstance.setRecords(buildWeldRecords())
    weldTableInstance.scrollTop = 0
    return
  }
  releaseWeldTable()
  const selectionLayout = createVTableSelectionLayout(weldTableContainer.value)
  weldTableInstance = new VTable.ListTable(selectionLayout.viewport, buildWeldOptions())
  weldRenderedColumns = columnKey
  releaseWeldSelectionCount = attachVTableColumnSelectionCount(weldTableInstance, selectionLayout)
}

async function setSequence(sequence) {
  if (!canSetSequence.value || saving.value || sequence === constraint.value.sequence) return
  saving.value = true
  errorMessage.value = ''
  try {
    constraint.value = await updateProjectConstraints(selectedProject.value.id, { sequence, revision: constraint.value.revision })
  } catch (error) {
    errorMessage.value = error.message
  } finally {
    saving.value = false
  }
}

async function loadProjectWelds(page = weldPage.value, options = {}) {
  weldRequestController?.abort()
  const controller = new AbortController()
  weldRequestController = controller
  const requestId = ++weldRequestId
  const abort = () => controller.abort()
  if (options.signal?.aborted) controller.abort()
  options.signal?.addEventListener('abort', abort, {once:true})
  const projectId = selectedProjectId.value
  if (!projectId) {
    options.signal?.removeEventListener('abort', abort)
    weldRequestController = null
    weldRows.value = []
    weldColumns.value = []
    weldMeta.value = { dataPath: '', file: null, total: 0, page: 1, pageSize: weldPageSize.value, totalPages: 0 }
    releaseWeldTable()
    weldLoading.value = false
    return
  }

  weldLoading.value = true
  weldErrorMessage.value = ''
  try {
    const params = new URLSearchParams({
      page: String(page || 1),
      page_size: String(weldPageSize.value),
    })
    const payload = await fetchProjectWelds(projectId, params.toString(), {...options, signal:controller.signal})
    if (controller.signal.aborted || requestId !== weldRequestId || projectId !== selectedProjectId.value) return
    weldRows.value = payload.rows || []
    weldColumns.value = payload.columns || []
    weldPage.value = Number(payload.page) || 1
    weldPageSize.value = Number(payload.pageSize) || weldPageSize.value
    weldMeta.value = {
      dataPath: payload.dataPath || '',
      file: payload.file || null,
      total: payload.total || 0,
      page: Number(payload.page) || 1,
      pageSize: Number(payload.pageSize) || weldPageSize.value,
      totalPages: Number(payload.totalPages) || 0,
    }
    await renderWeldTable()
  } catch (error) {
    if (controller.signal.aborted || requestId !== weldRequestId || error?.name === 'AbortError' || projectId !== selectedProjectId.value) return
    weldRows.value = []
    weldColumns.value = []
    releaseWeldTable()
    weldErrorMessage.value = t('projectWeldReadFailed', { message: error.message })
  } finally {
    options.signal?.removeEventListener('abort', abort)
    if (requestId === weldRequestId && projectId === selectedProjectId.value) {
      weldRequestController = null
      weldLoading.value = false
    }
  }
}

function dashboardParams(forceRefresh) {
  return selectedProjectParams(forceRefresh ? { refresh: '1' } : undefined)
}

async function loadInitializationDashboard(options = {}, forceRefresh = false) {
  const projectId = selectedProjectId.value
  if (!projectId) {
    initializationDashboard.value = emptyInitializationDashboard()
    initializationDashboardLoading.value = false
    return
  }

  initializationDashboardLoading.value = true
  initializationDashboardError.value = ''
  try {
    const payload = await fetchInitializationStats(dashboardParams(forceRefresh), options)
    if (options.signal?.aborted || projectId !== selectedProjectId.value) return
    initializationDashboard.value = payload
  } catch (error) {
    if (error?.name === 'AbortError' || projectId !== selectedProjectId.value) return
    initializationDashboard.value = emptyInitializationDashboard()
    initializationDashboardError.value = t('initializationStatsReadFailed', { message: error.message })
  } finally {
    if (!options.signal?.aborted && projectId === selectedProjectId.value) {
      initializationDashboardLoading.value = false
    }
  }
}

async function loadWeldingDashboard(options = {}, forceRefresh = false) {
  const projectId = selectedProjectId.value
  if (!projectId) {
    weldingDashboard.value = emptyWeldingDashboard()
    weldingDashboardLoading.value = false
    return
  }

  weldingDashboardLoading.value = true
  weldingDashboardError.value = ''
  try {
    const payload = await fetchWeldingDashboard(dashboardParams(forceRefresh), options)
    if (options.signal?.aborted || projectId !== selectedProjectId.value) return
    weldingDashboard.value = payload
  } catch (error) {
    if (error?.name === 'AbortError' || projectId !== selectedProjectId.value) return
    weldingDashboard.value = emptyWeldingDashboard()
    weldingDashboardError.value = t('weldingDashboardReadFailed', { message: error.message })
  } finally {
    if (!options.signal?.aborted && projectId === selectedProjectId.value) {
      weldingDashboardLoading.value = false
    }
  }
}

async function loadAntiCorrosionDashboard(options = {}, forceRefresh = false) {
  const projectId = selectedProjectId.value
  if (!projectId) {
    antiCorrosionDashboard.value = emptyAntiCorrosionDashboard()
    antiCorrosionDashboardLoading.value = false
    return
  }
  antiCorrosionDashboardLoading.value = true
  antiCorrosionDashboardError.value = ''
  try {
    const payload = await fetchAntiCorrosionDashboard(dashboardParams(forceRefresh), options)
    if (options.signal?.aborted || projectId !== selectedProjectId.value) return
    antiCorrosionDashboard.value = payload
  } catch (error) {
    if (error?.name === 'AbortError' || projectId !== selectedProjectId.value) return
    antiCorrosionDashboard.value = emptyAntiCorrosionDashboard()
    antiCorrosionDashboardError.value = t('antiCorrosionDashboardReadFailed', { message: error.message })
  } finally {
    if (!options.signal?.aborted && projectId === selectedProjectId.value) antiCorrosionDashboardLoading.value = false
  }
}

async function loadCuttingDashboard(options = {}, forceRefresh = false) {
  const projectId = selectedProjectId.value
  if (!projectId) {
    cuttingDashboard.value = emptyCuttingDashboard()
    cuttingDashboardLoading.value = false
    return
  }
  cuttingDashboardLoading.value = true
  cuttingDashboardError.value = ''
  try {
    const payload = await fetchCuttingDashboard(dashboardParams(forceRefresh), options)
    if (options.signal?.aborted || projectId !== selectedProjectId.value) return
    cuttingDashboard.value = payload
  } catch (error) {
    if (error?.name === 'AbortError' || projectId !== selectedProjectId.value) return
    cuttingDashboard.value = emptyCuttingDashboard()
    cuttingDashboardError.value = t('cuttingDashboardReadFailed', { message: error.message })
  } finally {
    if (!options.signal?.aborted && projectId === selectedProjectId.value) cuttingDashboardLoading.value = false
  }
}

async function loadArrivalDashboard(options = {}, forceRefresh = false) {
  const projectId = selectedProjectId.value
  if (!projectId) {
    arrivalDashboard.value = emptyArrivalDashboard()
    arrivalDashboardLoading.value = false
    return
  }

  arrivalDashboardLoading.value = true
  arrivalDashboardError.value = ''
  try {
    const payload = await fetchArrivalDashboard(dashboardParams(forceRefresh), options)
    if (options.signal?.aborted || projectId !== selectedProjectId.value) return
    arrivalDashboard.value = payload
  } catch (error) {
    if (error?.name === 'AbortError' || projectId !== selectedProjectId.value) return
    arrivalDashboard.value = emptyArrivalDashboard()
    arrivalDashboardError.value = t('arrivalDashboardReadFailed', { message: error.message })
  } finally {
    if (!options.signal?.aborted && projectId === selectedProjectId.value) {
      arrivalDashboardLoading.value = false
    }
  }
}

function cancelHomeProjectLoad() {
  homeProjectLoadController?.abort()
  homeProjectLoadController = null
}

async function loadHomeProjectData(page = 1) {
  cancelHomeProjectLoad()
  const controller = new AbortController()
  homeProjectLoadController = controller
  const options = { signal: controller.signal }
  await Promise.all([
    loadInitializationDashboard(options),
    loadAntiCorrosionDashboard(options),
    loadCuttingDashboard(options),
    loadArrivalDashboard(options),
    loadWeldingDashboard(options),
    loadProjectWelds(page, options),
  ])
  if (homeProjectLoadController === controller) {
    homeProjectLoadController = null
  }
}

async function changeWeldPage(page) {
  const nextPage = Math.max(1, Math.min(Number(page) || 1, weldTotalPages.value || 1))
  await loadProjectWelds(nextPage)
}

async function changeWeldPageSize(size) {
  weldPageSize.value = Number(size) || 100
  weldPage.value = 1
  await loadProjectWelds(1)
}

watch(isMobile, async (mobile) => {
  if (!mobile || weldPageSize.value === 50) return
  weldPageSize.value = 50
  weldPage.value = 1
  if (selectedProjectId.value) await loadProjectWelds(1)
})

function openFileParser() {
  router.push({ name: 'file-parser', query: { tab: 'upload' } })
}

onMounted(() => {
  fetchProjectConstraints(selectedProject.value.id).then(data => { constraint.value = data })
    .catch(error => { errorMessage.value = error.message })
  loadHomeProjectData()
})

watch(vTableThemeKey, async () => {
  if (weldTableInstance) {
    await weldTableInstance.updateOption(buildWeldOptions(), {
      clearColWidthCache: true,
      clearRowHeightCache: true,
    })
  }
})
watch(showProjectWeldInfo, async () => {
  if (showProjectWeldInfo.value) {
    await renderWeldTable()
  }
})

onBeforeUnmount(() => {
  weldRequestId++
  weldRequestController?.abort()
  cancelHomeProjectLoad()
  releaseWeldTable()
})
</script>

<template>
  <PageHeader
    :title="t('prefabHome')"
    :description="t('prefabHomeDescription')"
  >
  </PageHeader>

  <v-alert v-if="errorMessage" :text="errorMessage" type="error" density="compact" class="status-alert" />
  <InitializationDashboardPanel
    v-if="showInitializationDashboard"
    :title="t('initializationDashboardTitle')"
    :description="t('initializationDashboardDescription')"
    :dashboard="initializationDashboard"
    :loading="initializationDashboardLoading"
    :error="initializationDashboardError"
    :collapsed="initializationDashboardCollapsed"
    show-refresh
    collapsible
    @refresh="loadInitializationDashboard({}, true)"
    @hide="setHomeComponentVisibility('initializationDashboard', false)"
    @toggle="initializationDashboardCollapsed = !initializationDashboardCollapsed"
  />

  <WeldingDashboardPanel
    v-if="showWeldingDashboard"
    :title="t('weldingDashboardTitle')"
    :description="t('weldingDashboardDescription')"
    :dashboard="weldingDashboard"
    :loading="weldingDashboardLoading"
    :error="weldingDashboardError"
    :collapsed="weldingDashboardCollapsed"
    show-refresh
    collapsible
    @refresh="loadWeldingDashboard({}, true)"
    @hide="setHomeComponentVisibility('weldingDashboard', false)"
    @toggle="weldingDashboardCollapsed = !weldingDashboardCollapsed"
  />

  <ScheduleDashboardPanel
    v-if="showAntiCorrosionDashboard"
    mode="anti-corrosion"
    :title="t('antiCorrosionDashboardTitle')"
    :description="t('antiCorrosionDashboardDescription')"
    :dashboard="antiCorrosionDashboard"
    :loading="antiCorrosionDashboardLoading"
    :error="antiCorrosionDashboardError"
    :collapsed="antiCorrosionDashboardCollapsed"
    show-refresh
    collapsible
    @refresh="loadAntiCorrosionDashboard({}, true)"
    @hide="setHomeComponentVisibility('antiCorrosionDashboard', false)"
    @toggle="antiCorrosionDashboardCollapsed = !antiCorrosionDashboardCollapsed"
  />

  <ScheduleDashboardPanel
    v-if="showCuttingDashboard"
    mode="cutting"
    :title="t('cuttingDashboardTitle')"
    :description="t('cuttingDashboardDescription')"
    :dashboard="cuttingDashboard"
    :loading="cuttingDashboardLoading"
    :error="cuttingDashboardError"
    :collapsed="cuttingDashboardCollapsed"
    show-refresh
    collapsible
    @refresh="loadCuttingDashboard({}, true)"
    @hide="setHomeComponentVisibility('cuttingDashboard', false)"
    @toggle="cuttingDashboardCollapsed = !cuttingDashboardCollapsed"
  />

  <ArrivalDashboardPanel
    v-if="showArrivalDashboard"
    :title="t('arrivalDashboardTitle')"
    :description="t('arrivalDashboardDescription')"
    :dashboard="arrivalDashboard"
    :loading="arrivalDashboardLoading"
    :error="arrivalDashboardError"
    :collapsed="arrivalDashboardCollapsed"
    show-refresh
    collapsible
    @refresh="loadArrivalDashboard({}, true)"
    @hide="setHomeComponentVisibility('arrivalDashboard', false)"
    @toggle="arrivalDashboardCollapsed = !arrivalDashboardCollapsed"
  />

  <v-sheet v-if="showHomeProjectLayout" class="home-project-layout" :class="{ 'is-single': !showProjectData || !showProjectWeldInfo }" color="transparent">
    <v-card v-if="showProjectData" class="module-panel project-panel project-settings-panel" variant="flat">
      <div class="section-head">
        <h2>{{ t('projectData') }}</h2>
        <v-btn v-if="hasPermission('project.edit')" variant="text" prepend-icon="mdi-pencil" @click="edit(selectedProject)">{{ $label("编辑应用") }}</v-btn>
      </div>
      <h3 class="text-h6 text-break">{{ selectedProject.name }}</h3>
      <p class="mb-4">{{ $label("开始日期") }} {{ selectedProject.start_date || $label('未设置') }}</p>
      <v-select v-if="constraint" :model-value="constraint.sequence" :items="processSequenceOptions"
        :label="$label(&quot;防腐与焊接工序顺序&quot;)" :disabled="!canSetSequence || saving" :loading="saving"
        variant="outlined" density="comfortable" @update:model-value="setSequence" />
      <p v-if="constraint?.sequence === 'no_fixed_order'" class="text-body-2 text-medium-emphasis mb-4">{{ $label("允许同一项目混合施工：不同管线和焊口可分别先焊接后防腐，或先防腐后焊接。各工序按实际完成情况保存；焊接前仍需完成下料。") }}</p>
    </v-card>

    <v-card
      v-if="showProjectWeldInfo"
      class="module-panel project-panel weld-panel"
      :class="{
        'is-loading': weldLoading,
        'is-empty': !weldColumns.length && !weldErrorMessage,
      }"
      variant="flat"
    >
      <div class="section-head">
        <div>
          <h2>{{ t('projectWeldInfo') }}</h2>
        </div>
        <div class="project-file-actions">
          <v-btn prepend-icon="mdi-file-search-outline" :disabled="!selectedProject" @click="openFileParser">{{ t('fileParser') }}</v-btn>
          <v-btn prepend-icon="mdi-refresh" :disabled="!selectedProject" :loading="weldLoading" @click="loadProjectWelds(weldPage)">{{ t('refreshWelds') }}</v-btn>
        </div>
      </div>

      <v-alert v-if="weldErrorMessage" type="error" density="comfortable" class="status-alert weld-error-alert">
        {{ weldErrorMessage }}
      </v-alert>
      <v-alert
        v-else-if="selectedProjectNeedsInitialization"
        type="warning"
        variant="tonal"
        density="comfortable"
        class="status-alert project-init-alert"
      >
        <div class="project-init-alert-body">
          <div>
            <strong>{{ t('currentProjectNoInitializationData') }}</strong>
            <span>{{ selectedProjectInitializationHint }}</span>
          </div>
        </div>
      </v-alert>

      <div class="library-meta project-meta">
        <span>{{ t('project') }}：{{ selectedProject?.project_name || t('unselected') }}</span>
        <span>{{ t('weldRows') }}：{{ weldMeta.total }}</span>
        <span v-if="displayDataPath(weldMeta.dataPath)">{{ t('dataPath') }}：{{ displayDataPath(weldMeta.dataPath) }}</span>
      </div>

      <div class="project-file-actions weld-pagination">
        <v-select
          v-if="!isMobile"
          :model-value="weldPageSize"
          :items="weldPageSizeOptions"
          density="compact"
          hide-details
          class="weld-page-size"
          :placeholder="t('perPage')"
          :disabled="weldLoading || !selectedProject"
          @update:model-value="changeWeldPageSize"
        />
        <v-btn icon="mdi-chevron-left" variant="text" :disabled="weldLoading || weldPage <= 1" @click="changeWeldPage(weldPage - 1)" />
        <span class="page-indicator">{{ t('pageIndicator', { page: weldPage, total: weldTotalPages || 0 }) }}</span>
        <v-btn icon="mdi-chevron-right" variant="text" :disabled="weldLoading || !weldTotalPages || weldPage >= weldTotalPages" @click="changeWeldPage(weldPage + 1)" />
      </div>

      <div v-if="!weldColumns.length && !weldLoading" class="project-empty-note">
        {{ t('noProjectWeldInitializationData') }}
      </div>
      <div v-if="weldColumns.length" ref="weldTableContainer" class="project-vtable-host weld-vtable-host" @wheel.stop @touchmove.stop />
    </v-card>
  </v-sheet>
</template>

<style scoped>
.home-project-layout > .project-settings-panel{height:auto;min-height:0;align-self:start}
.project-settings-panel > .v-input{flex:0 0 auto}
.weld-panel > :not(.project-vtable-host){flex-shrink:0}
.weld-panel .project-init-alert{overflow:visible}
</style>
