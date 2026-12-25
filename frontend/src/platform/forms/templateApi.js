import { requestJson, postJson } from '../../api/http'
const path = (projectId, suffix = '', params = {}) => `/platform/form-templates/${suffix}?${new URLSearchParams({ project_id: projectId, ...params })}`
export const listTemplates = (projectId, params) => requestJson(path(projectId, '', params))
export const getTemplate = (projectId, id) => requestJson(path(projectId, `${id}/`))
export const saveTemplate = (projectId, body) => postJson(path(projectId), body)
export const deleteTemplate = (projectId, item) => postJson(path(projectId, `${item.id}/`), { revision: item.revision }, { method: 'DELETE' })
export const createFromTemplate = (projectId, selection, name) => postJson(path(projectId, `${selection.id}/create/`), { name, template_revision: selection.revision, bindings: selection.bindings })
