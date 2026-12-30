import { requestJson, postJson } from '../../api/http'
import { selectedProjectParams } from '../../services/projectState'

const path = (tableId, suffix, params = {}) => `/platform/data/tables/${tableId}/${suffix}?${selectedProjectParams(params)}`
export const fetchRecordHistory = (tableId, rowId) => requestJson(path(tableId, `rows/${rowId}/history/`))
export const fetchDeletedRecords = (tableId, page = 1) => requestJson(path(tableId, 'trash/', { page }))
export const restoreRecord = (table, row) => postJson(path(table.id, `rows/${row.id}/restore/`), { revision: row.revision, schemaRevision: table.revision })
export const purgeRecord = (tableId, row) => postJson(path(tableId, `rows/${row.id}/purge/`), { revision: row.revision }, { method: 'DELETE' })
export const queryRecords = (tableId, spec, runtime = 'initial', signal) => postJson(path(tableId, 'query/', {runtime}), spec, {readOnly:true, signal})
export const batchUpdateRecords = (table, records) => postJson(path(table.id, 'batch/'), {schemaRevision:table.revision,records})
export const batchDeleteRecords = (table, records) => postJson(path(table.id, 'batch-delete/'), {schemaRevision:table.revision,records})
export const fetchCapabilities = tableId => requestJson(path(tableId,'capabilities/'))
export const runRecordAction = (table,row,action) => postJson(path(table.id,`rows/${row.id}/actions/${action}/`),{revision:row.revision,schemaRevision:table.revision})
