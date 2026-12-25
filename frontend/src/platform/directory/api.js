import { requestJson, postJson } from '../../api/http'
import { selectedProjectParams } from '../../services/projectState'
const path = (suffix = '', params = {}) => `/platform/directory/${suffix}?${suffix === 'picker/' ? selectedProjectParams(params) : new URLSearchParams(params)}`
export const fetchDirectory = (params = {}) => requestJson(path('', params))
export const fetchPeople = params => requestJson(path('picker/', params))
export const saveDepartment = item => postJson(path(item.id ? `departments/${item.id}/` : 'departments/'), item, { method: item.id ? 'PATCH' : 'POST' })
export const deleteDepartment = item => postJson(path(`departments/${item.id}/`), { revision: item.revision }, { method: 'DELETE' })
export const placePerson = (person, departmentId) => postJson(path(`members/${person.id}/`), { department_id: departmentId, revision: person.revision }, { method: 'PATCH' })
export const fetchDictionaries = () => requestJson(path('dictionaries/'))
export const saveDictionary = item => postJson(path(item.id ? `dictionaries/${item.id}/` : 'dictionaries/'), item, { method: item.id ? 'PATCH' : 'POST' })
export const deleteDictionary = item => postJson(path(`dictionaries/${item.id}/`), { revision: item.revision }, { method: 'DELETE' })
