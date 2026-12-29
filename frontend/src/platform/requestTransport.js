// A scoped transport override for isolated previews. Installing code owns cleanup.
let current = null
let generation = 0
let discarding = false
export const isPreviewActive = () => current !== null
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
  generation++
  savedStates = new Map([...previewStates].map(state => [state, clone(state.value)]))
  if (typeof window !== 'undefined') window.dispatchEvent(new Event('erp:preview-change'))
  return () => {
    if (current !== handler) return
    current = null
    generation++
    for (const [state,value] of savedStates || []) state.value = clone(value)
    savedStates = null
    if (typeof window !== 'undefined') window.dispatchEvent(new Event('erp:preview-change'))
  }
}
export function previewRequest(path, options = {}) {
  if (!current) return null
  const handler = current, version = generation
  const check = () => {
    options.signal?.throwIfAborted()
    if (version !== generation) throw new DOMException('Preview ended', 'AbortError')
  }
  return { response: Promise.resolve().then(async () => {
    check()
    try {
      const result = await handler(path, options)
      check()
      return result
    } catch (error) {
      check()
      throw error
    }
  }) }
}
