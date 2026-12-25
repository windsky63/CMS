import { API_PREFIX, requestJson, postJson, postForm } from '../../api/http'
import { selectedProjectParams } from '../../services/projectState'
import { transferFile,fileFingerprint } from './resumableTransfer.js'

const path = (suffix = '', params = {}) => `/platform/files/${suffix}?${selectedProjectParams(params)}`
export const fetchFiles = params => requestJson(path('', params))
export const fetchFile = id => requestJson(path(`${id}/`))
export const uploadFile = async (file, { tableId, folderId, target,onProgress,signal } = {}) => {
  if(file.size>8*1024*1024){
    const query=selectedProjectParams(),scoped=suffix=>`/platform/files/uploads/${suffix}?${query}`
    const fingerprint=await fileFingerprint(file)
    const resumeKey=`erp.upload:${query}:${tableId||''}:${folderId||''}:${target?.id||''}:${target?.revision||''}:${fingerprint}`
    // Keep the session until the result reaches the caller, including a lost completion response.
    const remember=id=>{try{if(id)sessionStorage.setItem(resumeKey,id);else sessionStorage.removeItem(resumeKey)}catch{/* Storage may be disabled. */}}
    const result=await transferFile(file,{signal,onProgress,fingerprint,
      begin:async body=>{
        let previous;try{previous=sessionStorage.getItem(resumeKey)}catch{/* Storage may be disabled. */}
        if(previous){
          try{return await requestJson(scoped(`${previous}/`),{signal})}
          catch(error){if(![400,404].includes(error.status))throw error;remember(null)}
        }
        const session=await postJson(scoped(''),{...body,table_id:tableId||null,folder_id:folderId||null,target_id:target?.id||null,revision:target?.revision||null},{signal})
        remember(session.id);return session
      },
      status:id=>requestJson(scoped(`${id}/`),{signal}),
      send:(id,offset,chunk)=>requestJson(scoped(`${id}/`),{method:'PATCH',headers:{'Content-Type':'application/octet-stream','Upload-Offset':String(offset)},body:chunk,signal}),
      finish:id=>postJson(scoped(`${id}/complete/`),{},{signal})})
    remember(null);return result
  }
  const data = new FormData()
  data.append('file', file)
  if (tableId) data.append('table_id', tableId)
  if (folderId && !target) data.append('folder_id', folderId)
  if (target) data.append('revision', target.revision)
  const result=await postForm(path(target ? `${target.id}/` : ''), data,{signal})
  onProgress?.({loaded:file.size,total:file.size});return result
}
export const deleteFile = item => postJson(path(`${item.id}/`), { revision: item.revision }, { method: 'DELETE' })
export const restoreFile = item => postJson(path(`${item.id}/restore/`), { revision: item.revision })
export const downloadUrl = (id, version) => `${API_PREFIX}${path(`${id}/content/`, version ? { version } : {})}`
export const fetchFolders = params => requestJson(path('folders/',params))
export const saveFolder = (body,id) => postJson(path(id?`folders/${id}/`:'folders/'),body,{method:id?'PATCH':'POST'})
export const deleteFolder = (folder,tableId) => postJson(path(`folders/${folder.id}/`),{revision:folder.revision,table_id:tableId},{method:'DELETE'})
export const moveFiles = body => postJson(path('move/'),body)
