import { ref } from 'vue'

export const themeOptions = [
  { title: '明亮', value: 'pipecloud' },
  { title: '灰色', value: 'pipecloudGray' },
  { title: '深色', value: 'pipecloudDark' },
]
export const themeNames = themeOptions.map(item => item.value)
export function normalizeTheme(value, fallback = 'pipecloud') { const migrated = {managementGray:'pipecloudGray',managementDark:'pipecloudDark'}[value] || value; return themeNames.includes(migrated) ? migrated : fallback }
export function resolveTheme(workbench, management, isManagement) {
  return isManagement && management !== 'shared' ? normalizeTheme(management, 'pipecloudGray') : normalizeTheme(workbench)
}
export function themeAppearance(theme) {
  return {mode: theme === 'pipecloudDark' ? 'dark' : theme === 'pipecloudGray' ? 'gray' : 'light', palette: 'workbench'}
}

const storage = typeof window !== 'undefined' ? window.localStorage : null
export const workbenchTheme = ref(normalizeTheme(storage?.getItem('pipecloud.uiTheme')))
const storedManagementTheme = storage?.getItem('pipecloud.managementTheme')
export const managementTheme = ref(!storedManagementTheme || storedManagementTheme === 'shared' ? 'shared' : normalizeTheme(storedManagementTheme, 'pipecloudGray'))

export function setTheme(value, management = false) {
  const target = management ? managementTheme : workbenchTheme
  target.value = management && value === 'shared' ? 'shared' : normalizeTheme(value, management ? 'pipecloudGray' : 'pipecloud')
  storage?.setItem(management ? 'pipecloud.managementTheme' : 'pipecloud.uiTheme', target.value)
}

export function resetThemeSettings() {
  setTheme('pipecloud')
  setTheme('shared', true)
}
