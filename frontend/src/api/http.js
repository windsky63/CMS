import { i18n } from '../i18n'
import { API_BASE_URL } from '../config/runtime'
import { fetchWithRetry } from './retryFetch.js'

export const API_PREFIX = API_BASE_URL

function notifyBusinessChange(path, options) {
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
  const method=(options.method||'GET').toUpperCase()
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
  if (!response.ok) {
    const error = new Error(payload.error || i18n.global.t('apiStatusError', { status: response.status }))
    error.payload = payload
    error.status = response.status
    throw error
  }
  notifyBusinessChange(path, options)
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
