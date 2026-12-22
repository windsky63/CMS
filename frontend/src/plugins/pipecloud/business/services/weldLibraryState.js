import { ref } from 'vue'
import { fetchLibraries } from '../api/libraries'
import { selectedProjectId, selectedProjectParams } from '../../../../services/projectState'
import { t } from './pipecloudState'


export const libraryLoading = ref(false)
export const defaultLibraries = [
  { key: 'initialization-weld-library', name: '焊口库', exists: false, rowCount: 0 },
  { key: 'weld-library', name: '预制焊口库', exists: false, rowCount: 0 },
  { key: 'pipe-library', name: '管子材料库', exists: false, rowCount: 0 },
  { key: 'fitting-library', name: '管件法兰材料库', exists: false, rowCount: 0 },
  { key: 'anti-pipe-library', name: '防腐管子材料库', exists: false, rowCount: 0 },
  { key: 'anti-fitting-library', name: '防腐管件法兰材料库', exists: false, rowCount: 0 },
  { key: 'master-schedule-library', name: '排产计划库', exists: false, rowCount: 0 },
]
export const libraries = ref(defaultLibraries.map((library) => ({ ...library })))
export const libraryError = ref('')


export function clearLibraryError() {
  libraryError.value = ''
}


let requestId = 0
export async function loadLibraries() {
  const current = ++requestId
  const projectId = selectedProjectId.value
  libraries.value = defaultLibraries.map(library => ({ ...library }))
  if (!projectId) {
    libraryError.value = ''
    libraryLoading.value = false
    return
  }
  libraryLoading.value = true
  libraryError.value = ''
  try {
    const payload = await fetchLibraries(selectedProjectParams())
    if (current !== requestId || projectId !== selectedProjectId.value) return
    const received = new Map((payload.libraries || []).map((library) => [library.key, library]))
    libraries.value = defaultLibraries.map((library) => ({
      ...library,
      ...(received.get(library.key) || {}),
    }))
  } catch (error) {
    if (current !== requestId || projectId !== selectedProjectId.value) return
    libraryError.value = t('libraryListReadFailed', { message: error.message })
  } finally {
    if (current === requestId) libraryLoading.value = false
  }
}
