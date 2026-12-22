import { requestJson, postJson } from '../../api/http'
import { wait } from '../../api/retryFetch.js'
import { selectedProjectId, selectedProjectParams } from '../../services/projectState'
const path = (suffix = '', params = {}) => `/platform/jobs/${suffix}?${selectedProjectParams(params)}`
export const fetchJobs = (page = 1) => requestJson(path('', { page }))
const jobPath = (projectId, suffix = '') => `/platform/jobs/${suffix}?project_id=${projectId}`
export const submitJob = (projectId, kind, payload, key) => postJson(jobPath(projectId), { kind, payload, key })
export const fetchJob = (id, projectId = selectedProjectId.value, options) => requestJson(jobPath(projectId, `${id}/`), options)
export const cancelJob = (id, projectId = selectedProjectId.value, options) => postJson(jobPath(projectId, `${id}/cancel/`), {}, options)

export async function waitForJob(projectId, job, { signal, onProgress } = {}) {
  while (['queued', 'running'].includes(job.status)) {
    onProgress?.(job)
    await wait(1000, signal)
    job = (await fetchJob(job.id, projectId, { signal })).job
  }
  return job
}

export const retryJob = id => postJson(path(`${id}/retry/`), {})
export const exportCsv = (tableId, query = {}, key, title) => postJson(path(), { kind: 'platform.export_csv', payload: { table_id: tableId, query }, key, title })
export const exportXlsx = (tableId, query = {}, key, title) => postJson(path(), { kind: 'platform.export_xlsx', payload: { table_id: tableId, query }, key, title })
export const fetchSchedules = () => requestJson(path('schedules/'))
export const scheduleExport = (tableId, interval, title) => postJson(path('schedules/'), { kind: 'platform.export_csv', payload: { table_id: tableId }, interval, title })
export const toggleSchedule = item => postJson(path(`schedules/${item.id}/`), { revision: item.revision, enabled: !item.enabled }, { method: 'PATCH' })
export const deleteSchedule = item => postJson(path(`schedules/${item.id}/`), { revision: item.revision }, { method: 'DELETE' })
