import { computed, ref } from 'vue'
export { tooltipsEnabled, setTooltipsEnabled } from '../../../../services/interfaceSettings'
import { i18n, languageOptions, languageStorageKey, messages, setI18nLocale } from '../i18n'
import { fetchSummary, runWorkflowAction } from '../api/workflow'
import { cancelJob, waitForJob } from '../../../../platform/jobs/api'
import { selectedProjectId, selectedProjectParams } from '../../../../services/projectState'


export const loading = ref(false)
export const runningKey = ref('')
export const summary = ref({ modules: [], actions: [] })
export const lastRun = ref(null)
export const errorMessage = ref('')
let activeRun = null
let summaryRequestId = 0

const sidebarCollapsedStorageKey = 'pipecloud.sidebarCollapsed'
const navigationVisibilityStorageKey = 'pipecloud.navigationVisibility'
const navigationRouteVisibilityStorageKey = 'pipecloud.navigationRouteVisibility'
const homeComponentVisibilityStorageKey = 'pipecloud.homeComponentVisibility'
const dashboardVisibilityStorageKey = 'pipecloud.dashboardVisibility'

export const navigationVisibilityDefaults = {
  dataDashboard: true,
  home: true,
  prefab: true,
  plans: true,
  weldLibraries: true,
  parser: true,
  spoolCheck: true,
  factory: true,
}

export const navigationVisibilityKeys = Object.keys(navigationVisibilityDefaults)

export const homeComponentVisibilityDefaults = {
  initializationDashboard: true,
  antiCorrosionDashboard: false,
  cuttingDashboard: false,
  weldingDashboard: false,
  arrivalDashboard: true,
  projectData: true,
  projectWeldInfo: true,
}

export const homeComponentVisibilityKeys = Object.keys(homeComponentVisibilityDefaults)

export const dashboardVisibilityDefaults = {
  initialization: true,
  arrival: true,
  antiCorrosion: true,
  cutting: true,
  welding: true,
  futureAntiCorrosion: true,
  futureCutting: true,
  futureWelding: true,
}

export const dashboardVisibilityKeys = Object.keys(dashboardVisibilityDefaults)

export { languageOptions, messages as translations }
const translations = messages

function getInitialHomeComponentVisibility() {
  const defaults = { ...homeComponentVisibilityDefaults }
  if (typeof window === 'undefined') return defaults
  try {
    const value = JSON.parse(window.localStorage.getItem(homeComponentVisibilityStorageKey) || '{}')
    const result = homeComponentVisibilityKeys.reduce((items, key) => {
      items[key] = typeof value[key] === 'boolean' ? value[key] : homeComponentVisibilityDefaults[key]
      return items
    }, {})
    return result
  } catch {
    return defaults
  }
}

export const homeComponentVisibility = ref(getInitialHomeComponentVisibility())

function getInitialDashboardVisibility() {
  if (typeof window === 'undefined') return { ...dashboardVisibilityDefaults }
  try {
    const value = JSON.parse(window.localStorage.getItem(dashboardVisibilityStorageKey) || '{}')
    return dashboardVisibilityKeys.reduce((result, key) => {
      result[key] = typeof value[key] === 'boolean' ? value[key] : dashboardVisibilityDefaults[key]
      return result
    }, {})
  } catch {
    return { ...dashboardVisibilityDefaults }
  }
}

export const dashboardVisibility = ref(getInitialDashboardVisibility())

function getInitialSidebarCollapsed() {
  if (typeof window === 'undefined') return false
  return window.localStorage.getItem(sidebarCollapsedStorageKey) === 'true'
}

export const sidebarCollapsed = ref(getInitialSidebarCollapsed())

function getInitialNavigationVisibility() {
  if (typeof window === 'undefined') return { ...navigationVisibilityDefaults }
  try {
    const value = JSON.parse(window.localStorage.getItem(navigationVisibilityStorageKey) || '{}')
    return navigationVisibilityKeys.reduce((result, key) => {
      result[key] = typeof value[key] === 'boolean' ? value[key] : navigationVisibilityDefaults[key]
      return result
    }, {})
  } catch {
    return { ...navigationVisibilityDefaults }
  }
}

export const navigationVisibility = ref(getInitialNavigationVisibility())

function getInitialNavigationRouteVisibility() {
  if (typeof window === 'undefined') return {}
  try {
    const value = JSON.parse(window.localStorage.getItem(navigationRouteVisibilityStorageKey) || '{}')
    return Object.keys(value).reduce((result, key) => {
      if (typeof value[key] === 'boolean') {
        result[key] = value[key]
      }
      return result
    }, {})
  } catch {
    return {}
  }
}

export const navigationRouteVisibility = ref(getInitialNavigationRouteVisibility())

export function isNavigationRouteVisible(routeKey) {
  return navigationRouteVisibility.value[routeKey] !== false
}

function getInitialLanguage() {
  if (typeof window === 'undefined') return 'zh-CN'
  const value = window.localStorage.getItem(languageStorageKey)
  return languageOptions.some((item) => item.value === value) ? value : 'zh-CN'
}

export const language = ref(getInitialLanguage())

export const currentMessages = computed(() => translations[language.value] || translations['zh-CN'])

export function t(key, ...args) {
  return i18n.global.t(key, ...args)
}

export function setHomeComponentVisibility(key, value) {
  if (!homeComponentVisibilityKeys.includes(key)) return
  homeComponentVisibility.value = {
    ...homeComponentVisibility.value,
    [key]: Boolean(value),
  }
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(homeComponentVisibilityStorageKey, JSON.stringify(homeComponentVisibility.value))
  }
}

export function setDashboardVisibility(key, value) {
  if (!dashboardVisibilityKeys.includes(key)) return
  dashboardVisibility.value = { ...dashboardVisibility.value, [key]: Boolean(value) }
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(dashboardVisibilityStorageKey, JSON.stringify(dashboardVisibility.value))
  }
}

export function setSidebarCollapsed(value) {
  sidebarCollapsed.value = Boolean(value)
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(sidebarCollapsedStorageKey, sidebarCollapsed.value ? 'true' : 'false')
  }
}

export function setNavigationVisibility(key, value) {
  if (!navigationVisibilityKeys.includes(key)) return
  navigationVisibility.value = {
    ...navigationVisibility.value,
    [key]: Boolean(value),
  }
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(navigationVisibilityStorageKey, JSON.stringify(navigationVisibility.value))
  }
}

export function setNavigationRouteVisibility(routeKey, value) {
  navigationRouteVisibility.value = {
    ...navigationRouteVisibility.value,
    [routeKey]: Boolean(value),
  }
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(navigationRouteVisibilityStorageKey, JSON.stringify(navigationRouteVisibility.value))
  }
}

export function setLanguage(value) {
  language.value = setI18nLocale(value)
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(languageStorageKey, language.value)
  }
}

export function resetPreferences() {
  sidebarCollapsed.value = false
  navigationVisibility.value = { ...navigationVisibilityDefaults }
  navigationRouteVisibility.value = {}
  homeComponentVisibility.value = { ...homeComponentVisibilityDefaults }
  dashboardVisibility.value = { ...dashboardVisibilityDefaults }
  language.value = setI18nLocale('zh-CN')

  if (typeof window !== 'undefined') {
    ;[
      sidebarCollapsedStorageKey,
      navigationVisibilityStorageKey,
      navigationRouteVisibilityStorageKey,
      homeComponentVisibilityStorageKey,
      dashboardVisibilityStorageKey,
      languageStorageKey,
    ].forEach((key) => window.localStorage.removeItem(key))
  }
}

export function formatTime(timestamp) {
  if (!timestamp) return t('notGenerated')
  return new Date(timestamp * 1000).toLocaleString(language.value, { hour12: false })
}

export function formatSize(size) {
  if (!size) return '-'
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

export function displayDataPath(path, fallback = '') {
  const value = String(path || '').trim()
  return value.toLowerCase().startsWith('database://') ? fallback : value
}

export async function loadSummary(options = {}) {
  const requestOptions = options?.signal ? options : {}
  const requestId = ++summaryRequestId
  loading.value = true
  errorMessage.value = ''
  try {
    const payload = await fetchSummary(selectedProjectParams(), requestOptions)
    if (requestOptions.signal?.aborted || requestId !== summaryRequestId) return
    summary.value = payload
  } catch (error) {
    if (error?.name === 'AbortError' || requestId !== summaryRequestId) return
    errorMessage.value = t('backendStatusReadFailed', { message: error.message })
  } finally {
    if (requestId === summaryRequestId) {
      loading.value = false
    }
  }
}

export function resetBusinessState() {
  activeRun?.controller.abort()
  activeRun = null
  runningKey.value = ''
  summaryRequestId++
  loading.value = false
  summary.value = { modules: [], actions: [] }
  lastRun.value = null
  errorMessage.value = ''
}

export async function runAction(actionKey, options = {}) {
  const projectId = selectedProjectId.value
  if (!projectId || activeRun) return false
  const run = { projectId, controller: new AbortController() }
  activeRun = run
  runningKey.value = actionKey
  errorMessage.value = ''
  const current = () => activeRun === run && projectId === selectedProjectId.value
  try {
    run.submission = runWorkflowAction(projectId, actionKey, options)
    const { job } = await run.submission
    if (!current()) return false
    const result = await waitForJob(projectId, job, {
      signal: run.controller.signal,
      onProgress: task => {
        if (current()) lastRun.value = { stdout: task.message || '业务任务已提交，等待公共任务工作进程处理' }
      },
    })
    if (!current()) return false
    if (result.status !== 'succeeded') throw new Error(result.error || '任务已取消')
    lastRun.value = { ...result.result, ok: true, result: result.result.result || result.result, stdout: result.message || '任务已完成' }
    await loadSummary()
    return current()
  } catch (error) {
    if (!current() || error.name === 'AbortError') return false
    lastRun.value = { key: actionKey, ok: false, stderr: error.message }
    errorMessage.value = t('actionRunFailed', { message: error.message })
    return true
  } finally {
    if (activeRun === run) {
      activeRun = null
      runningKey.value = ''
    }
  }
}

export async function cancelRunningInitialization(options) {
  const run = activeRun
  if (!run || runningKey.value !== 'prefab-weld-library') return false
  try {
    const { job } = await run.submission
    await cancelJob(job.id, run.projectId, options)
    run.controller.abort()
    return true
  } catch (error) {
    if (activeRun === run) errorMessage.value = error.message
    return false
  }
}
