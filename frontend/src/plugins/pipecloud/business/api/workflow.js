import { API_PREFIX, postJson, requestJson } from './http'
import { submitJob, waitForJob } from '../../../../platform/jobs/api'
import { uploadFilesRequest } from './uploads'
import { previewRequest } from '../../../../platform/requestTransport'

export function fetchSummary(params, options = {}) {
  return requestJson(`/summary/?${params}`, options)
}

export function runWorkflowAction(projectId, action, options) {
  if (action === 'prefab-weld-library') {
    const key = globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`
    return submitJob(projectId, 'pipecloud.initialize', options, `initialize:${key}`)
  }
  if (action === 'material-locking') return submitJob(projectId, 'pipecloud.material_lock', options)
  if (['anti-corrosion-pre-schedule', 'weld-pre-schedule', 'welding-pre-schedule'].includes(action)) {
    return submitJob(projectId, 'pipecloud.preschedule', { operation: action, options })
  }
  if (['anti-corrosion-schedule', 'cutting-schedule', 'auto-weld-schedule'].includes(action)) {
    const { stageOnly, ...parameters } = options
    return submitJob(projectId, 'pipecloud.plan', { operation: action, options: parameters })
  }
  throw new Error('此业务操作尚未完成 CMS 表单适配')
}

export async function generateFutureSchedule(params, options = {}) {
  const projectId = Number(params.get('project_id'))
  const { stageOnly, ...parameters } = options
  const { job } = await submitJob(projectId, 'pipecloud.plan', { operation: 'future-schedule', options: parameters })
  const result = await waitForJob(projectId, job)
  if (result.status !== 'succeeded') throw new Error(result.error || '计划生成已取消')
  return result.result
}

export function commitStagedPlan(params, stageToken) {
  return requestJson(`/schedule/stage/commit/?${params}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ stageToken }),
  })
}

export function discardStagedPlans(params, stageTokens, options = {}) {
  return requestJson(`/schedule/stage/discard/?${params}`, {
    ...options,
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    body: JSON.stringify({ stageTokens }),
  })
}

export function beaconDiscardStagedPlans(params, stageTokens) {
  if (typeof navigator === 'undefined' || !stageTokens?.length) return false
  const preview = previewRequest(`/pipecloud/business/schedule/stage/discard/?${params}`, { method:'POST', body:JSON.stringify({stageTokens}) })
  if (preview) { preview.response.catch(() => {}); return true }
  return navigator.sendBeacon(
    `${API_PREFIX}/schedule/stage/discard/?${params}`,
    new Blob([JSON.stringify({ stageTokens })], { type: 'application/json' }),
  )
}

export function fetchStagedPlanFileRows(params, stageToken, filePath, sourceKey, sheet, options = {}) {
  const nextParams = new URLSearchParams(params)
  if (stageToken) nextParams.set('stageToken', stageToken)
  if (filePath) nextParams.set('path', filePath)
  if (sourceKey) nextParams.set('sourceKey', sourceKey)
  if (sheet) nextParams.set('sheet', sheet)
  return requestJson(`/schedule/stage/file/?${nextParams}`, options)
}

export function fetchArrivalFiles(params, options = {}) {
  return requestJson(`/arrival/files/?${params}`, options)
}

export function fetchTodayArrival(params, options = {}) {
  return requestJson(`/arrival/today/?${params}`, options)
}

export function fetchArrivalFileRows(params, fileName, sheet, options = {}) {
  const nextParams = new URLSearchParams(params)
  if (fileName) nextParams.set('file', fileName)
  if (sheet) nextParams.set('sheet', sheet)
  return requestJson(`/arrival/file/?${nextParams}`, options)
}

export function fetchInitializationStats(params, options = {}) {
  return requestJson(`/initialization/stats/?${params}`, options)
}

export function fetchWeldingDashboard(params, options = {}) {
  return requestJson(`/welding/dashboard/?${params}`, options)
}

export function fetchArrivalDashboard(params, options = {}) {
  return requestJson(`/arrival/dashboard/?${params}`, options)
}

export function fetchAntiCorrosionDashboard(params, options = {}) {
  return requestJson(`/anti-corrosion/dashboard/?${params}`, options)
}

export function fetchCuttingDashboard(params, options = {}) {
  return requestJson(`/cutting/dashboard/?${params}`, options)
}

export function uploadArrivalFileRequest(params, files) {
  return uploadFilesRequest('arrival-order', params, files)
}

export function withdrawArrivalImport(params, receiptId) {
  return postJson(`/arrival/imports/${receiptId}/withdraw/?${params}`, {})
}

export function fetchCuttingPreSchedule(params, options = {}) {
  return requestJson(`/cutting/pre-schedule/?${params}`, options)
}

export function fetchMaterialLockingRows(params, options = {}) {
  return requestJson(`/material-locking/pre-schedule/?${params}`, options)
}

export function releaseMaterialLockingRows(params, selectedLibrarySeqs) {
  return postJson(`/material-locking/release/?${params}`, { selectedLibrarySeqs })
}

export function fetchAntiCorrosionPreSchedule(params, options = {}) {
  return requestJson(`/anti-corrosion/pre-schedule/?${params}`, options)
}

export function fetchAntiCorrosionCuttingVisualization(params, options = {}) {
  return requestJson(`/anti-corrosion/cutting-visualization/?${params}`, options)
}

export function fetchWeldingPreSchedule(params, options = {}) {
  return requestJson(`/welding/pre-schedule/?${params}`, options)
}

export function fetchCuttingVisualization(params, options = {}) {
  return requestJson(`/cutting/visualization/?${params}`, options)
}
