import { watch } from 'vue'
import { useAsyncResource } from '../../../../../platform/useAsyncResource.js'
import { selectedProjectId, selectedProjectParams } from '../../../../../services/projectState'
import { t } from '../../services/pipecloudState'
import { fetchLibraryRows } from '../../api/libraries'

export function useWorkspaceRead(key, loading, error) {
  const resource = useAsyncResource({ loading, error, message: cause => t(key, {message:cause.message}) })
  watch(selectedProjectId, () => { resource.cancel(); resource.error.value='' }, {flush:'sync'})
  return resource
}

export function useDashboardRead(enabled, fetch, data, loading, error, key, reset) {
  const read = useWorkspaceRead(key, loading, error)
  watch(selectedProjectId, reset, {flush:'sync'})
  return (options = {}) => {
    if (!enabled()) return
    return read.run(signal => fetch(selectedProjectParams(), {...options,signal}),
      value => {data.value=value}, {signal:options.signal, failure:reset})
  }
}

export function useScheduleRows(enabled, fetch, data, sheet, loading, error, key, afterLoad) {
  const read = useWorkspaceRead(key, loading, error)
  function empty() {
    data.value = {path:'',sheet:'',sheets:[],total:0,columns:[],rows:[]}
    sheet.value = ''
    afterLoad?.()
  }
  watch(selectedProjectId, empty, {flush:'sync'})
  function load(name = sheet.value, options = {}) {
    if (!enabled()) return
    const params = selectedProjectParams()
    if (name) params.set('sheet', name)
    return read.run(signal => fetch(params, {...options,signal}), payload => {
      data.value = payload
      sheet.value = payload.sheet || ''
      afterLoad?.()
    }, {signal:options.signal, failure:empty})
  }
  return {load, change(name) {sheet.value=name;afterLoad?.();return load(name)}}
}

export function useWeldSelection({mode, selected, rows, columns, loading, error, key, describe, include}) {
  const read = useWorkspaceRead(key,loading,error)
  function clear() {
    selected.value=[]
    rows.value=[]
    columns.value=[]
    error.value=''
  }
  function load() {
    clear()
    return read.run(signal => fetchLibraryRows('weld-library',selectedProjectParams(),{signal}), payload => {
      const records=payload.rows || []
      rows.value=include ? records.filter(include) : records
      columns.value=describe(payload.columns)
    })
  }
  watch([mode,selectedProjectId], ([value,project]) => {
    read.cancel()
    clear()
    if (value==='manual' && project) load()
  })
  return load
}
