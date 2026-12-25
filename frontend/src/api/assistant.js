import { API_PREFIX, csrfToken, requestJson } from './http'
import { consumeAssistantStream } from './assistantStream'

export function openAssistantWithPrompt(prompt) {
  sessionStorage.setItem('erp.aiPrompt', prompt)
  window.location.assign('/ai')
}

export const fetchAssistantStatus = () => requestJson('/assistant/status/')
export const fetchAssistantBalance = () => requestJson('/assistant/balance/')
export const fetchAssistantDocument = (ref) => requestJson(`/assistant/document/?${new URLSearchParams({ document_id: ref.documentId, section_id: ref.sectionId })}`)
let historyChain = Promise.resolve()
export async function fetchAssistantHistory() {
  await historyChain.catch(() => {})
  return requestJson('/assistant/conversations/', { credentials: 'include' })
}
export function saveAssistantHistory(conversations, owner) {
  const snapshot = JSON.stringify(conversations)
  historyChain = historyChain.catch(() => {}).then(async () => {
    return requestJson('/assistant/conversations/', {
      method: 'PUT', credentials: 'include',
      headers: { 'Content-Type': 'application/json', ...(owner?{'X-Assistant-Owner':owner}:{}) }, body: snapshot,
    })
  })
  return historyChain
}

export async function askAssistant(messages, context, signal, onEvent) {
  const token = await csrfToken(signal)
  const response = await fetch(`${API_PREFIX}/assistant/chat/`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token },
    body: JSON.stringify({ messages, context }),
    signal,
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    throw new Error(payload.error || `助手请求失败（${response.status}）。`)
  }
  await consumeAssistantStream(response, onEvent)
}
