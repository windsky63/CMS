import { postJson, requestJson } from './http'

export const fetchProjects = () => requestJson('/projects/')
export const createApplication = values => postJson('/projects/', values)
export const updateApplication = (id, values) => postJson(`/projects/${id}/`, values, { method: 'PATCH' })
