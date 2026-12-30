<script setup>
import { formatDateForInput, isWeekendDate, parseDateList, weekendDatesBetween, useScheduleCalendar } from './useScheduleCalendar'
import { useWorkspaceRefresh } from './useWorkspaceRefresh'
import { usePlanSave } from './usePlanSave'
import { useMaterialLocking } from './useMaterialLocking'
import { usePlanPreview } from './usePlanPreview'
import { useDashboardRead, useScheduleRows, useWeldSelection, useWorkspaceRead } from './useWorkspaceReads'
import { useArrival } from './useArrival'
import { useCuttingChart } from './useCuttingChart'
import { computed, provide, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from '../../routing.js'
import {
  fetchArrivalDashboard,
  fetchAntiCorrosionDashboard,
  fetchAntiCorrosionPreSchedule,
  fetchCuttingDashboard,
  fetchCuttingPreSchedule,
  fetchCuttingVisualization,
  fetchMaterialLockingRows,
  fetchInitializationStats,
  beaconDiscardStagedPlans,
  discardStagedPlans,
  fetchWeldingDashboard,
  fetchWeldingPreSchedule,
} from '../../api/workflow'
import ArrivalModule from './ArrivalModule.vue'
import AntiCorrosionModule from './AntiCorrosionModule.vue'
import CuttingModule from './CuttingModule.vue'
import FutureScheduleModule from './FutureScheduleModule.vue'
import GenericModule from './GenericModule.vue'
import InitializationModule from './InitializationModule.vue'
import PrefabWorkspaceHeader from './PrefabWorkspaceHeader.vue'
import WeldingModule from './WeldingModule.vue'
import { selectedProjectId, selectedProjectParams } from '../../../../../services/projectState'
import { localizedModuleTitle } from '../../services/navigationLabels'
import { showNotice, dismissNotice } from '../../../../../platform/feedback'
import { useMobilePullToRefresh } from '../../composables/useMobilePullToRefresh'
import {
  errorMessage,
  cancelRunningInitialization,
  formatSize,
  formatTime,
  lastRun,
  loadSummary,
  loading,
  runAction,
  runningKey,
  summary,
  t,
} from '../../services/pipecloudState'

const route = useRoute()
const router = useRouter()
const initializationLoading = ref(false)
const initializationError = ref('')
const initializationOptions = ref({
  fillMaterialUnits: true,
  initializationFilters: {
    prefabWeldArea: true,
    prefabMaterialType: true,
    autoJointType: true,
    autoWallThickness: true,
    autoDiameter: true,
    autoSegmentNo: true,
  },
})
const initializationLeaveDialog = ref({ show: false, resolve: null })
const emptyInitializationStats = () => ({
  totalWeldCount: 0,
  prefabWeldCount: 0,
  autoWeldCount: 0,
  prefabRate: 0,
  autoRate: 0,
  unitCount: 0,
  units: [],
  sources: {},
})
const initializationStats = ref(emptyInitializationStats())
const weldingDashboardLoading = ref(false)
const weldingDashboardError = ref('')
const weldingDashboard = ref({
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
})
const weldingScheduleConfig = ref({
  weldDate: '',
  dateMode: 'auto',
  weldStartDate: '',
  manualWeldDates: '',
  maxDays: '',
  targetDiameter: '',
  ordersPerDay: '',
  commissionArea: 1500,
  skipHolidays: true,
  holidayDates: '',
  canceledWeekendDates: '',
})
const weldingScheduleMessage = ref('')
const weldingScheduleError = ref('')
const weldingPendingStage = ref(null)
const weldingStageSaving = ref(false)
const {
  preview: weldingPendingPreview, loading: weldingPendingPreviewLoading, error: weldingPendingPreviewError,
  load: loadWeldingPendingFile, reset: resetWeldingPendingPreview,
} = usePlanPreview(weldingPendingStage)
const weldingPreScheduleLoading = ref(false)
const weldingPreScheduleError = ref('')
const weldingPreScheduleActiveSheet = ref('')
const weldingPreScheduleData = ref({
  path: '',
  sheet: '',
  sheets: [],
  total: 0,
  columns: [],
  rows: [],
})
const futureScheduleLoading = ref(false)
const futureScheduleError = ref('')
const futureScheduleMessage = ref('')
const futurePendingStage = ref(null)
const futureStageSaving = ref(false)
const {
  preview: futurePendingPreview, loading: futurePendingPreviewLoading, error: futurePendingPreviewError,
  load: loadFuturePendingFile, reset: resetFuturePendingPreview,
} = usePlanPreview(futurePendingStage)
const selectedFuturePendingFilePath = ref('')
const holidayConflictDialog = ref({
  show: false,
  dates: [],
  resolve: null,
})
const materialLibraryConfirmDialog = ref({
  show: false,
  files: [],
  resolve: null,
})
const materialLockingSelectionLoading = ref(false)
const materialLockingSelectionError = ref('')
const materialLockingSelectionRows = ref([])
const materialLockingSelectionColumns = ref([])
const materialLockingSelectedRows = ref([])
const MANUAL_SELECTION_COMMON_FIELDS = new Set([
  '壁厚',
  '壁厚号',
  '寸径',
  '外径',
  '材质',
  '材质代号',
  '材料代号1',
  '材料代号2',
  '材料唯一码1',
  '材料唯一码2',
  '材料代码1',
  '材料代码2',
  '材料油漆1',
  '材料油漆2',
  '数量1',
  '数量2',
  '单位1',
  '单位2',
  '描述1',
  '描述2',
])
const futureScheduleConfig = ref({
  dateMode: 'auto',
  selectionMode: 'auto',
  weldStartDate: '',
  manualWeldDates: '',
  maxDays: '',
  targetDiameter: '',
  ordersPerDay: '',
  skipHolidays: true,
  holidayDates: '',
  canceledWeekendDates: '',
  cuttingLeadDays: '',
  antiCorrosionLeadDays: '',
})
const arrivalActiveTab = ref('overview')
const arrivalDashboardLoading = ref(false)
const arrivalDashboardError = ref('')
const arrivalDashboard = ref(emptyArrivalDashboard())
const antiCorrosionDashboardLoading = ref(false)
const antiCorrosionDashboardError = ref('')
const antiCorrosionDashboard = ref(emptyAntiCorrosionDashboard())
const futureScheduleSelectionLoading = ref(false)
const futureScheduleSelectionError = ref('')
const futureScheduleSelectionRows = ref([])
const futureScheduleSelectionColumns = ref([])
const futureScheduleSelectedRows = ref([])
const cuttingLoading = ref(false)
const cuttingError = ref('')
const cuttingDashboardLoading = ref(false)
const cuttingDashboardError = ref('')
const cuttingDashboard = ref(emptyCuttingDashboard())
const cuttingScheduleMessage = ref('')
const cuttingScheduleError = ref('')
const cuttingScheduleSelectedRows = ref([])
const cuttingPendingStage = ref(null)
const cuttingStageSaving = ref(false)
const {
  preview: cuttingPendingPreview, loading: cuttingPendingPreviewLoading, error: cuttingPendingPreviewError,
  load: loadCuttingPendingFile, reset: resetCuttingPendingPreview,
} = usePlanPreview(cuttingPendingStage)
const cuttingScheduleOptions = ref({
  selectionMode: 'auto',
  targetDiameter: '',
  ordersPerDay: '',
  dateMode: 'auto',
  weldStartDate: '',
  manualWeldDates: '',
  maxDays: '',
  skipHolidays: true,
  holidayDates: '',
  canceledWeekendDates: '',
})
const preScheduleLoading = ref(false)
const preScheduleError = ref('')
const preScheduleActiveSheet = ref('')
const preScheduleData = ref({
  path: '',
  sheet: '',
  sheets: [],
  total: 0,
  columns: [],
  rows: [],
})
const preScheduleOptions = ref({
  onlyAutoWeld: false,
  ignoreAntiCorrosionStatus: false,
  preserveMatchedResults: false,
  concentrationDimension: 'segment',
  concentrationThresholdPercent: 50,
  selectionMode: 'auto',
})
const materialLockingResultSelectedRows = ref([])
const antiCorrosionPreScheduleOptions = ref({
  onlyAutoWeld: false,
  concentrationDimension: 'segment',
  concentrationThresholdPercent: 50,
})
const antiCorrosionCommissionOptions = ref({
  selectionMode: 'auto',
  commissionArea: 1500,
  dateMode: 'auto',
  weldStartDate: '',
  manualWeldDates: '',
  maxDays: '',
  skipHolidays: true,
  holidayDates: '',
  canceledWeekendDates: '',
})
const antiCorrosionCommissionMessage = ref('')
const antiCorrosionCommissionError = ref('')
const antiCorrosionPendingStage = ref(null)
const antiCorrosionStageSaving = ref(false)
const {
  preview: antiCorrosionPendingPreview, loading: antiCorrosionPendingPreviewLoading, error: antiCorrosionPendingPreviewError,
  load: loadAntiCorrosionPendingFile, reset: resetAntiCorrosionPendingPreview,
} = usePlanPreview(antiCorrosionPendingStage)
const antiCorrosionSelectedRows = ref([])
const antiCorrosionPreScheduleLoading = ref(false)
const antiCorrosionPreScheduleError = ref('')

// Read failures stay with the affected panel. Only explicit actions use transient feedback.
const actionErrors = [errorMessage, antiCorrosionCommissionError, cuttingScheduleError, weldingScheduleError, futureScheduleError]
const actionMessages = [antiCorrosionCommissionMessage, cuttingScheduleMessage, weldingScheduleMessage, futureScheduleMessage]
for (const source of actionErrors) watch(source, message => {
  if (!message) return
  if (message.length > 100) showNotice('error', t('taskFailed'), message)
  else showNotice('error', message)
})
for (const source of actionMessages) watch(source, message => {
  if (message) showNotice('success', message)
})
function beginAction() {
  dismissNotice()
  for (const source of [...actionErrors, ...actionMessages]) source.value = ''
}
const antiCorrosionPreScheduleActiveSheet = ref('')
const antiCorrosionPreScheduleData = ref({
  path: '',
  sheet: '',
  sheets: [],
  total: 0,
  columns: [],
  rows: [],
})
const emptyCuttingData = () => ({
  rows: [],
  total: 0,
  totalOriginalLength: 0,
  totalUsedLength: 0,
  totalRemainingLength: 0,
  averageUtilization: 0,
})
const cuttingData = ref(emptyCuttingData())

function emptyArrivalDashboard() {
  return {
    summaries: {
      pipe: { expectedQty: 0, actualQty: 0, requiredActualQty: 0, extraQty: 0, differenceQty: 0, arrivalRate: 0, materialCount: 0 },
      other: { expectedQty: 0, actualQty: 0, requiredActualQty: 0, extraQty: 0, differenceQty: 0, arrivalRate: 0, materialCount: 0 },
    },
    rows: [],
  }
}

function emptyAntiCorrosionDashboard() {
  return {
    planCount: 0,
    todayPlanCount: 0,
    commissionCount: 0,
    segmentCount: 0,
    totalArea: 0,
    preSchedule: {
      path: '',
      totalRows: 0,
      schedulableRows: 0,
      rejectedRows: 0,
      statusRows: [],
    },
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
    preSchedule: {
      path: '',
      totalRows: 0,
      schedulableRows: 0,
      rejectedRows: 0,
      statusRows: [],
    },
    rows: [],
  }
}

const activeModule = computed(() => {
  return summary.value.modules.find((item) => item.key === route.params.moduleKey) || summary.value.modules[0]
})

const activeModuleTitle = computed(() => {
  return localizedModuleTitle(activeModule.value)
})

const showMaterialLocking = computed(() => activeModule.value?.key === 'materialLocking')
const showCuttingVisualization = computed(() => activeModule.value?.key === 'cutting')
const showInitializationStats = computed(() => activeModule.value?.key === 'initialization')
const showWeldingDashboard = computed(() => activeModule.value?.key === 'welding')
const showFutureSchedule = computed(() => activeModule.value?.key === 'schedule')
const showCuttingChart = computed(() => showMaterialLocking.value)
const showArrivalTabs = computed(() => activeModule.value?.key === 'arrival')
const showAntiCorrosionPreSchedule = computed(() => activeModule.value?.key === 'antiCorrosion')
const antiCorrosionPreScheduleAction = computed(() => {
  return activeModule.value?.actions?.find((action) => action.key === 'anti-corrosion-pre-schedule') || null
})
const antiCorrosionOverviewActions = computed(() => {
  return activeModule.value?.actions?.filter((action) => action.key !== 'anti-corrosion-pre-schedule') || []
})
const cuttingOverviewActions = computed(() => {
  return activeModule.value?.actions?.filter((action) => action.key !== 'weld-pre-schedule') || []
})
const cuttingPreScheduleAction = computed(() => {
  return activeModule.value?.actions?.find((action) => action.key === 'weld-pre-schedule') || null
})
const materialLockingAction = computed(() => {
  return activeModule.value?.actions?.find((action) => action.key === 'material-locking') || null
})
const futureScheduleAction = computed(() => {
  return activeModule.value?.actions?.find((action) => action.key === 'future-schedule') || null
})
const weldingScheduleAction = computed(() => {
  return activeModule.value?.actions?.find((action) => action.key === 'auto-weld-schedule') || null
})
const weldingScheduleDefaults = computed(() => weldingScheduleAction.value?.defaults || {})
const cuttingScheduleDefaults = computed(() => cuttingOverviewActions.value.find((action) => action.key === 'cutting-schedule')?.defaults || {})
const futureScheduleDefaults = computed(() => futureScheduleAction.value?.defaults || {})
const futureScheduleDateModeOptions = computed(() => [
  { title: t('autoGenerateDates'), value: 'auto' },
  { title: t('manualSelectDates'), value: 'manual' },
])
const pipelineConcentrationDimensionOptions = computed(() => [
  { title: t('segmentConcentration'), value: 'segment' },
  { title: t('weldConcentration'), value: 'weld' },
])
const materialLockingSelectionModeOptions = computed(() => [
  { title: t('autoSelectWelds'), value: 'auto' },
  { title: t('manualSelectWelds'), value: 'manual' },
])
const scheduleCalendarStart = computed(() => `${new Date().getFullYear()}-01-01`)
const scheduleCalendarEnd = computed(() => `${new Date().getFullYear() + 3}-12-31`)
const calendarWeekendDates = computed(() => weekendDatesBetween(scheduleCalendarStart.value, scheduleCalendarEnd.value))
const {
  manual: manualWeldDateList, holidays: holidayDateList, canceled: canceledWeekendDateList,
  calendar: holidayCalendarDateList, set: setDateList, updateStart: updateWeldStartDate,
  updateHolidays: updateHolidayDateList, sync: syncWeekendHolidayDates,
} = useScheduleCalendar(futureScheduleConfig, calendarWeekendDates)
const {
  manual: weldingManualDateList, calendar: weldingHolidayCalendarDateList,
  updateStart: updateWeldingStartDate, updateManual: updateWeldingManualDateList,
  updateHolidays: updateWeldingHolidayDateList,
  sync: syncWeldingWeekendHolidayDates,
  applyDefaults: applyWeldingScheduleDefaults,
} = useScheduleCalendar(weldingScheduleConfig, calendarWeekendDates, { welding: true })
const {
  manual: cuttingManualDateList, calendar: cuttingHolidayCalendarDateList,
  updateStart: updateCuttingStartDate, updateManual: updateCuttingManualDateList,
  updateHolidays: updateCuttingHolidayDateList,
  applyDefaults: applyCuttingScheduleDefaults,
} = useScheduleCalendar(cuttingScheduleOptions, calendarWeekendDates)
const {
  manual: antiCorrosionManualDateList, calendar: antiCorrosionHolidayCalendarDateList,
  updateStart: updateAntiCorrosionStartDate, updateManual: updateAntiCorrosionManualDateList,
  updateHolidays: updateAntiCorrosionHolidayDateList,
  sync: syncAntiCorrosionWeekendHolidayDates,
} = useScheduleCalendar(antiCorrosionCommissionOptions, calendarWeekendDates)
const loadArrivalDashboard = useDashboardRead(
  () => showArrivalTabs.value, fetchArrivalDashboard,
  arrivalDashboard, arrivalDashboardLoading, arrivalDashboardError,
  'arrivalDashboardReadFailed', () => { arrivalDashboard.value = emptyArrivalDashboard() })
const loadWeldingDashboard = useDashboardRead(
  () => showWeldingDashboard.value || showFutureSchedule.value, fetchWeldingDashboard,
  weldingDashboard, weldingDashboardLoading, weldingDashboardError,
  'weldingDashboardReadFailed', resetWeldingDashboard)
const loadCuttingDashboard = useDashboardRead(
  () => showCuttingVisualization.value || showFutureSchedule.value, fetchCuttingDashboard,
  cuttingDashboard, cuttingDashboardLoading, cuttingDashboardError,
  'cuttingDashboardReadFailed', () => { cuttingDashboard.value = emptyCuttingDashboard() })
const loadAntiCorrosionDashboard = useDashboardRead(
  () => showAntiCorrosionPreSchedule.value || showFutureSchedule.value, fetchAntiCorrosionDashboard,
  antiCorrosionDashboard, antiCorrosionDashboardLoading, antiCorrosionDashboardError,
  'antiCorrosionDashboardReadFailed', () => { antiCorrosionDashboard.value = emptyAntiCorrosionDashboard() })
const { arrivalError, todayError, withdrawalError, withdrawing, arrivalFiles, todayArrival,
    arrivalFileDetail, selectedArrivalFile, selectedArrivalSheet, arrivalImportFeedback, arrivalSubmitting,
    arrivalLoading, loadTodayArrival, loadArrivalFiles, changeArrivalFile, changeArrivalSheet, confirmArrivalImport, withdrawArrival } = useArrival(showArrivalTabs, loadArrivalDashboard)

const arrivalFileTableColumns = computed(() => [
  { field: 'name', title: t('fileName'), width: 300 },
  { field: 'sizeText', title: t('size'), width: 120 },
  { field: 'updatedText', title: t('updatedAt'), width: 190 },
])
const arrivalSummaryTableColumns = computed(() => [
  { field: 'label', title: t('metric'), width: 150 },
  { field: 'value', title: t('quantity'), width: 130 },
])
const arrivalFileRows = computed(() => {
  return arrivalFiles.value.files.map((row) => ({
    ...row,
    sizeText: formatSize(row.size),
    updatedText: formatTime(row.updatedAt),
  }))
})
const arrivalFileOptions = computed(() => arrivalFiles.value.files.map((file) => ({
  title: file.name,
  value: file.name,
})))
const todayArrivalColumns = computed(() => buildDynamicColumns(todayArrival.value.columns))
const arrivalFileDetailColumns = computed(() => buildDynamicColumns(arrivalFileDetail.value.columns))
const futurePendingPreviewColumns = computed(() => buildDynamicColumns(futurePendingPreview.value.columns))
const cuttingPendingPreviewColumns = computed(() => buildDynamicColumns(cuttingPendingPreview.value.columns))
const weldingPendingPreviewColumns = computed(() => buildDynamicColumns(weldingPendingPreview.value.columns))
const todayArrivalSummaryRows = computed(() => buildArrivalSummaryRows(todayArrival.value.summary))
const arrivalFileDetailSummaryRows = computed(() => buildArrivalSummaryRows(arrivalFileDetail.value.summary))
const preScheduleTableColumns = computed(() => {
  return preScheduleData.value.columns.map((column) => ({
    field: column,
    title: column,
    width: 150,
  }))
})
const materialLockingSelectionTableColumns = computed(() => buildDynamicColumns(materialLockingSelectionColumns.value))
const futureScheduleSelectionTableColumns = computed(() => buildDynamicColumns(futureScheduleSelectionColumns.value))
const canSelectMaterialLockingResultRows = computed(() => (
  showMaterialLocking.value && preScheduleActiveSheet.value === '预排产匹配结果'
))

function buildDynamicColumns(columns) {
  return (columns || []).map((column) => ({
    field: column,
    title: column || '-',
    width: Math.max(140, Math.min(String(column || '').length * 16 + 56, 280)),
  }))
}

function buildArrivalSummaryRows(summary = {}) {
  return [
    { label: t('arrivalMaterialRows'), value: summary.materialRows || 0 },
    { label: t('arrivalPipeRows'), value: summary.pipeRows || 0 },
    { label: t('arrivalFittingRows'), value: summary.fittingRows || 0 },
    { label: t('arrivalPipeCount'), value: summary.pipeCount || 0 },
    { label: t('arrivalTotalQuantity'), value: summary.totalQuantity || 0 },
  ]
}

function manualSelectionColumns(columns) {
  return (columns || []).filter((column) => !MANUAL_SELECTION_COMMON_FIELDS.has(column))
}

function isTruthyCell(value) {
  const text = String(value ?? '').trim().toLowerCase()
  return ['true', '1', 'yes', 'y', '是', '已到货'].includes(text)
}

function isHolidaySelectedDate(value) {
  const date = formatDateForInput(value)
  return Boolean(date && futureScheduleConfig.value.skipHolidays && holidayCalendarDateList.value.includes(date))
}

function resolveHolidayConflict(confirmed) {
  const resolver = holidayConflictDialog.value.resolve
  holidayConflictDialog.value.show = false
  holidayConflictDialog.value.resolve = null
  if (resolver) resolver(confirmed)
}

function askHolidayConflict(dates) {
  holidayConflictDialog.value.dates = dates
  holidayConflictDialog.value.show = true
  return new Promise((resolve) => {
    holidayConflictDialog.value.resolve = resolve
  })
}

function markDateAsWorkday(value) {
  const date = formatDateForInput(value)
  if (!date) return
  if (isWeekendDate(date)) {
    setDateList('canceledWeekendDates', Array.from(new Set([...canceledWeekendDateList.value, date])).sort())
    return
  }
  setDateList('holidayDates', holidayDateList.value.filter((item) => item !== date).sort())
}

async function updateManualWeldDateList(value) {
  const nextDates = Array.isArray(value) ? Array.from(new Set(value.map(formatDateForInput).filter(Boolean))).sort() : parseDateList(value)
  const current = new Set(manualWeldDateList.value)
  const addedHolidayDates = nextDates.filter((date) => !current.has(date) && isHolidaySelectedDate(date))

  if (!addedHolidayDates.length) {
    setDateList('manualWeldDates', nextDates)
    return
  }

  const confirmed = await askHolidayConflict(addedHolidayDates)
  if (confirmed) {
    addedHolidayDates.forEach(markDateAsWorkday)
    setDateList('manualWeldDates', nextDates)
    return
  }

  const rejected = new Set(addedHolidayDates)
  setDateList('manualWeldDates', nextDates.filter((date) => !rejected.has(date)))
}


function ensureModuleRoute() {
  if (!summary.value.modules.length) return
  const hasModule = summary.value.modules.some((item) => item.key === route.params.moduleKey)
  if (!hasModule) {
    router.replace(`/pipecloud/prefab/${summary.value.modules[0].key}`)
  }
}

const { cuttingTooltip, formatLength, releaseCuttingVTable, renderCuttingVTable, setupCuttingResizeObserver, setCuttingTableContainer } = useCuttingChart(cuttingData, showCuttingChart)
const loadInitializationStatsRead = useWorkspaceRead('initializationStatsReadFailed', initializationLoading, initializationError)
function loadInitializationStats(options={}) {
  if (!showInitializationStats.value) return
  return loadInitializationStatsRead.run(signal => fetchInitializationStats(selectedProjectParams(), {signal}), async payload => {
    initializationStats.value = payload
  }, {signal:options.signal, failure:()=>{
      initializationStats.value = emptyInitializationStats()
  }})
}

function resetWeldingDashboard() {
  weldingDashboard.value = {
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

const {load:loadPreScheduleRows, change:changePreScheduleSheet} = useScheduleRows(
  () => showCuttingVisualization.value || showMaterialLocking.value,
  (params, options) => (showMaterialLocking.value ? fetchMaterialLockingRows : fetchCuttingPreSchedule)(params, options),
  preScheduleData, preScheduleActiveSheet, preScheduleLoading, preScheduleError,
  'preScheduleReadFailed', () => {materialLockingResultSelectedRows.value=[]})
const {load:loadAntiCorrosionPreScheduleRows, change:changeAntiCorrosionPreScheduleSheet} = useScheduleRows(
  () => showAntiCorrosionPreSchedule.value, fetchAntiCorrosionPreSchedule,
  antiCorrosionPreScheduleData, antiCorrosionPreScheduleActiveSheet, antiCorrosionPreScheduleLoading,
  antiCorrosionPreScheduleError, 'antiCorrosionPreScheduleReadFailed')
const {load:loadWeldingPreScheduleRows, change:changeWeldingPreScheduleSheet} = useScheduleRows(
  () => showWeldingDashboard.value, fetchWeldingPreSchedule,
  weldingPreScheduleData, weldingPreScheduleActiveSheet, weldingPreScheduleLoading,
  weldingPreScheduleError, 'weldingPreScheduleReadFailed')
function changeAntiCorrosionCommissionPreviewSheet(sheet) {
  const file = antiCorrosionPendingPreview.value.file || antiCorrosionPendingStage.value?.files?.[0]
  if (!file) return
  return loadAntiCorrosionPendingFile(file, sheet)
}

const loadCuttingVisualizationRead = useWorkspaceRead('cuttingVisualizationReadFailed', cuttingLoading, cuttingError)
function loadCuttingVisualization(options={}) {
  if (!showMaterialLocking.value) return
  return loadCuttingVisualizationRead.run(signal => fetchCuttingVisualization(selectedProjectParams(), {signal}), async payload => {
    cuttingData.value = payload
    if (showCuttingChart.value) {
      await renderCuttingVTable()
      setupCuttingResizeObserver()
    }
  }, {signal:options.signal, failure:()=>{
      cuttingData.value = emptyCuttingData()
      releaseCuttingVTable()
  }})
}

const { cancelWorkspaceLoad, runWorkspaceLoad, scheduleWorkspaceLoad, refreshWorkspace } = useWorkspaceRefresh(
  ensureModuleRoute, [
    loadInitializationStats, loadTodayArrival, loadArrivalFiles, loadArrivalDashboard,
    loadWeldingDashboard, options => loadWeldingPreScheduleRows(undefined, options),
    loadAntiCorrosionDashboard, options => loadAntiCorrosionPreScheduleRows(undefined, options),
    loadCuttingVisualization, loadCuttingDashboard, options => loadPreScheduleRows(undefined, options),
  ], loadSummary,
)
provide('retryWorkspace', refreshWorkspace)

async function executeAction(actionKey) {
  const project=selectedProjectId.value
  beginAction()
  if (actionKey === 'arrival-library') {
    const shouldContinue = await confirmExistingMaterialLibraries()
    if (!shouldContinue) return
  }
  if (actionKey === 'material-locking' && preScheduleOptions.value.selectionMode === 'manual') {
    if (!materialLockingSelectedRows.value.length) {
      errorMessage.value = t('manualMaterialLockingNeedsSelection')
      return
    }
  }
  if (actionKey === 'anti-corrosion-schedule' && !String(antiCorrosionPreScheduleData.value.path || '').trim()) {
    antiCorrosionCommissionError.value = t('antiCorrosionCommissionNeedsPreSchedule')
    return
  }
  if (actionKey === 'anti-corrosion-schedule' && antiCorrosionCommissionOptions.value.selectionMode === 'manual') {
    if (!antiCorrosionSelectedRows.value.length) {
      antiCorrosionCommissionError.value = t('manualAntiCorrosionCommissionNeedsSelection')
      return
    }
  }
  if (actionKey === 'cutting-schedule' && cuttingScheduleOptions.value.selectionMode === 'manual') {
    if (!cuttingScheduleSelectedRows.value.length) {
      cuttingScheduleError.value = t('manualCuttingScheduleNeedsSelection')
      return
    }
  }
  const options = actionOptionsPayload(actionKey)
  if (actionKey === 'auto-weld-schedule') {
    await discardPendingStage(weldingPendingStage)
    weldingScheduleError.value = ''
    weldingScheduleMessage.value = ''
    weldingPendingStage.value = null
    resetWeldingPendingPreview()
  }
  if (actionKey === 'cutting-schedule') {
    await discardPendingStage(cuttingPendingStage)
    cuttingScheduleError.value = ''
    cuttingScheduleMessage.value = ''
    cuttingPendingStage.value = null
    resetCuttingPendingPreview()
  }
  if (actionKey === 'anti-corrosion-schedule') {
    await discardPendingStage(antiCorrosionPendingStage)
    antiCorrosionCommissionError.value = ''
    antiCorrosionCommissionMessage.value = ''
    antiCorrosionPendingStage.value = null
    resetAntiCorrosionPendingPreview()
  }
  if (project!==selectedProjectId.value) return
  const succeeded = await runAction(actionKey, options)
  if (!succeeded || project!==selectedProjectId.value) return
  if (!lastRun.value?.stageToken) showNotice('success', t('operationDone'))
  if (actionKey === 'auto-weld-schedule') {
    const payload = lastRun.value || {}
    if (payload.ok && payload.stageToken) {
      const files = buildStagedFileRows(payload.stagedFiles || [])
      weldingPendingStage.value = {
        token: payload.stageToken,
        projectId: selectedProjectId.value,
        files,
      }
      weldingScheduleMessage.value = t('plansStagedForSave', { count: payload.stagedFiles?.length || 0 })
      if (files[0]) {
        await loadWeldingPendingFile(files[0])
      }
    } else if (payload.ok) {
      weldingPendingStage.value = null
      weldingScheduleMessage.value = t('allPlansGenerated')
    }
  }
  if (actionKey === 'cutting-schedule') {
    const payload = lastRun.value || {}
    if (payload.ok && payload.stageToken) {
      const files = buildStagedFileRows(payload.stagedFiles || [])
      cuttingPendingStage.value = {
        token: payload.stageToken,
        projectId: selectedProjectId.value,
        files,
      }
      cuttingScheduleMessage.value = t('cuttingScheduleStagedForSave', { count: files.length })
      if (files[0]) {
        await loadCuttingPendingFile(files[0])
      }
    }
  }
  if (actionKey === 'anti-corrosion-schedule') {
    const payload = lastRun.value || {}
    if (payload.ok && payload.stageToken) {
      const files = buildStagedFileRows(payload.stagedFiles || [])
      antiCorrosionPendingStage.value = {
        token: payload.stageToken,
        projectId: selectedProjectId.value,
        files,
      }
      antiCorrosionCommissionMessage.value = t('commissionStagedForSave', { count: files.length })
      if (files[0]) {
        await loadAntiCorrosionPendingFile(files[0])
      }
    }
  }
  if(project!==selectedProjectId.value)return
  const reads = new Set()
  if (showInitializationStats.value) reads.add(loadInitializationStats)
  if (showCuttingVisualization.value && ['weld-pre-schedule', 'cutting-schedule'].includes(actionKey)) {
    reads.add(loadCuttingDashboard).add(loadPreScheduleRows)
  }
  if (showMaterialLocking.value && actionKey === 'material-locking') {
    reads.add(loadPreScheduleRows).add(loadCuttingVisualization)
  }
  if (showWeldingDashboard.value && ['welding-pre-schedule', 'auto-weld-schedule'].includes(actionKey)) {
    reads.add(loadWeldingDashboard).add(loadWeldingPreScheduleRows)
  }
  if (showAntiCorrosionPreSchedule.value && ['anti-corrosion-pre-schedule', 'anti-corrosion-schedule'].includes(actionKey)) {
    reads.add(loadAntiCorrosionDashboard).add(loadAntiCorrosionPreScheduleRows)
  }
  if (reads.size) reads.add(loadSummary)
  if (showArrivalTabs.value) reads.add(loadArrivalDashboard)
  await Promise.all([...reads].map(read => read()))
}

function confirmInitializationLeave() {
  if (runningKey.value !== 'prefab-weld-library') return Promise.resolve(true)
  return new Promise((resolve) => {
    initializationLeaveDialog.value = { show: true, resolve }
  })
}

async function resolveInitializationLeave(shouldLeave) {
  const resolve = initializationLeaveDialog.value.resolve
  initializationLeaveDialog.value = { show: false, resolve: null }
  if (shouldLeave) await cancelRunningInitialization()
  resolve?.(shouldLeave)
}

function handleInitializationBeforeUnload(event) {
  beaconDiscardAllPendingStages()
  if (runningKey.value !== 'prefab-weld-library') return
  event.preventDefault()
  event.returnValue = t('initializationLeavePrompt')
  cancelRunningInitialization({ keepalive: true })
}

function existingMaterialLibraryFiles() {
  const libraryNames = new Set([
    '库管理/管子材料库.xlsx',
    '库管理/管件法兰材料库.xlsx',
    '库管理/防腐管子材料库.xlsx',
    '库管理/防腐管件法兰材料库.xlsx',
  ])
  return (summary.value.modules || [])
    .flatMap((module) => module.files || [])
    .filter((file) => libraryNames.has(file.name) && Number(file.count || 0) > 0)
    .map((file) => file.name.replace('库管理/', '').replace('.xlsx', ''))
}

function confirmExistingMaterialLibraries() {
  const files = existingMaterialLibraryFiles()
  if (!files.length) return Promise.resolve(true)
  return new Promise((resolve) => {
    materialLibraryConfirmDialog.value = {
      show: true,
      files,
      resolve,
    }
  })
}

function resolveMaterialLibraryConfirmation(confirmed) {
  const resolve = materialLibraryConfirmDialog.value.resolve
  materialLibraryConfirmDialog.value = {
    show: false,
    files: [],
    resolve: null,
  }
  resolve?.(confirmed)
}

const loadMaterialLockingSelectionRows = useWeldSelection({
  mode: () => preScheduleOptions.value.selectionMode, selected:materialLockingSelectedRows,
  rows:materialLockingSelectionRows, columns:materialLockingSelectionColumns,
  loading:materialLockingSelectionLoading, error:materialLockingSelectionError,
  key:'materialLockingSelectionReadFailed', describe:manualSelectionColumns,
})
const loadFutureScheduleSelectionRows = useWeldSelection({
  mode: () => futureScheduleConfig.value.selectionMode, selected:futureScheduleSelectedRows,
  rows:futureScheduleSelectionRows, columns:futureScheduleSelectionColumns,
  loading:futureScheduleSelectionLoading, error:futureScheduleSelectionError,
  key:'futureScheduleSelectionReadFailed', describe:manualSelectionColumns,
  include:row => isTruthyCell(row?.['材料到货状态']) && !isTruthyCell(row?.['材料焊接状态']),
})
function actionOptionsPayload(actionKey) {
  if (actionKey === 'prefab-weld-library') {
    return { ...initializationOptions.value }
  }
  if (actionKey === 'weld-pre-schedule') {
    return {}
  }
  if (actionKey === 'material-locking') {
    const options = { ...preScheduleOptions.value }
    if (options.selectionMode === 'manual') {
      options.selectedLibrarySeqs = materialLockingSelectedRows.value
        .map((row) => row?.['库序号'])
        .filter((value) => value !== undefined && value !== null && String(value).trim() !== '')
    }
    return options
  }
  if (actionKey === 'anti-corrosion-pre-schedule') {
    return { ...antiCorrosionPreScheduleOptions.value }
  }
  if (actionKey === 'anti-corrosion-schedule') {
    const options = {
      ...antiCorrosionCommissionOptions.value,
      stageOnly: true,
    }
    if (options.selectionMode === 'manual') {
      options.selectedLibrarySeqs = antiCorrosionSelectedRows.value
        .map((row) => row?.['库序号'])
        .filter((value) => value !== undefined && value !== null && String(value).trim() !== '')
    }
    return options
  }
  if (actionKey === 'auto-weld-schedule') {
    return { ...generationOptionsPayload(weldingScheduleConfig.value), stageOnly: true }
  }
  if (actionKey === 'cutting-schedule') {
    const options = {
      ...cuttingScheduleOptions.value,
      stageOnly: true,
    }
    if (options.selectionMode === 'manual') {
      options.selectedLibrarySeqs = cuttingScheduleSelectedRows.value
        .map((row) => row?.['库序号'])
        .filter((value) => value !== undefined && value !== null && String(value).trim() !== '')
    }
    return options
  }
  return {}
}

const { materialReleaseConfirmDialog, materialLockingReleaseLoading, resolveMaterialReleaseConfirmation, releaseSelectedMaterialLocks } = useMaterialLocking({ beginAction, materialLockingResultSelectedRows, loadPreScheduleRows, loadCuttingVisualization })
function generationOptionsPayload(config) {
  return Object.entries(config).reduce((payload, [key, value]) => {
    if (value !== '' && value !== null && value !== undefined) {
      payload[key] = value
    }
    return payload
  }, {})
}

function futureScheduleOptionsPayload() {
  const options = { ...generationOptionsPayload(futureScheduleConfig.value), stageOnly: true }
  if (options.selectionMode === 'manual') {
    options.selectedLibrarySeqs = futureScheduleSelectedRows.value
      .map((row) => row?.['库序号'])
      .filter((value) => value !== undefined && value !== null && String(value).trim() !== '')
  }
  return options
}

function buildStagedFileRows(files) {
  return (files || []).map((file) => {
    const path = typeof file === 'string' ? file : file.path
    const parts = String(path || '').includes(':')
      ? String(path || '').split(':')
      : String(path || '').split(/[\\/]/)
    const name = typeof file === 'string' ? parts.at(-1) : (file.name || file.fileName)
    const planKey = typeof file === 'string' ? parts[0] : file.planKey
    const planDate = typeof file === 'string' ? parts[1] || '' : file.planDate
    return {
      path,
      sourceKey: typeof file === 'string' ? '' : file.sourceKey,
      name,
      displayName: name,
      planKey,
      planType: typeof file === 'string' ? parts[0] : (file.planName || file.planKey),
      planDate,
      weldDate: typeof file === 'string' ? parts[1] || '' : file.weldDate,
      cutDate: typeof file === 'string' ? '' : file.cutDate,
      sizeText: typeof file === 'string' ? '-' : formatSize(file.size),
      updatedText: typeof file === 'string' ? '-' : formatTime(file.updatedAt),
    }
  })
}

function changeFuturePendingSheet(sheet) {
  const file = futurePendingPreview.value.file
  if (!file) return
  return loadFuturePendingFile(file, sheet)
}

async function executeFutureSchedule() {
  const project = selectedProjectId.value
  beginAction()
  if (!futureScheduleAction.value || runningKey.value) return
  if (futureScheduleConfig.value.selectionMode === 'manual' && !futureScheduleSelectedRows.value.length) {
    futureScheduleError.value = t('futureScheduleNeedsSelection')
    return
  }
  futureScheduleLoading.value = true
  futureScheduleError.value = ''
  futureScheduleMessage.value = ''
  await discardPendingStage(futurePendingStage)
  resetFuturePendingPreview()
  try {
    if (project!==selectedProjectId.value || !await runAction('future-schedule', futureScheduleOptionsPayload()) || project!==selectedProjectId.value) return
    const payload = lastRun.value
    summary.value.modules = payload.summary || summary.value.modules
    if (payload.stageToken) {
      const stagedFiles = buildStagedFileRows(payload.stagedFiles || [])
      futurePendingStage.value = {
        token: payload.stageToken,
        projectId: selectedProjectId.value,
        files: stagedFiles,
      }
      futureScheduleMessage.value = t('plansStagedForSave', { count: payload.stagedFiles?.length || 0 })
      if (stagedFiles.length) {
        await loadFuturePendingFile(stagedFiles[0])
      }
    } else {
      futureScheduleMessage.value = t('allPlansGenerated')
      await Promise.all([loadSummary(), loadWeldingDashboard()])
    }
  } catch (error) {
    if(project!==selectedProjectId.value)return
    futureScheduleError.value = t('futureScheduleGenerateFailed', { message: error.message })
  } finally {
    futureScheduleLoading.value = false
  }
}

const { saveAntiCorrosionPendingStage, saveCuttingPendingStage, saveWeldingPendingStage, saveFuturePendingStage } = usePlanSave(
  beginAction, {
    antiCorrosion: [antiCorrosionPendingStage, antiCorrosionCommissionMessage, antiCorrosionCommissionError, antiCorrosionStageSaving],
    cutting: [cuttingPendingStage, cuttingScheduleMessage, cuttingScheduleError, cuttingStageSaving],
    welding: [weldingPendingStage, weldingScheduleMessage, weldingScheduleError, weldingStageSaving],
    future: [futurePendingStage, futureScheduleMessage, futureScheduleError, futureStageSaving],
  },
  { loadAntiCorrosionDashboard, loadAntiCorrosionPreScheduleRows, loadCuttingDashboard, loadPreScheduleRows, loadWeldingDashboard },
)

watch(() => summary.value.modules, ensureModuleRoute)
watch(
  [
    () => futureScheduleConfig.value.skipHolidays,
    () => futureScheduleConfig.value.dateMode,
    () => futureScheduleConfig.value.weldStartDate,
    () => futureScheduleConfig.value.maxDays,
    () => futureScheduleConfig.value.manualWeldDates,
    () => futureScheduleConfig.value.cuttingLeadDays,
    () => futureScheduleConfig.value.antiCorrosionLeadDays,
    () => futureScheduleDefaults.value.weldStartDate,
    () => futureScheduleDefaults.value.cuttingLeadDays,
    () => futureScheduleDefaults.value.antiCorrosionLeadDays,
  ],
  syncWeekendHolidayDates,
  { immediate: true },
)
watch(
  [
    () => weldingScheduleConfig.value.skipHolidays,
    () => weldingScheduleConfig.value.dateMode,
    () => weldingScheduleConfig.value.weldStartDate,
    () => weldingScheduleConfig.value.maxDays,
    () => weldingScheduleConfig.value.manualWeldDates,
    () => weldingScheduleDefaults.value.weldStartDate,
    () => weldingScheduleDefaults.value.weldDate,
  ],
  syncWeldingWeekendHolidayDates,
  { immediate: true },
)
watch(weldingScheduleDefaults, applyWeldingScheduleDefaults, { immediate: true })
watch(cuttingScheduleDefaults, applyCuttingScheduleDefaults, { immediate: true })
watch(
  [
    () => antiCorrosionCommissionOptions.value.skipHolidays,
    () => antiCorrosionCommissionOptions.value.dateMode,
    () => antiCorrosionCommissionOptions.value.weldStartDate,
    () => antiCorrosionCommissionOptions.value.maxDays,
    () => antiCorrosionCommissionOptions.value.manualWeldDates,
  ],
  syncAntiCorrosionWeekendHolidayDates,
  { immediate: true },
)
watch(() => route.params.moduleKey, () => {
  beginAction()
  ensureModuleRoute()
  if (!showMaterialLocking.value) {
    releaseCuttingVTable()
  }
  scheduleWorkspaceLoad()
})
const antiCorrosionPreScheduleTableColumns = computed(() => {
  const columns = antiCorrosionCommissionOptions.value.selectionMode === 'manual'
    ? manualSelectionColumns(antiCorrosionPreScheduleData.value.columns)
    : antiCorrosionPreScheduleData.value.columns
  return buildDynamicColumns(columns)
})
const weldingPreScheduleTableColumns = computed(() => {
  return buildDynamicColumns(weldingPreScheduleData.value.columns)
})
const antiCorrosionCommissionPreviewColumns = computed(() => {
  return buildDynamicColumns(antiCorrosionPendingPreview.value.columns)
})
function pendingStageRefs() {
  return [
    antiCorrosionPendingStage,
    cuttingPendingStage,
    weldingPendingStage,
    futurePendingStage,
  ]
}

function stageProjectParams(stage) {
  const params = new URLSearchParams()
  const projectId = stage?.projectId || selectedProjectId.value
  if (projectId) params.set('project_id', String(projectId))
  return params
}

async function discardPendingStage(stageRef) {
  const stage = stageRef.value
  if (!stage?.token) return
  stageRef.value = null
  try {
    await discardStagedPlans(stageProjectParams(stage), [stage.token])
  } catch {
    // The backend TTL cleanup remains the fallback when navigation happens
    // during a network interruption.
  }
}

async function discardAllPendingStages() {
  await Promise.allSettled(pendingStageRefs().map((stageRef) => discardPendingStage(stageRef)))
}

function beaconDiscardAllPendingStages() {
  const groups = new Map()
  pendingStageRefs().forEach((stageRef) => {
    const stage = stageRef.value
    if (!stage?.token) return
    const params = stageProjectParams(stage).toString()
    if (!groups.has(params)) groups.set(params, [])
    groups.get(params).push(stage.token)
  })
  groups.forEach((tokens, params) => beaconDiscardStagedPlans(params, tokens))
}

watch(selectedProjectId, async (project) => {
  beginAction()
  releaseCuttingVTable()
  cuttingData.value=emptyCuttingData()
  initializationStats.value=emptyInitializationStats()
  antiCorrosionSelectedRows.value=[]
  cancelWorkspaceLoad()
  await discardAllPendingStages()
  if(project!==selectedProjectId.value)return
  scheduleWorkspaceLoad({ includeSummary: true })
})

useMobilePullToRefresh(refreshWorkspace)

onMounted(async () => {
  window.addEventListener('beforeunload', handleInitializationBeforeUnload)
  await runWorkspaceLoad({ includeSummary: !summary.value.modules.length })
})

onBeforeRouteLeave(async () => {
  const shouldLeave = await confirmInitializationLeave()
  if (shouldLeave) await discardAllPendingStages()
  return shouldLeave
})

onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', handleInitializationBeforeUnload)
  beaconDiscardAllPendingStages()
  cancelWorkspaceLoad()
})
</script>

<template>
  <PrefabWorkspaceHeader :title="activeModuleTitle || t('workspaceTitle')" :description="t('workspaceDescription')">
    <template #actions>
      <v-btn class="desktop-refresh-action" color="secondary" variant="tonal" :loading="loading || cuttingLoading || weldingDashboardLoading" prepend-icon="mdi-refresh" @click="refreshWorkspace">{{ t('refreshStatus') }}</v-btn>
    </template>
  </PrefabWorkspaceHeader>
  <div v-if="runningKey && lastRun?.stdout && !lastRun.ok" role="status" class="text-body-2 py-2">
    {{ lastRun.stdout }}
  </div>

  <InitializationModule
    v-if="activeModule && showInitializationStats"
    :active-module="activeModule"
    :active-module-title="activeModuleTitle"
    :initialization-loading="initializationLoading"
    :initialization-stats="initializationStats"
    :initialization-error="initializationError"
    :initialization-options="initializationOptions"
    :running-key="runningKey"
    @execute-action="executeAction"
  />

  <ArrivalModule
    v-else-if="activeModule && showArrivalTabs"
    :active-module="activeModule"
    :active-module-title="activeModuleTitle"
    :arrival-active-tab="arrivalActiveTab"
    :arrival-loading="arrivalLoading || arrivalSubmitting"
    :arrival-error="arrivalError"
    :today-error="todayError"
    :withdrawing="withdrawing"
    :withdrawal-error="withdrawalError"
    @clear-withdrawal-error="withdrawalError = ''"
    :arrival-dashboard="arrivalDashboard"
    :arrival-dashboard-loading="arrivalDashboardLoading"
    :arrival-dashboard-error="arrivalDashboardError"
    :today-arrival="todayArrival"
    :today-arrival-summary-rows="todayArrivalSummaryRows"
    :arrival-summary-table-columns="arrivalSummaryTableColumns"
    :today-arrival-columns="todayArrivalColumns"
    :arrival-file-options="arrivalFileOptions"
    :selected-arrival-file="selectedArrivalFile"
    :selected-arrival-sheet="selectedArrivalSheet"
    :arrival-file-detail="arrivalFileDetail"
    :arrival-file-detail-summary-rows="arrivalFileDetailSummaryRows"
    :arrival-file-detail-columns="arrivalFileDetailColumns"
    :arrival-files="arrivalFiles"
    :arrival-file-rows="arrivalFileRows"
    :arrival-file-table-columns="arrivalFileTableColumns"
    :arrival-import-feedback="arrivalImportFeedback"
    @change-tab="arrivalActiveTab = $event"
    @refresh-today-arrival="loadTodayArrival"
    @refresh-arrival-dashboard="loadArrivalDashboard"
    @refresh-arrival-files="loadArrivalFiles"
    @confirm-arrival-import="confirmArrivalImport"
    @withdraw-arrival="withdrawArrival"
    @change-arrival-file="changeArrivalFile"
    @change-arrival-sheet="changeArrivalSheet"
  />

  <CuttingModule
    v-else-if="activeModule && showMaterialLocking"
    :active-module="activeModule"
    :active-module-title="activeModuleTitle"
    :show-dashboard="false"
    :show-visualization="true"
    pre-schedule-title-key="materialMatchingLocking"
    result-tip-key="materialMatchingLockingResultTip"
    :dashboard="cuttingDashboard"
    :dashboard-loading="cuttingDashboardLoading"
    :dashboard-error="cuttingDashboardError"
    :pre-schedule-loading="preScheduleLoading"
    :pre-schedule-data="preScheduleData"
    :pre-schedule-active-sheet="preScheduleActiveSheet"
    :pre-schedule-error="preScheduleError"
    :pre-schedule-table-columns="preScheduleTableColumns"
    :pre-schedule-result-selectable="canSelectMaterialLockingResultRows"
    :pre-schedule-result-selected-count="materialLockingResultSelectedRows.length"
    :release-materials-loading="materialLockingReleaseLoading"
    :cutting-loading="cuttingLoading"
    :cutting-data="cuttingData"
    :cutting-error="cuttingError"
    :cutting-tooltip="cuttingTooltip"
    :cutting-pre-schedule-action="materialLockingAction"
    :cutting-overview-actions="[]"
    show-pre-schedule-options
    :pre-schedule-options="preScheduleOptions"
    :concentration-dimension-options="pipelineConcentrationDimensionOptions"
    :selection-mode-options="materialLockingSelectionModeOptions"
    :manual-selection-loading="materialLockingSelectionLoading"
    :manual-selection-error="materialLockingSelectionError"
    :manual-selection-rows="materialLockingSelectionRows"
    :manual-selection-columns="materialLockingSelectionTableColumns"
    :manual-selection-selected-count="materialLockingSelectedRows.length"
    :running-key="runningKey"
    :format-length="formatLength"
    @execute-action="executeAction"
    @retry-selection="loadMaterialLockingSelectionRows"
    @manual-selection-change="materialLockingSelectedRows = $event.rows || []"
    @result-selection-change="materialLockingResultSelectedRows = $event.rows || []"
    @release-selected-materials="releaseSelectedMaterialLocks"
    @change-pre-schedule-sheet="changePreScheduleSheet"
    @table-container-ready="setCuttingTableContainer"
  />

  <AntiCorrosionModule
    v-else-if="activeModule && showAntiCorrosionPreSchedule"
    :active-module="activeModule"
    :active-module-title="activeModuleTitle"
    :dashboard="antiCorrosionDashboard"
    :dashboard-loading="antiCorrosionDashboardLoading"
    :dashboard-error="antiCorrosionDashboardError"
    :pre-schedule-action="antiCorrosionPreScheduleAction"
    :commission-options="antiCorrosionCommissionOptions"
    :selection-mode-options="materialLockingSelectionModeOptions"
    :selected-pre-schedule-count="antiCorrosionSelectedRows.length"
    :date-mode-options="futureScheduleDateModeOptions"
    :schedule-calendar-start="scheduleCalendarStart"
    :schedule-calendar-end="scheduleCalendarEnd"
    :manual-date-list="antiCorrosionManualDateList"
    :holiday-calendar-date-list="antiCorrosionHolidayCalendarDateList"
    :commission-pending-stage="antiCorrosionPendingStage"
    :commission-stage-saving="antiCorrosionStageSaving"
    :commission-preview-loading="antiCorrosionPendingPreviewLoading"
    :commission-preview-error="antiCorrosionPendingPreviewError"
    :commission-preview-data="antiCorrosionPendingPreview"
    :commission-preview-columns="antiCorrosionCommissionPreviewColumns"
    :overview-actions="antiCorrosionOverviewActions"
    :pre-schedule-error="antiCorrosionPreScheduleError"
    :pre-schedule-loading="antiCorrosionPreScheduleLoading"
    :pre-schedule-data="antiCorrosionPreScheduleData"
    :pre-schedule-active-sheet="antiCorrosionPreScheduleActiveSheet"
    :pre-schedule-table-columns="antiCorrosionPreScheduleTableColumns"
    :running-key="runningKey"
    @execute-action="executeAction"
    @change-pre-schedule-sheet="changeAntiCorrosionPreScheduleSheet"
    @change-commission-preview-sheet="changeAntiCorrosionCommissionPreviewSheet"
    @selection-change="antiCorrosionSelectedRows = $event.rows || []"
    @save-commission-stage="saveAntiCorrosionPendingStage"
    @preview-commission-file="loadAntiCorrosionPendingFile"
    @update-start-date="updateAntiCorrosionStartDate"
    @update-manual-date-list="updateAntiCorrosionManualDateList"
    @update-holiday-date-list="updateAntiCorrosionHolidayDateList"
  />

  <CuttingModule
    v-else-if="activeModule && showCuttingVisualization"
    :active-module="activeModule"
    :active-module-title="activeModuleTitle"
    :dashboard="cuttingDashboard"
    :dashboard-loading="cuttingDashboardLoading"
    :dashboard-error="cuttingDashboardError"
    :pre-schedule-loading="preScheduleLoading"
    :pre-schedule-data="preScheduleData"
    :pre-schedule-active-sheet="preScheduleActiveSheet"
    :pre-schedule-error="preScheduleError"
    :pre-schedule-table-columns="preScheduleTableColumns"
    :cutting-loading="cuttingLoading"
    :cutting-data="cuttingData"
    :cutting-error="cuttingError"
    :cutting-tooltip="cuttingTooltip"
    :cutting-pre-schedule-action="cuttingPreScheduleAction"
    :cutting-overview-actions="cuttingOverviewActions"
    :cutting-pending-stage="cuttingPendingStage"
    :cutting-schedule-message="cuttingScheduleMessage"
    :cutting-schedule-error="cuttingScheduleError"
    :cutting-stage-saving="cuttingStageSaving"
    :cutting-preview-loading="cuttingPendingPreviewLoading"
    :cutting-preview-error="cuttingPendingPreviewError"
    :cutting-preview-data="cuttingPendingPreview"
    :cutting-preview-columns="cuttingPendingPreviewColumns"
    :cutting-schedule-options="cuttingScheduleOptions"
    :cutting-schedule-defaults="cuttingScheduleDefaults"
    :date-mode-options="futureScheduleDateModeOptions"
    :selection-mode-options="materialLockingSelectionModeOptions"
    :manual-selection-selected-count="cuttingScheduleSelectedRows.length"
    :schedule-calendar-start="scheduleCalendarStart"
    :schedule-calendar-end="scheduleCalendarEnd"
    :manual-date-list="cuttingManualDateList"
    :holiday-calendar-date-list="cuttingHolidayCalendarDateList"
    :running-key="runningKey"
    :format-length="formatLength"
    @execute-action="executeAction"
    @change-pre-schedule-sheet="changePreScheduleSheet"
    @table-container-ready="setCuttingTableContainer"
    @preview-cutting-file="loadCuttingPendingFile"
    @change-cutting-preview-sheet="loadCuttingPendingFile(cuttingPendingPreview.file, $event)"
    @save-cutting-stage="saveCuttingPendingStage"
    @update-cutting-start-date="updateCuttingStartDate"
    @update-cutting-manual-date-list="updateCuttingManualDateList"
    @update-cutting-holiday-date-list="updateCuttingHolidayDateList"
    @manual-selection-change="cuttingScheduleSelectedRows = $event.rows || []"
  />

  <FutureScheduleModule
    v-else-if="activeModule && showFutureSchedule"
    :active-module="activeModule"
    :active-module-title="activeModuleTitle"
    :future-schedule-loading="futureScheduleLoading"
    :future-schedule-error="futureScheduleError"
    :future-schedule-message="futureScheduleMessage"
    :future-pending-stage="futurePendingStage"
    :future-stage-saving="futureStageSaving"
    :future-pending-preview-loading="futurePendingPreviewLoading"
    :future-pending-preview-error="futurePendingPreviewError"
    :future-pending-preview="futurePendingPreview"
    :future-pending-preview-columns="futurePendingPreviewColumns"
    :selected-future-pending-file-path="selectedFuturePendingFilePath"
    :future-schedule-action="futureScheduleAction"
    :future-schedule-config="futureScheduleConfig"
    :future-schedule-defaults="futureScheduleDefaults"
    :future-schedule-date-mode-options="futureScheduleDateModeOptions"
    :selection-mode-options="materialLockingSelectionModeOptions"
    :manual-selection-loading="futureScheduleSelectionLoading"
    :manual-selection-error="futureScheduleSelectionError"
    :manual-selection-rows="futureScheduleSelectionRows"
    :manual-selection-columns="futureScheduleSelectionTableColumns"
    :manual-selection-selected-count="futureScheduleSelectedRows.length"
    :schedule-calendar-start="scheduleCalendarStart"
    :schedule-calendar-end="scheduleCalendarEnd"
    :manual-weld-date-list="manualWeldDateList"
    :holiday-calendar-date-list="holidayCalendarDateList"
    :anti-corrosion-dashboard="antiCorrosionDashboard"
    :anti-corrosion-dashboard-loading="antiCorrosionDashboardLoading"
    :anti-corrosion-dashboard-error="antiCorrosionDashboardError"
    :cutting-dashboard="cuttingDashboard"
    :cutting-dashboard-loading="cuttingDashboardLoading"
    :cutting-dashboard-error="cuttingDashboardError"
    :welding-dashboard="weldingDashboard"
    :welding-dashboard-loading="weldingDashboardLoading"
    :welding-dashboard-error="weldingDashboardError"
    @execute-future-schedule="executeFutureSchedule"
    @update-weld-start-date="updateWeldStartDate"
    @update-manual-weld-date-list="updateManualWeldDateList"
    @update-holiday-date-list="updateHolidayDateList"
    @retry-selection="loadFutureScheduleSelectionRows"
    @manual-selection-change="futureScheduleSelectedRows = $event.rows || []"
    @preview-pending-file="loadFuturePendingFile"
    @change-pending-preview-sheet="changeFuturePendingSheet"
    @save-pending-stage="saveFuturePendingStage"
  />

  <WeldingModule
    v-else-if="activeModule && showWeldingDashboard"
    :active-module="activeModule"
    :active-module-title="activeModuleTitle"
    :welding-dashboard-loading="weldingDashboardLoading"
    :welding-dashboard="weldingDashboard"
    :welding-dashboard-error="weldingDashboardError"
    :welding-schedule-message="weldingScheduleMessage"
    :welding-schedule-error="weldingScheduleError"
    :welding-pending-stage="weldingPendingStage"
    :welding-stage-saving="weldingStageSaving"
    :welding-preview-loading="weldingPendingPreviewLoading"
    :welding-preview-error="weldingPendingPreviewError"
    :welding-preview-data="weldingPendingPreview"
    :welding-preview-columns="weldingPendingPreviewColumns"
    :welding-schedule-config="weldingScheduleConfig"
    :welding-schedule-defaults="weldingScheduleDefaults"
    :date-mode-options="futureScheduleDateModeOptions"
    :schedule-calendar-start="scheduleCalendarStart"
    :schedule-calendar-end="scheduleCalendarEnd"
    :manual-date-list="weldingManualDateList"
    :holiday-calendar-date-list="weldingHolidayCalendarDateList"
    :welding-pre-schedule-loading="weldingPreScheduleLoading"
    :welding-pre-schedule-error="weldingPreScheduleError"
    :welding-pre-schedule-data="weldingPreScheduleData"
    :welding-pre-schedule-active-sheet="weldingPreScheduleActiveSheet"
    :welding-pre-schedule-table-columns="weldingPreScheduleTableColumns"
    :running-key="runningKey"
    @execute-action="executeAction"
    @refresh-dashboard="loadWeldingDashboard"
    @update-welding-start-date="updateWeldingStartDate"
    @update-welding-manual-date-list="updateWeldingManualDateList"
    @update-welding-holiday-date-list="updateWeldingHolidayDateList"
    @save-pending-stage="saveWeldingPendingStage"
    @preview-welding-file="loadWeldingPendingFile"
    @change-welding-preview-sheet="loadWeldingPendingFile(weldingPendingPreview.file, $event)"
    @change-welding-pre-schedule-sheet="changeWeldingPreScheduleSheet"
  />

  <GenericModule
    v-else-if="activeModule"
    :active-module="activeModule"
    :active-module-title="activeModuleTitle"
    :running-key="runningKey"
    @execute-action="executeAction"
  />
  <v-dialog v-model="holidayConflictDialog.show" max-width="460" persistent>
    <v-card class="schedule-confirm-dialog" variant="flat">
      <v-card-title>{{ t('holidayConflictTitle') }}</v-card-title>
      <v-card-text>
        {{ t('holidayConflictText', { dates: holidayConflictDialog.dates.join('、') }) }}
      </v-card-text>
      <v-card-actions>
        <v-spacer />
        <v-btn variant="text" @click="resolveHolidayConflict(false)">
          {{ t('cancel') }}
        </v-btn>
        <v-btn color="primary" variant="tonal" @click="resolveHolidayConflict(true)">
          {{ t('confirmUseWorkday') }}
        </v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>

  <v-dialog v-model="initializationLeaveDialog.show" max-width="480" persistent>
    <v-card class="schedule-confirm-dialog" variant="flat">
      <v-card-title>{{ t('initializationLeaveTitle') }}</v-card-title>
      <v-card-text>{{ t('initializationLeavePrompt') }}</v-card-text>
      <v-card-actions>
        <v-spacer />
        <v-btn @click="resolveInitializationLeave(false)">{{ t('stayOnPage') }}</v-btn>
        <v-btn color="error" variant="flat" @click="resolveInitializationLeave(true)">{{ t('leaveAndCancel') }}</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>

  <v-dialog v-model="materialLibraryConfirmDialog.show" max-width="520" persistent>
    <v-card class="schedule-confirm-dialog" variant="flat">
      <v-card-title>{{ t('materialLibraryExistsTitle') }}</v-card-title>
      <v-card-text>
        {{ t('materialLibraryExistsText', { files: materialLibraryConfirmDialog.files.join('、') }) }}
      </v-card-text>
      <v-card-actions>
        <v-spacer />
        <v-btn variant="text" @click="resolveMaterialLibraryConfirmation(false)">
          {{ t('cancel') }}
        </v-btn>
        <v-btn color="warning" variant="tonal" @click="resolveMaterialLibraryConfirmation(true)">
          {{ t('continueGenerateMaterialLibrary') }}
        </v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>

  <v-dialog v-model="materialReleaseConfirmDialog.show" max-width="520" persistent>
    <v-card class="schedule-confirm-dialog" variant="flat">
      <v-card-title>{{ t('releaseMaterialsConfirmTitle') }}</v-card-title>
      <v-card-text>
        {{ t('releaseMaterialsConfirmText', {
          rows: materialReleaseConfirmDialog.rowCount,
          seqs: materialReleaseConfirmDialog.seqCount,
        }) }}
      </v-card-text>
      <v-card-actions>
        <v-spacer />
        <v-btn variant="text" @click="resolveMaterialReleaseConfirmation(false)">
          {{ t('cancel') }}
        </v-btn>
        <v-btn color="warning" variant="tonal" @click="resolveMaterialReleaseConfirmation(true)">
          {{ t('confirmReleaseMaterials') }}
        </v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>

</template>

<style scoped>
.schedule-confirm-dialog {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel);
  color: var(--text);
}

.schedule-confirm-dialog :deep(.v-card-title) {
  color: var(--strong);
  font-size: 16px;
  font-weight: 800;
}

.schedule-confirm-dialog :deep(.v-card-text) {
  color: var(--muted);
  line-height: 1.6;
}

</style>
