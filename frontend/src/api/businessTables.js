import { requestJson, postJson } from './http'
import { selectedProjectParams } from '../services/projectState'

const path = (suffix = '', params = {}) => `/business-tables/${suffix}?${selectedProjectParams(params)}`
export const fetchBusinessTables = (params = {}) => requestJson(path('',params))
export const fetchTrashSummary = id => requestJson(path(`${id}/`, {recycleBinSummary:true}))
export const saveBusinessTable = (table, id) => postJson(path(id ? `${id}/` : ''), table, { method: id ? 'PATCH' : 'POST' })
export const deleteBusinessTable = table => postJson(path(`${table.id}/`), { revision: table.revision }, { method: 'DELETE' })
export const fetchBusinessRows = (id, page = 1) => requestJson(path(`${id}/rows/`, { page }))
export const saveBusinessRow = (table, row) => postJson(path(`${table.id}/rows/${row.id ? `${row.id}/` : ''}`), { ...row, schemaRevision: table.revision }, { method: row.id ? 'PATCH' : 'POST' })
export const deleteBusinessRow = (table, row) => postJson(path(`${table.id}/rows/${row.id}/`), { revision: row.revision, schemaRevision: table.revision }, { method: 'DELETE' })
export const fetchLinkedRecords = (table, row) => requestJson(path(`${table.id}/rows/${row.id}/links/`))
export const fetchReferenceOptions = (reference, q = '', signal) => requestJson(path('target-options/', { table: reference.table, field: reference.field, ...(reference.candidate?{candidate:JSON.stringify(reference.candidate)}:{}), q }), { signal })
