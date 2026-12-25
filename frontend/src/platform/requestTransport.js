// A scoped transport override for isolated previews. Installing code owns cleanup.
let current = null
let discarding = false
export const isDiscardingPreview = () => discarding
export async function discardPreviewChanges(action) {
  discarding = true
  try { return await action() } finally { discarding = false }
}
const previewStates = new Set()
let savedStates = null
const clone = value => JSON.parse(JSON.stringify(value))
export function registerPreviewState(states) {
  for (const state of states) {
    previewStates.add(state)
    if (savedStates && !savedStates.has(state)) savedStates.set(state, clone(state.value))
  }
}
export function installRequestTransport(handler) {
  if (current) throw new Error('已有预览正在运行，请先退出')
  current = handler
  savedStates = new Map([...previewStates].map(state => [state, clone(state.value)]))
  if (typeof window !== 'undefined') window.dispatchEvent(new Event('erp:preview-change'))
  return () => {
    if (current !== handler) return
    current = null
    for (const [state,value] of savedStates || []) state.value = clone(value)
    savedStates = null
    if (typeof window !== 'undefined') window.dispatchEvent(new Event('erp:preview-change'))
  }
}
export function previewRequest(path, options = {}) {
  return current ? { response: Promise.resolve().then(() => current(path, options)) } : null
}
