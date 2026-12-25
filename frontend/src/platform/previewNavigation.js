const returnPathKey='erp.preview.returnPath'
const localPath=value=>typeof value==='string'&&value.startsWith('/')&&!value.startsWith('//')&&!/[\\\u0000-\u001f]/.test(value)

export function savePreviewReturnPath(path,storage=globalThis.sessionStorage){
 if(!localPath(path))throw new Error('预览返回地址无效')
 storage?.setItem(returnPathKey,path)
}
export function clearPreviewReturnPath(storage=globalThis.sessionStorage){storage?.removeItem(returnPathKey)}
export function readPreviewReturnPath(storage=globalThis.sessionStorage){
 const value=storage?.getItem(returnPathKey)
 return localPath(value)?value:null
}
export function consumePreviewReturnPath(storage=globalThis.sessionStorage){
 const value=readPreviewReturnPath(storage)
 clearPreviewReturnPath(storage)
 return value
}
