import { selectedProjectParams } from '../../../../../services/projectState'
import { showNotice } from '../../../../../platform/feedback'
import { commitStagedPlan } from '../../api/workflow'
import { t, summary, loadSummary } from '../../services/pipecloudState'

function reportSaved(payload, target, key) {
  const warnings = Array.isArray(payload.syncWarnings) ? payload.syncWarnings.filter(Boolean) : []
  if (warnings.length) showNotice('warning', t('plansSavedReview'), warnings.join('；'))
  else target.value = t(key, { count: payload.savedFiles?.length || 0 })
}

export function usePlanSave(beginAction, plans, refresh) {
  function save([stage, message, error, saving], key, readers) {
    return async () => {
      if (!stage.value?.token || saving.value) return
      beginAction()
      const pending = stage.value
      error.value = ''
      saving.value = true
      try {
        const payload = await commitStagedPlan(selectedProjectParams(), pending.token)
        if (stage.value !== pending) return
        summary.value.modules = payload.summary || summary.value.modules
        stage.value = null
        reportSaved(payload, message, key)
      } catch (cause) {
        if (stage.value === pending) error.value = cause.uncertain ? cause.message : t('stagedPlansSaveFailed', {message:cause.message})
        return
      } finally {
        saving.value = false
      }
      await Promise.all(readers.map(read => read()))
    }
  }
  const dashboards=[refresh.loadAntiCorrosionDashboard, refresh.loadCuttingDashboard, refresh.loadWeldingDashboard]
  return {
    saveAntiCorrosionPendingStage: save(plans.antiCorrosion,'commissionSavedToLibrary',
      [refresh.loadAntiCorrosionDashboard, refresh.loadAntiCorrosionPreScheduleRows, loadSummary]),
    saveCuttingPendingStage: save(plans.cutting,'cuttingScheduleSavedToLibrary',
      [refresh.loadCuttingDashboard, refresh.loadPreScheduleRows, loadSummary]),
    saveWeldingPendingStage: save(plans.welding,'stagedPlansSaved',dashboards),
    saveFuturePendingStage: save(plans.future,'stagedPlansSaved',dashboards),
  }
}
