export function validateManifests(manifests) {
  const ids=new Set(), routes=new Set(), tabs=new Set(), actions=new Set(), panels=new Set(), controls=new Set(), tools=new Set(), topics=new Set(), settings=new Set(), features=new Set()
  const routeNames=new Set()
  function nestedRoutes(items, parent='') {
    if(!Array.isArray(items))throw Error('Plugin routes must be an array')
    const result=[];let indexSeen=false
    for(const item of items){
      if(typeof item.path!=='string')throw Error('Invalid plugin route')
      if(item.name){if(routeNames.has(item.name))throw Error(`Duplicate route name: ${item.name}`);routeNames.add(item.name)}
      if(item.path===''&&parent){if(indexSeen)throw Error(`Duplicate index route: ${parent}`);indexSeen=true;if(item.children)result.push(...nestedRoutes(item.children,parent));continue}
      const path=item.path.startsWith('/')?item.path:`${parent}/${item.path}`
      result.push({...item,path})
      if(item.children)result.push(...nestedRoutes(item.children,path))
    }
    return result
  }
  for(const p of manifests){
    if(!/^[a-z][a-z0-9_]{0,39}$/.test(p.id)||ids.has(p.id)||p.apiVersion!==1||!/^\d+\.\d+\.\d+$/.test(p.version))throw Error(`Invalid plugin: ${p.id}`)
    ids.add(p.id)
    if(p.applicationFeatures!==undefined&&!Array.isArray(p.applicationFeatures))throw Error(`Invalid application features: ${p.id}`)
    for(const feature of p.applicationFeatures||[]){
      if(!feature.id?.startsWith(p.id+'.')||features.has(feature.id)||typeof feature.load!=='function')throw Error(`Invalid application feature: ${feature.id}`)
      features.add(feature.id)
    }
    if(p.settingsPanels!==undefined&&!Array.isArray(p.settingsPanels))throw Error(`Invalid settings panels: ${p.id}`)
    for(const panel of p.settingsPanels||[]){
      if(!panel.id?.startsWith(p.id+'.')||settings.has(panel.id)||typeof panel.load!=='function'||panel.reset!==undefined&&typeof panel.reset!=='function'||panel.applicationPlugin!==undefined&&panel.applicationPlugin!==p.id)throw Error(`Invalid settings panel: ${panel.id}`)
      settings.add(panel.id)
    }
    for(const tab of p.designTabs||[]){
      if(tab.scope!==undefined&&!['table','application'].includes(tab.scope)||tab.applicationPlugin!==undefined&&tab.applicationPlugin!==p.id||tab.permissions!==undefined&&(!Array.isArray(tab.permissions)||tab.permissions.some(code=>typeof code!=='string')))throw Error(`Invalid design scope: ${tab.id}`)
    }
    for(const topic of p.helpTopics||[]){
      if(!topic.id?.startsWith(p.id+'.')||topics.has(topic.id)||typeof topic.title!=='string'||typeof topic.route!=='string'||!topic.route.startsWith('/')||topic.route.startsWith('//')||!Array.isArray(topic.steps)||!topic.steps.length||topic.steps.some(step=>typeof step.title!=='string'||typeof step.text!=='string'))throw Error(`Invalid help topic: ${topic.id}`)
      topics.add(topic.id)
    }
    for(const control of p.fieldControls||[]){
      if(!control.id?.startsWith(p.id+'.')||controls.has(control.id)||!['text','number','date','boolean'].includes(control.baseType))throw Error(`Invalid field control: ${control.id}`)
      controls.add(control.id)
    }
    for(const [items,seen,label] of [[nestedRoutes(p.routes||[]),routes,'route'],[p.designTabs,tabs,'tab'],[p.recordActions,actions,'action'],[p.homePanels,panels,'panel'],[p.toolbarPanels,tools,'toolbar']]){
      for(const item of items||[]){
        const key=label==='route'?item.path:item.id
        if(label==='toolbar'&&typeof item.load!=='function')throw Error(`Invalid toolbar loader: ${key}`)
        if(label==='route'&&['/','/home','/settings','/login','/tables','/files','/tasks','/directory','/plugin-error','/management','/management/files','/management/tasks','/management/directory','/management/apps','/management/users','/management/roles','/management/permissions','/management/plugins','/management/console'].includes(key))throw Error(`Reserved platform route: ${key}`)
        if(!key||seen.has(key)||(label==='tab'&&key==='form'))throw Error(`Duplicate or invalid ${label}: ${key}`)
        seen.add(key)
      }
    }
  }
  return manifests
}

export function validateRemote(manifests, data){
  if(data.api_version!==1||!Array.isArray(data.plugins))throw Error('平台资源版本不匹配，请刷新页面')
  const enabled=new Set()
  for(const remote of data.plugins){
    const local=manifests.find(p=>p.id===remote.id)
    if(enabled.has(remote.id)||!local||local.version!==remote.version||local.apiVersion!==remote.apiVersion)throw Error(`插件资源不匹配：${remote.id}，请刷新页面或联系管理员完成部署`)
    if(JSON.stringify([...(local.requires||[])].sort())!==JSON.stringify([...(remote.requires||[])].sort()))throw Error(`插件依赖清单不匹配：${remote.id}`)
    const controlSignature=items=>JSON.stringify((items||[]).map(c=>({id:c.id,baseType:c.baseType})).sort((a,b)=>a.id.localeCompare(b.id)))
    if(controlSignature(local.fieldControls)!==controlSignature(remote.fieldControls))throw Error(`插件字段控件不匹配：${remote.id}`)
    enabled.add(remote.id)
  }
  for(const remote of data.plugins)for(const required of remote.requires||[])if(!enabled.has(required))throw Error(`缺少插件依赖：${required}`)
  return [...enabled]
}
