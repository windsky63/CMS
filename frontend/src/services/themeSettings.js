import { ref } from 'vue'

export const themeOptions = [
  { title: '明亮', value: 'pipecloud' },
  { title: '灰色', value: 'pipecloudGray' },
  { title: '深色', value: 'pipecloudDark' },
  { title: '管理灰', value: 'managementGray' },
  { title: '管理深色', value: 'managementDark' },
]
export const themeNames = themeOptions.map(item => item.value)
export function normalizeTheme(value, fallback = 'pipecloud') { return themeNames.includes(value) ? value : fallback }
export function resolveTheme(workbench, management, isManagement) {
  return isManagement && management !== 'shared' ? normalizeTheme(management, 'managementGray') : normalizeTheme(workbench)
}
export function themeAppearance(theme) {
  return {mode: ['pipecloudDark', 'managementDark'].includes(theme) ? 'dark' : theme === 'pipecloudGray' ? 'gray' : 'light', palette: theme.startsWith('management') ? 'management' : 'workbench'}
}

const storage = typeof window !== 'undefined' ? window.localStorage : null
export const workbenchTheme = ref(normalizeTheme(storage?.getItem('pipecloud.uiTheme')))
const storedManagementTheme = storage?.getItem('pipecloud.managementTheme')
export const managementTheme = ref(storedManagementTheme === 'shared' ? 'shared' : normalizeTheme(storedManagementTheme, 'managementGray'))

export function setTheme(value, management = false) {
  const target = management ? managementTheme : workbenchTheme
  target.value = management && value === 'shared' ? 'shared' : normalizeTheme(value, management ? 'managementGray' : 'pipecloud')
  storage?.setItem(management ? 'pipecloud.managementTheme' : 'pipecloud.uiTheme', target.value)
}

export function resetThemeSettings() {
  setTheme('pipecloud')
  setTheme('managementGray', true)
}
