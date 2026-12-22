import { requestJson } from './http'
import { requestJson as get, postJson } from '../../../../api/http'

export function fetchProjectConstraints(projectId) {
  return get(`/pipecloud/constraints/?project_id=${projectId}`)
}

export function updateProjectConstraints(projectId, values) {
  return postJson(`/pipecloud/constraints/?project_id=${projectId}`, values)
}

export async function fetchProjectWelds(projectId, params, options = {}) {
  const query = new URLSearchParams(params)
  query.set('project_id', String(projectId))
  if (!query.has('page')) query.set('page', '1')
  const payload = await requestJson(`/libraries/initialization-weld-library/?${query}`, options)
  return { ...payload, projectId, dataPath: `database://project/${projectId}` }
}

export async function fetchProjectSpools(projectId, options = {}, requestOptions = {}) {
  const params = new URLSearchParams()
  if (options.structureSpool) params.set('structureSpool', options.structureSpool)
  if (options.includeModel) params.set('includeModel', 'true')
  params.set('project_id', projectId)
  params.set('page_size', '500')
  params.set('component_limit', '1000')
  const payload = await requestJson(`/spools/?${params}`, requestOptions)
  while (payload.spools.length < payload.total) {
    params.set('offset', payload.spools.length)
    const next = await requestJson(`/spools/?${params}`, requestOptions)
    if (!next.spools.length) throw new Error('管段清单已变化，请刷新后重试')
    payload.spools.push(...next.spools)
  }
  if (options.structureSpool || options.includeModel) {
    for (const spool of payload.spools) {
      while (spool.components.length < spool.componentTotal) {
        const nextParams = new URLSearchParams(params)
        nextParams.delete('offset')
        nextParams.set('structureSpool', spool.spoolNo)
        nextParams.set('component_offset', spool.components.length)
        const next = await requestJson(`/spools/?${nextParams}`, requestOptions)
        const detail = next.spools[0]
        if (!detail?.components.length) throw new Error('模型已变化，请刷新后重试')
        spool.components.push(...detail.components)
      }
    }
  }
  return payload
}
