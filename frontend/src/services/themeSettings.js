export const themeNames = ['pipecloud', 'pipecloudGray', 'pipecloudDark', 'managementGray', 'managementDark']
export function normalizeTheme(value, fallback = 'pipecloud') { return themeNames.includes(value) ? value : fallback }
export function resolveTheme(workbench, management, isManagement) {
  return isManagement && management !== 'shared' ? normalizeTheme(management, 'managementGray') : normalizeTheme(workbench)
}
export function themeAppearance(theme) {
  return {mode: ['pipecloudDark', 'managementDark'].includes(theme) ? 'dark' : theme === 'pipecloudGray' ? 'gray' : 'light', palette: theme.startsWith('management') ? 'management' : 'workbench'}
}
