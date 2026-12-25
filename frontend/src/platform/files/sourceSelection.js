export const folderKey=(tableId,folderId)=>`${tableId||0}:${folderId||0}`
export const ruleContains=(rule,tableId,path)=>(rule.table_id||null)===(tableId||null)&&(rule.folder_id==null||path.includes(rule.folder_id))
export function coveringFolder(roots,excluded,tableId,path){
 const matches=[...[...roots.values()].map(rule=>({...rule,excluded:false})),...[...excluded.values()].map(rule=>({...rule,excluded:true}))].filter(rule=>ruleContains(rule,tableId,path)).sort((a,b)=>(b.path?.length||0)-(a.path?.length||0))
 return matches[0]&&!matches[0].excluded?matches[0]:null
}
export function selectionPayload(roots,excluded,files,units){
 const wire=rule=>({folder_id:rule.folder_id,table_id:rule.table_id,revision:rule.revision,...(rule.unit!==undefined?{unit:rule.unit}:{})})
 return {folders:[...roots.values()].map(wire),excluded_folders:[...excluded.values()].map(wire),excluded_files:[...files.keys()],units:[...units.values()].map(({id,revision,unit})=>({id,revision,unit}))}
}
