import { ref, watch } from 'vue'
import { fetchStagedPlanFileRows } from '../../api/workflow'
import { selectedProjectParams } from '../../../../../services/projectState'
import { useWorkspaceRead } from './useWorkspaceReads'

export function usePlanPreview(stage) {
  const empty=(file=null,sheet='')=>({file,sheet,sheets:[],total:0,columns:[],rows:[]})
  const preview=ref(empty())
  const read=useWorkspaceRead('stagedPlanFileReadFailed')
  function reset(){
    read.cancel()
    preview.value=empty()
    read.error.value=''
  }
  watch(stage,reset,{flush:'sync'})
  function load(file,sheet=''){
    const token=stage.value?.token
    if(!file || !token)return
    preview.value=empty(file,sheet)
    return read.run(signal => fetchStagedPlanFileRows(selectedProjectParams(),token,file.path,file.sourceKey,sheet,{signal}),
      payload => {
        if(stage.value?.token===token)preview.value={...empty(file),...payload,file}
      })
  }
  return {preview,load,reset,loading:read.loading,error:read.error}
}
