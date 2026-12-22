import { API_PREFIX, requestJson, postJson, postForm } from '../../api/http'
import { selectedProjectParams } from '../../services/projectState'

const path = (suffix = '', params = {}) => `/platform/files/${suffix}?${selectedProjectParams(params)}`
export const fetchFiles = params => requestJson(path('', params))
export const fetchFile = id => requestJson(path(`${id}/`))
export const uploadFile = (file, { tableId, target } = {}) => {
  const data = new FormData()
  data.append('file', file)
  if (tableId) data.append('table_id', tableId)
  if (target) data.append('revision', target.revision)
  return postForm(path(target ? `${target.id}/` : ''), data)
}
export const deleteFile = item => postJson(path(`${item.id}/`), { revision: item.revision }, { method: 'DELETE' })
export const restoreFile = item => postJson(path(`${item.id}/restore/`), { revision: item.revision })
export const downloadUrl = (id, version) => `${API_PREFIX}${path(`${id}/content/`, version ? { version } : {})}`
