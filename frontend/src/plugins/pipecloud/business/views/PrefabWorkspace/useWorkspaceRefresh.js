export function useWorkspaceRefresh(ensureModuleRoute, readers, loadSummary) {
  let current, timer
  function cancelWorkspaceLoad() {
    clearTimeout(timer)
    current?.abort()
    current=null
  }
  async function runWorkspaceLoad({includeSummary=false}={}) {
    cancelWorkspaceLoad()
    const controller=current=new AbortController()
    const options={signal:controller.signal}
    try {
      if(includeSummary)await loadSummary(options)
      if(controller.signal.aborted)return
      ensureModuleRoute()
      if(!controller.signal.aborted)await Promise.all(readers.map(load=>load(options)))
    } finally {
      if(current===controller)current=null
    }
  }
  function scheduleWorkspaceLoad(options={}) {
    cancelWorkspaceLoad()
    timer=setTimeout(()=>runWorkspaceLoad(options),150)
  }
  return {cancelWorkspaceLoad,runWorkspaceLoad,scheduleWorkspaceLoad,
    refreshWorkspace:()=>runWorkspaceLoad({includeSummary:true})}
}
