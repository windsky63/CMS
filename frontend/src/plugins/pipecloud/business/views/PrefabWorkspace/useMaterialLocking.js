import { ref } from 'vue'
import { selectedProjectId, selectedProjectParams } from '../../../../../services/projectState'
import { showNotice } from '../../../../../platform/feedback'
import { errorMessage, loadSummary, summary, t } from '../../services/pipecloudState'
import { releaseMaterialLockingRows } from '../../api/workflow'

export function useMaterialLocking({ beginAction, materialLockingResultSelectedRows, loadPreScheduleRows, loadCuttingVisualization }) {
  const materialReleaseConfirmDialog = ref({
    show: false,
    rowCount: 0,
    seqCount: 0,
    resolve: null,
  })
  const materialLockingReleaseLoading = ref(false)
  function confirmMaterialRelease(rowCount, seqCount) {
    return new Promise((resolve) => {
      materialReleaseConfirmDialog.value = {
        show: true,
        rowCount,
        seqCount,
        resolve,
      }
    })
  }

  function resolveMaterialReleaseConfirmation(confirmed) {
    const resolve = materialReleaseConfirmDialog.value.resolve
    materialReleaseConfirmDialog.value = {
      show: false,
      rowCount: 0,
      seqCount: 0,
      resolve: null,
    }
    resolve?.(confirmed)
  }

  async function releaseSelectedMaterialLocks() {
    const project=selectedProjectId.value
    const selectedRowCount = materialLockingResultSelectedRows.value.length
    const selectedLibrarySeqs = materialLockingResultSelectedRows.value
      .map((row) => row?.['库序号'])
      .filter((value) => value !== undefined && value !== null && String(value).trim() !== '')
    if (!selectedLibrarySeqs.length) {
      errorMessage.value = t('releaseMaterialsNeedsSelection')
      return
    }
    const confirmed = await confirmMaterialRelease(selectedRowCount, selectedLibrarySeqs.length)
    if (!confirmed || project!==selectedProjectId.value) return
    beginAction()
    materialLockingReleaseLoading.value = true
    errorMessage.value = ''
    try {
      const payload = await releaseMaterialLockingRows(selectedProjectParams(), selectedLibrarySeqs)
      if(project!==selectedProjectId.value)return
      summary.value.modules = payload.summary || summary.value.modules
      materialLockingResultSelectedRows.value = []
      showNotice('success', t('materialsReleased'))
      await Promise.all([loadSummary(), loadPreScheduleRows(), loadCuttingVisualization()])
    } catch (error) {
      if(project!==selectedProjectId.value)return
      errorMessage.value = error.uncertain ? error.message : t('releaseMaterialsFailed', { message: error.message })
    } finally {
      materialLockingReleaseLoading.value = false
    }
  }

  return { materialReleaseConfirmDialog, materialLockingReleaseLoading, resolveMaterialReleaseConfirmation, releaseSelectedMaterialLocks }
}
