import test from 'node:test'
import assert from 'node:assert/strict'
import {readdir} from 'node:fs/promises'
import {validateManifests,validateRemote} from '../src/platform/plugins/contracts.js'
const manifests=[]
for(const name of await readdir(new URL('../src/plugins/',import.meta.url),{withFileTypes:true}))if(name.isDirectory())manifests.push((await import(`../src/plugins/${name.name}/manifest.js`)).default)
const remote=items=>({api_version:1,plugins:items.map(p=>({id:p.id,version:p.version,apiVersion:p.apiVersion,requires:p.requires||[],fieldControls:(p.fieldControls||[]).map(c=>({id:c.id,baseType:c.baseType}))}))})
test('all production manifests are valid',()=>assert.ok(validateManifests(manifests).length>=5))
test('业务规则只在规则由插件接管时隐藏',()=>{
 const tab=manifests.find(p=>p.id==='listing').designTabs.find(t=>t.id==='behavior')
 assert.equal(tab.visibleFor({design_policy:{behavior_locked:true}}),false)
 assert.equal(tab.visibleFor({design_policy:{schema_locked:true}}),true)
 assert.equal(tab.visibleFor({}),true)
})

test('management links require plugin-scoped IDs, declared routes and explicit visibility',()=>{
 const plugin={id:'example',version:'1.0.0',apiVersion:1,routes:[{path:'/management/example'}]}
 const link={id:'example.manage',title:'Manage',icon:'mdi-key',to:'/management/example',adminOnly:true}
 assert.ok(validateManifests([{...plugin,managementLinks:[link]}]))
 for(const change of [{id:'other.manage'},{to:'/management/roles'},{adminOnly:undefined},{icon:undefined}])assert.throws(()=>validateManifests([{...plugin,managementLinks:[{...link,...change}]}]))
 assert.throws(()=>validateManifests([{...plugin,managementLinks:[link,link]}]))
 const api=manifests.find(item=>item.id==='open_api')
 assert.equal(api.managementLinks[0].adminOnly,true)
 assert.equal(api.managementLinks[0].to,'/management/open-api')
})

test('form importers are scoped, permission checked and separate from design tabs',()=>{
 const listing=manifests.find(item=>item.id==='listing')
 assert.equal(listing.formImporters[0].id,'listing.excel')
 assert.ok(!listing.designTabs.some(tab=>tab.id==='excel-form'))
 const plugin={id:'example',version:'1.0.0',apiVersion:1},item={id:'example.excel',title:'Import',permissions:['form.design'],load:()=>{}}
 assert.ok(validateManifests([{...plugin,formImporters:[item]}]))
 for(const invalid of [[item,item],[{...item,id:'other.excel'}],[{...item,load:null}],[{...item,permissions:'form.design'}]])assert.throws(()=>validateManifests([{...plugin,formImporters:invalid}]))
})

test('application feature panels require scoped IDs and executable loaders',()=>{
 const plugin={id:'example',version:'1.0.0',apiVersion:1},panel={id:'example.enable',load:()=>{}}
 assert.ok(validateManifests([{...plugin,applicationFeatures:[panel]}]))
 for(const invalid of [[panel,panel],[{...panel,id:'other.enable'}],[{id:'example.enable'}]]){
  assert.throws(()=>validateManifests([{...plugin,applicationFeatures:invalid}]))
 }
})
test('all enabled plugins match backend contract',()=>assert.equal(validateRemote(manifests,remote(manifests)).length,manifests.length))
test('every dependency-valid plugin subset works',()=>{
 for(let mask=0;mask<2**manifests.length;mask++){
  const subset=manifests.filter((_,i)=>mask&(1<<i)),ids=new Set(subset.map(p=>p.id))
  const valid=subset.every(p=>(p.requires||[]).every(dep=>ids.has(dep)))
  if(valid)assert.equal(validateRemote(manifests,remote(subset)).length,subset.length)
  else assert.throws(()=>validateRemote(manifests,remote(subset)))
 }
})
test('unknown plugin or stale build is rejected',()=>{
 assert.throws(()=>validateRemote(manifests,remote([{id:'unknown',version:'1.0.0',apiVersion:1}])))
 assert.throws(()=>validateRemote(manifests,remote([{...manifests[0],version:'9.0.0'}])))
})
test('duplicate routes, tabs, actions and IDs are rejected',()=>{
 const p={id:'a',version:'1.0.0',apiVersion:1}
 for(const extension of [{routes:[{path:'/x'},{path:'/x'}]},{designTabs:[{id:'x'},{id:'x'}]},{recordActions:[{id:'x'},{id:'x'}]},{homePanels:[{id:'x'},{id:'x'}]}])assert.throws(()=>validateManifests([{...p,...extension}]))
 assert.throws(()=>validateManifests([p,p]))
})
test('frontend and backend dependency mismatch is rejected',()=>{
 const item={...manifests.find(p=>p.id==='assistant'),requires:[]}
 assert.throws(()=>validateRemote(manifests,remote([item])))
})

test('help topics, toolbar IDs and application design scopes are validated',()=>{
 const p={id:'example',version:'1.0.0',apiVersion:1},topic={id:'example.intro',title:'入门',route:'/example',steps:[{title:'开始',text:'操作说明'}]}
 assert.ok(validateManifests([{...p,helpTopics:[topic],toolbarPanels:[{id:'help',load:()=>{}}],designTabs:[{id:'config',scope:'application',applicationPlugin:'example',permissions:['form.design']}]}]))
 for(const change of [{id:'other.intro'},{route:'//example.com'},{steps:[]}])assert.throws(()=>validateManifests([{...p,helpTopics:[{...topic,...change}]}]))
 assert.throws(()=>validateManifests([{...p,helpTopics:[topic,topic]}]))
 assert.throws(()=>validateManifests([{...p,toolbarPanels:[{id:'help'}]}]))
 assert.throws(()=>validateManifests([{...p,toolbarPanels:[{id:'help',load:()=>{}},{id:'help',load:()=>{}}]}]))
 assert.throws(()=>validateManifests([{...p,designTabs:[{id:'config',applicationPlugin:'other'}]}]))
})

test('nested application routes cannot override reserved or duplicate routes',()=>{
 const plugin={id:'example',version:'1.0.0',apiVersion:1}
 assert.throws(()=>validateManifests([{...plugin,routes:[{path:'/example',children:[{path:'/login'}]}]}]))
 assert.throws(()=>validateManifests([{...plugin,routes:[{path:'/files'}]}]))
 assert.throws(()=>validateManifests([{...plugin,routes:[{path:'/tasks'}]}]))
 assert.throws(()=>validateManifests([{...plugin,routes:[{path:'/directory'}]}]))
 assert.throws(()=>validateManifests([{...plugin,routes:[{path:'/settings'}]}]))
 for(const name of ['files','tasks','directory'])assert.throws(()=>validateManifests([{...plugin,routes:[{path:`/management/${name}`}]}]))
 assert.throws(()=>validateManifests([{...plugin,routes:[{path:'/example',children:[{path:'records'},{path:'records'}]}]}]))
 assert.throws(()=>validateManifests([{...plugin,routes:[{path:'/example',children:[{path:'a',name:'same'},{path:'b',name:'same'}]}]}]))
 assert.ok(validateManifests([{...plugin,routes:[{path:'/example',children:[{path:'',redirect:'/example/records'},{path:'records'}]}]}]))
})

test('settings extensions require unique plugin-scoped IDs and valid loaders',()=>{
 const plugin={id:'example',version:'1.0.0',apiVersion:1},panel={id:'example.preferences',load:()=>{},reset:()=>{},applicationPlugin:'example'}
 assert.ok(validateManifests([{...plugin,settingsPanels:[panel]}]))
 for(const change of [{id:'other.preferences'},{load:undefined},{reset:true},{applicationPlugin:'other'}])assert.throws(()=>validateManifests([{...plugin,settingsPanels:[{...panel,...change}]}]))
 assert.throws(()=>validateManifests([{...plugin,settingsPanels:[panel,panel]}]))
 assert.throws(()=>validateManifests([{...plugin,settingsPanels:{}}]))
})

test('PipeCloud exposes settings only through the central settings extension',()=>{
 const plugin=manifests.find(item=>item.id==='pipecloud')
 assert.equal(plugin.routes[0].children.some(route=>route.path==='settings'||route.name==='pipecloud-settings'),false)
 assert.equal(plugin.settingsPanels[0].id,'pipecloud.preferences')
})

test('PCF/IDF parsing has an application workspace instead of a design tab',()=>{
 const plugin=manifests.find(item=>item.id==='pcf_idf')
 assert.equal(plugin.designTabs,undefined)
 assert.equal(plugin.routes[0].path,'/pcf_idf')
 assert.equal(plugin.routes[0].meta.applicationShell,true)
})
