import { API_PREFIX as ERP_API_PREFIX, requestJson as erpRequest, postJson as erpPost, postForm as erpForm, postFormWithUploadProgress as upload } from '../../../../api/http'
import { requestBlob as erpBlob } from '../../../../api/http'
export const API_PREFIX = `${ERP_API_PREFIX}/pipecloud/business`
const endpoint = path => `/pipecloud/business${path}`
export const requestBlob = (path, options) => erpBlob(endpoint(path), options)
export const requestJson = (path, options) => erpRequest(endpoint(path), options)
export const postJson = (path, body, options) => erpPost(endpoint(path), body, options)
export const postForm = (path, body, options) => erpForm(endpoint(path), body, options)
export const postFormWithUploadProgress = (path, body, onProgress) => upload(endpoint(path), body, onProgress)
