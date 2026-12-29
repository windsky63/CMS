import { i18n } from '../i18n'
import { API_BASE_URL } from '../config/runtime'
import { fetchWithRetry } from './retryFetch.js'
import { previewRequest } from '../platform/requestTransport'
import { createPendingReads } from './pendingReads.js'

export const API_PREFIX = API_BASE_URL
const accountReads = createPendingReads()
if (typeof window !== 'undefined') {
  for (const event of ['erp:unauthorized', 'erp:auth-expired', 'erp:preview-change']) {
    window.addEventListener(event, accountReads.clear)
  }
  window.addEventListener('storage', event => {
    if (event.key === 'erp.auth.change') accountReads.clear()
  })
}

function responseError(status, payload, requestId, uncertain = false) {
  const fallback = i18n.global.t(uncertain ? 'writeUnconfirmed' : 'apiStatusError', { status })
  const message = payload?.error
  const safe = typeof message === 'string' && message.trim() &&
    !/Traceback|SQLSTATE|SELECT .+ FROM |[A-Z]:[\\/]|(?:\/usr\/|\/var\/|\/home\/)|<!doctype|<html|erp:\/\//i.test(message)
  const text = !uncertain && status < 500 && safe ? message : fallback
  const reference = /^[a-f0-9]{32}$/i.test(requestId || '') ? requestId : ''
  const error = new Error(reference && (uncertain || status >= 500 || !safe)
    ? text + ' ' + i18n.global.t('requestReference', { id: reference }) : text)
  Object.assign(error, { status, payload: payload || {}, requestId: reference, uncertain })
  if (status === 401 && typeof window !== 'undefined') window.dispatchEvent(new Event('erp:unauthorized'))
  return error
}

function readPayload(raw, status, method, requestId, allowEmpty = false, readOnly = false) {
  const ok = status >= 200 && status < 300
  const write = !readOnly && !['GET','HEAD'].includes(method)
  if (ok && (status === 204 || status === 205 || method === 'HEAD' || (allowEmpty && !raw.trim()))) return {}
  let payload
  try { payload = JSON.parse(raw) } catch { /* Status and response validity are checked together below. */ }
  if (!ok) throw responseError(status, payload, requestId, write && status >= 500)
  if (!payload || typeof payload !== 'object') {
    if (!write) throw new Error(i18n.global.t('apiInvalidResponse'))
    throw responseError(status, null, requestId, true)
  }
  return payload
}

export async function requestBlob(path, options = {}) {
  const preview = previewRequest(path, { ...options, responseType: 'blob' })
  if (preview) return preview.response
  let response
  try { response = await fetch(`${API_PREFIX}${path}`, { credentials:'include', ...options }) }
  catch (cause) {
    if (cause.name === 'AbortError') throw cause
    throw new Error(i18n.global.t('apiNetworkError'))
  }
  if (!response.ok) {
    let payload = {}
    try { payload = await response.json() } catch { /* A download failure may not be JSON. */ }
    throw responseError(response.status, payload, response.headers.get('X-Request-ID'))
  }
  if (/text\/html/i.test(response.headers.get('Content-Type') || '')) throw new Error(i18n.global.t('apiInvalidResponse'))
  return response.blob()
}

function notifyRequestSuccess(path, method) {
  if (typeof window !== 'undefined') {
    // Metadata only: plugins can observe completion without reading request data.
    window.dispatchEvent(new CustomEvent('erp:request-success', { detail: { path, method } }))
  }
}

function notifyBusinessChange(path, options) {
  if(path.startsWith('/platform/files/uploads/')&&!new URL(path,'http://localhost').pathname.endsWith('/complete/'))return
  const method = (options.method || 'GET').toUpperCase()
  if (typeof window === 'undefined' || !['POST', 'PUT', 'PATCH', 'DELETE'].includes(method) || path.startsWith('/assistant/') || path === '/accounts/session/' || (path.includes('/data-dashboard/') && !path.endsWith('/completion/'))) return
  const url = new URL(path, 'http://localhost')
  let projectId = url.pathname.match(/\/projects\/(\d+)\//)?.[1] || url.searchParams.get('project_id') || url.searchParams.get('projectId')
  if (!projectId) {
    try {
      const body = typeof options.body === 'string' ? JSON.parse(options.body) : options.body
      projectId = body?.get ? body.get('project_id') || body.get('projectId') : body?.project_id || body?.projectId
    } catch { /* Requests without project metadata refresh the current board. */ }
  }
  window.dispatchEvent(new CustomEvent('pipecloud:business-change', { detail: { projectId: projectId ? Number(projectId) : null } }))
}

export async function csrfToken(signal) {
  let csrf
  try { csrf = await fetch(`${API_PREFIX}/accounts/csrf/`, { credentials: 'include', signal }) }
  catch (cause) {
    if (cause.name === 'AbortError') throw cause
    throw new Error(i18n.global.t('apiNetworkError'))
  }
  const { token } = readPayload(await csrf.text(), csrf.status, 'GET', csrf.headers.get('X-Request-ID'))
  if (typeof token !== 'string' || !token) throw new Error(i18n.global.t('apiInvalidResponse'))
  return token
}

export async function requestJson(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase()
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method) && path.startsWith('/accounts/')) accountReads.clear()
  if (method === 'GET' && /^\/accounts\/me\/(?:\?|$)/.test(path) &&
      Object.keys(options).every(key => ['signal', 'credentials', 'method'].includes(key))) {
    const url = new URL(path, 'http://localhost')
    url.searchParams.sort()
    const key = `${options.credentials || 'same-origin'}:${url.pathname}${url.search}`
    return accountReads.read(key, signal => performRequestJson(path, { ...options, signal }), options.signal)
  }
  return performRequestJson(path, options)
}

async function performRequestJson(path, options = {}) {
  const method=(options.method||'GET').toUpperCase()
  const preview = previewRequest(path, options)
  if (preview) {
    const payload = await preview.response
    options.signal?.throwIfAborted()
    notifyRequestSuccess(path, method)
    return payload
  }
  if(['POST','PUT','PATCH','DELETE'].includes(method) && !options.headers?.['X-CSRFToken']){
    const token = await csrfToken(options.signal)
    options={...options,headers:{...options.headers,'X-CSRFToken':token}}
  }
  let response, raw
  try {
    response = await fetchWithRetry(`${API_PREFIX}${path}`, options)
    raw = await response.text()
  } catch (networkError) {
    if (networkError?.name === 'AbortError') throw networkError
    const error = options.readOnly || ['GET','HEAD'].includes(method)
      ? new Error(i18n.global.t('apiNetworkError'))
      : responseError(0, null, null, true)
    error.cause = networkError
    throw error
  }
  options.signal?.throwIfAborted()
  const payload = readPayload(raw, response.status, method, response.headers.get('X-Request-ID'), options.allowEmpty, options.readOnly)
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method) && path.startsWith('/accounts/')) accountReads.clear()
  if (!options.readOnly) notifyBusinessChange(path, options)
  notifyRequestSuccess(path, method)
  return payload
}

export function postJson(path, body, options = {}) {
  return requestJson(path, {
    ...options,
    method: options.method || 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    body: JSON.stringify(body),
  })
}

export function postForm(path, formData, options = {}) {
  return requestJson(path, {
    ...options,
    method: options.method || 'POST',
    body: formData,
  })
}

export async function postFormWithUploadProgress(path, formData, onUploadProgress) {
  const preview = previewRequest(path, { method: 'POST', body: formData })
  if (preview) {
    const result = await preview.response
    onUploadProgress?.({ loaded: 1, total: 1 })
    notifyRequestSuccess(path, 'POST')
    return result
  }
  const token = await csrfToken()
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest()
    request.open('POST', `${API_PREFIX}${path}`)
    request.withCredentials = true
    request.setRequestHeader('X-CSRFToken', token)

    request.upload.addEventListener('progress', (event) => {
      if (event.lengthComputable) {
        onUploadProgress?.({
          loaded: event.loaded,
          total: event.total,
        })
      }
    })

    request.addEventListener('load', () => {
      try {
        const payload = readPayload(request.responseText, request.status, 'POST', request.getResponseHeader('X-Request-ID'))
        notifyBusinessChange(path, { method: 'POST', body: formData })
        notifyRequestSuccess(path, 'POST')
        resolve(payload)
      } catch (cause) { reject(cause) }
    })
    request.addEventListener('error', () => reject(responseError(0, null, null, true)))
    request.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))

    request.send(formData)
  })
}
