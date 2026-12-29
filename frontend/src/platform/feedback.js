import { shallowRef } from 'vue'

// A single transient notice for actions without an inline result.
export const notice = shallowRef(null)
let timer
export function dismissNotice() {
  clearTimeout(timer)
  notice.value = null
}
export function showNotice(type, text, detail = '') {
  if (!text?.trim()) return
  if (notice.value?.text === text && notice.value.detail === detail && notice.value.type === type) return
  if (notice.value?.type === 'error' && type === 'success') return
  dismissNotice()
  notice.value = { type, text, detail }
  if (type !== 'error' && !detail) timer = setTimeout(dismissNotice, type === 'success' ? 2400 : 4800)
}
