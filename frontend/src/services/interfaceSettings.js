import { ref } from 'vue'

const storage = typeof window === 'undefined' ? null : window.localStorage
const key = 'pipecloud.tooltipsEnabled'
const defaultEnabled = () => typeof window === 'undefined' || !window.matchMedia('(max-width: 959.98px)').matches
export const tooltipsEnabled = ref(storage?.getItem(key) === null || !storage ? defaultEnabled() : storage.getItem(key) !== 'false')
export function setTooltipsEnabled(value) {
  tooltipsEnabled.value = Boolean(value)
  storage?.setItem(key, String(tooltipsEnabled.value))
}
export function resetInterfaceSettings() { setTooltipsEnabled(defaultEnabled()) }
