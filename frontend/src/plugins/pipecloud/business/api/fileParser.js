import { postJson, requestJson } from './http'
import { uploadFilesRequest } from './uploads'
import { selectedProjectParams } from '../../../../services/projectState'

export function fetchParserPreview(artifactId, sheet) {
  return requestJson(`/file-parser/preview/?${selectedProjectParams({ artifactId, sheet })}`)
}

export function uploadInitializationFile(file, onUploadProgress) {
  return uploadFilesRequest('initialization-upload', selectedProjectParams(), file, onUploadProgress)
}

export function confirmInitializationFile(artifactId) {
  return postJson(`/file-parser/confirm/?${selectedProjectParams()}`, { artifactId })
}
