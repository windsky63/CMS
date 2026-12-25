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

export async function requestBlob(path, options = {}) {
  const preview = previewRequest(path, { ...options, responseType: 'blob' })
  if (preview) return preview.response
  const response = await fetch(`${API_PREFIX}${path}`, { credentials:'include', ...options })
  if (!response.ok) {
    let payload = {}
    try { payload = await response.json() } catch { /* A download failure may not be JSON. */ }
    throw new Error(payload.error || `下载失败：HTTP ${response.status}`)
  }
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
  const csrf = await fetch(`${API_PREFIX}/accounts/csrf/`, { credentials: 'include', signal })
  if (!csrf.ok) throw new Error('无法获取CSRF令牌')
  return (await csrf.json()).token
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
  let response
  try {
    response = await fetchWithRetry(`${API_PREFIX}${path}`, options)
  } catch (networkError) {
    if (networkError?.name === 'AbortError') {
      throw networkError
    }
    const error = new Error(i18n.global.t('apiNetworkError'))
    error.cause = networkError
    throw error
  }
  let payload = {}
  try {
    payload = await response.json()
  } catch {
    payload = {}
  }
  options.signal?.throwIfAborted()
  if (!response.ok) {
    if(response.status===401&&typeof window!=='undefined')window.dispatchEvent(new Event('erp:unauthorized'))
    const error = new Error(payload.error || i18n.global.t('apiStatusError', { status: response.status }))
    error.payload = payload
    error.status = response.status
    throw error
  }
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method) && path.startsWith('/accounts/')) accountReads.clear()
  notifyBusinessChange(path, options)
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
      let payload = {}
      try {
        payload = request.responseText ? JSON.parse(request.responseText) : {}
      } catch {
        payload = {}
      }

      if (request.status >= 200 && request.status < 300) {
        notifyBusinessChange(path, { method: 'POST', body: formData })
        notifyRequestSuccess(path, 'POST')
        resolve(payload)
        return
      }

      const error = new Error(payload.error || i18n.global.t('apiStatusError', { status: request.status }))
      error.payload = payload
      error.status = request.status
      reject(error)
    })

    request.addEventListener('error', () => {
      reject(new Error(i18n.global.t('apiNetworkError')))
    })

    request.addEventListener('abort', () => {
      reject(new Error(i18n.global.t('apiNetworkError')))
    })

    request.send(formData)
  })
}
