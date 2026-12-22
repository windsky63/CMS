<script setup>
import { computed, inject, ref, watch, onBeforeUnmount } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import MenuIcon from '../components/MenuIcon.vue'
import {menuIcons} from '../platform/menuIcons'
import ApplicationTree from '../components/ApplicationTree.vue'
import { moveMenuNode, placeMenuNode } from '../platform/applicationMenu'
import TableBuilder from './TableBuilder/index.vue'
import { applicationFeatures, designExtensions } from '../platform/plugins/registry'
import { isPluginEnabled } from '../platform/applications'
import { requestJson, postJson } from '../api/http'
import { setSelectedProjectId } from '../services/projectState'

const route=useRoute(), router=useRouter(), {apps,reload}=inject('erpApps')
const designPanel=computed(()=>visibleDesignExtensions.value.find(item=>item.id===tab.value)?.component)
const appId=computed(()=>Number(route.params.appId)), designing=computed(()=>route.params.mode==='design')
const appName=computed(()=>apps.value.find(app=>app.id===appId.value)?.project_name||'应用')
const formSearch=ref('')
const tables=ref([]),nodes=ref([]),revision=ref(0),presentations=ref([]),permissions=ref([]),selected=ref(null),tab=ref('form')
const error=ref(''),success=ref(''),loading=ref(false),busy=ref(false),builder=ref(null),workflow=ref(null),nodeEditor=ref(null),createKind=ref('')
const deleteOpen=ref(false)
const draft=ref({columns:[],description:'',title_field:'',revision:0}),savedDraft=ref('')
const pageKind=computed(()=>flat.value.find(n=>n.id===selected.value)?.kind==='dashboard'?'dashboard':'form')
const pageTitle=computed(()=>flat.value.find(n=>n.id===selected.value)?.name||active.value?.name)
const active=computed(()=>tables.value.find(t=>t.id===selected.value))
const canDesign=computed(()=>permissions.value.includes('form.design'))
const visibleDesignExtensions=computed(()=>designExtensions.value.filter(item=>(item.pageTypes||['form']).includes(pageKind.value)&&(!item.applicationPlugin||isPluginEnabled(apps.value.find(app=>app.id===appId.value),item.applicationPlugin))&&(!item.permissions||item.permissions.every(code=>permissions.value.includes(code)))))
const applicationPanel=computed(()=>tab.value==='application-features'||pageKind.value==='dashboard'||visibleDesignExtensions.value.find(item=>item.id===tab.value)?.scope==='application')
const config=computed(()=>presentations.value.find(p=>p.table_id===selected.value))
const endpoint=computed(()=>`/projects/${appId.value}/application/`)
let generation=0
function flatten(items,parent=''){return items.flatMap(node=>[{...node,parent},...(node.kind==='group'?flatten(node.children,node.id):[])])}
const flat=computed(()=>flatten(nodes.value))
const filteredNodes=computed(()=>{
 const term=(formSearch.value||'').trim().toLocaleLowerCase()
 if(!term)return nodes.value
 const names=new Map(tables.value.map(table=>[table.id,table.name.toLocaleLowerCase()]))
 function filter(items){return items.flatMap(node=>{
  if(node.kind==='group'){
   const children=filter(node.children||[])
   return children.length?[{...node,children}]:[]
  }
  return [node.name,names.get(node.table_id)||''].some(name=>name.toLocaleLowerCase().includes(term))?[node]:[]
 })}
 return filter(nodes.value)
})
const parents=computed(()=>[{title:'应用根目录',value:''},...flat.value.filter(n=>n.kind==='group').map(n=>({title:n.name,value:n.id}))])
function normalized(items){
 const available=new Set(tables.value.map(t=>t.id)),used=new Set()
 function clean(list){return list.flatMap(n=>{if(n.kind==='group')return [{...n,children:clean(n.children||[])}];if(n.kind==='dashboard')return [{...n}];if(!available.has(n.table_id)||used.has(n.table_id))return [];used.add(n.table_id);return [{...n}]})}
 const result=clean(items)
 for(const t of tables.value)if(!used.has(t.id))result.push({id:`form-${t.id}`,name:t.name,kind:'form',table_id:t.id})
 return result
}
function setDraft(){draft.value={columns:config.value?.columns?.filter(k=>active.value?.fields.some(f=>f.key===k))||active.value?.fields.map(f=>f.key)||[],description:config.value?.description||'',title_field:config.value?.title_field||'',revision:config.value?.revision||0};savedDraft.value=JSON.stringify(draft.value)}
function discard(){return builder.value?.discard?.()!==false && workflow.value?.discard?.()!==false && (JSON.stringify(draft.value)===savedDraft.value||window.confirm('列表或表单设置尚未保存，确认放弃吗？'))}
async function load(prefer){
 const id=appId.value,current=++generation;loading.value=true;error.value=''
 try{
  const [layout,catalog]=await Promise.all([requestJson(`/projects/${id}/application/`),requestJson(`/business-tables/?project_id=${id}`)])
  if(current!==generation)return
  tables.value=catalog.tables;permissions.value=layout.permissions;revision.value=layout.revision;presentations.value=layout.presentations;nodes.value=normalized(layout.nodes)
  const next=prefer||route.query.page||Number(route.query.form)||selected.value
  selected.value=flat.value.some(n=>n.kind==='dashboard'&&n.id===next)||tables.value.some(t=>t.id===next)?next:tables.value[0]?.id||flat.value.find(n=>n.kind==='dashboard')?.id||null
  setDraft()
  if(!designing.value){tab.value=pageKind.value==='dashboard'?'dashboard':'form';return}
  if(designing.value&&!canDesign.value&&!permissions.value.includes('workflow.design')){await router.replace({path:`/apps/${id}`,query:selected.value?{form:selected.value}:{}});return}
  if(route.query.tab==='application-features'&&canDesign.value&&applicationFeatures.value.length)tab.value='application-features'
  else if(route.query.tab&&visibleDesignExtensions.value.some(item=>item.id===route.query.tab))tab.value=route.query.tab
  else if(tab.value!=='application-features'&&!visibleDesignExtensions.value.some(item=>item.id===tab.value))tab.value=pageKind.value==='dashboard'?'dashboard':'form'
 }catch(e){if(current===generation)error.value=e.message}finally{if(current===generation)loading.value=false}
}
async function reloadApplication(){await reload();await load(selected.value)}
async function formCreated(tableId){await load(tableId);tab.value='form';await router.replace({path:route.path,query:{form:tableId}})}
watch(appId,()=>{setSelectedProjectId(appId.value);selected.value=null;nodes.value=[];tables.value=[];load()},{immediate:true})
watch(selected,setDraft)
function select(id){if(id===selected.value||!discard())return;selected.value=id;tab.value=pageKind.value==='dashboard'?'dashboard':'form';success.value='';router.replace({path:route.path,query:pageKind.value==='dashboard'?{page:id}:{form:id}})}
async function saveMenu(next,newTable=null){const result=await postJson(endpoint.value,{nodes:next,revision:revision.value},{method:'PATCH'});if(newTable&&!tables.value.some(table=>table.id===newTable.id))tables.value.push(newTable);nodes.value=normalized(result.nodes);revision.value=result.revision}
async function moveMenu({sourceId,targetId,position}){
 if(!designing.value||!canDesign.value||busy.value||loading.value)return
 error.value=''
 try{
  const next=moveMenuNode(nodes.value,sourceId,targetId,position)
  if(!next)return
  busy.value=true
  await saveMenu(next)
 }catch(e){error.value=e.message}finally{busy.value=false}
}
function locate(list,id){for(const n of list){if(n.id===id)return {list,node:n};if(n.kind==='group'){const found=locate(n.children,id);if(found)return found}}return null}
function createBoard(){createKind.value='dashboard';nodeEditor.value={id:crypto.randomUUID(),name:'',kind:'dashboard',parent:'',icon:'chart'}}
function newNode(kind){createKind.value=kind;nodeEditor.value={id:crypto.randomUUID(),name:'',kind,children:[],parent:'',icon:'folder',color:'#64748b'}}
function editNode(node){const original=flat.value.find(item=>item.id===node.id)||node;createKind.value='';nodeEditor.value={...JSON.parse(JSON.stringify(original)),icon:original.icon||(original.kind==='group'?'folder':'document'),color:original.color||'#64748b',parent:original.parent||''}}
const validParents=computed(()=>{if(!nodeEditor.value)return parents.value;const banned=new Set([nodeEditor.value.id,...flatten(nodeEditor.value.children||[]).map(n=>n.id)]);return parents.value.filter(p=>!banned.has(p.value))})
const deleteNodeLabel=computed(()=>({group:'删除空分组',form:'删除表单',dashboard:'删除看板'}[nodeEditor.value?.kind]||'删除'))
const canDeleteNode=computed(()=>{
 const node=nodeEditor.value
 if(!node||createKind.value||!canDesign.value)return false
 if(node.kind==='group')return true
 if(node.kind==='dashboard')return permissions.value.includes('dashboard.edit')
 const table=tables.value.find(item=>item.id===node.table_id)
 return node.kind==='form'&&permissions.value.includes('form.delete')&&table&&!table.shared
})
const deleteMessage=computed(()=>{
 const node=nodeEditor.value
 if(!node)return ''
 if(node.kind==='form')return `将删除表单“${node.name}”及其全部记录（含回收站记录），且无法恢复。`
 if(node.kind==='dashboard')return `将删除看板“${node.name}”及其图表配置，不影响来源表单和业务记录。`
 return `确认删除空分组“${node.name}”？`
})
async function submitNode(){
 if(!nodeEditor.value.name.trim())return
 busy.value=true;error.value=''
 try{
  const item={...nodeEditor.value};delete item.parent
  const next=placeMenuNode(nodes.value,item,nodeEditor.value.parent)
  await saveMenu(next);if(item.kind==='dashboard')select(item.id);nodeEditor.value=null;success.value='菜单已保存'
 }catch(e){error.value=e.message}finally{busy.value=false}
}
function requestRemoveNode(){
 if(!canDeleteNode.value||busy.value)return
 if(nodeEditor.value.kind==='group'&&nodeEditor.value.children?.length){error.value='请先将分组内的表单、看板和子分组移出';return}
 if(!discard())return
 error.value='';deleteOpen.value=true
}
async function removeNode(){
 if(!canDeleteNode.value||busy.value)return
 busy.value=true
 error.value=''
 try{
  const node=nodeEditor.value,table=tables.value.find(item=>item.id===node.table_id)
  const result=await postJson(endpoint.value,{node_id:node.id,revision:revision.value,...(table?{table_revision:table.revision}:{})},{method:'DELETE'})
  if(result.deleted_table_id)tables.value=tables.value.filter(item=>item.id!==result.deleted_table_id)
  nodes.value=normalized(result.nodes);revision.value=result.revision
  nodeEditor.value=null;deleteOpen.value=false
  await load()
  await router.replace({path:route.path,query:selected.value?(pageKind.value==='dashboard'?{page:selected.value}:{form:selected.value}):{}})
  success.value='删除完成'
 }catch(e){error.value=e.message}finally{busy.value=false}
}
async function createForm(){
 if(!discard())return
 createKind.value='form';nodeEditor.value={name:'',kind:'new-form',parent:'',icon:'document',color:'#64748b'}
}
async function beginForm(){
 if(!nodeEditor.value.name.trim())return
 busy.value=true;error.value=''
 try{
  const editor=nodeEditor.value
  if(!editor.createdTable){
   const result=await postJson(`/business-tables/?project_id=${appId.value}`,{name:editor.name.trim(),fields:[{key:'code',label:'编号',type:'text',required:true,unique:true}]})
   editor.createdTable=result.table
  }
  const table=editor.createdTable
  const next=placeMenuNode(nodes.value,{id:`form-${table.id}`,kind:'form',name:table.name,table_id:table.id,icon:editor.icon,color:editor.color},editor.parent)
  await saveMenu(next,table)
  nodeEditor.value=null
  await load(table.id)
  tab.value='form';await router.push({path:`/apps/${appId.value}/design`,query:{form:table.id}})
 }catch(e){error.value=e.message}finally{busy.value=false}
}
async function savePresentation(){
 busy.value=true;error.value=''
 try{await postJson(`/projects/${appId.value}/forms/${selected.value}/presentation/`,draft.value,{method:'PATCH'});await load(selected.value);success.value='设置已保存'}catch(e){error.value=e.message}finally{busy.value=false}
}
function moveColumn(index,delta){const next=[...draft.value.columns];[next[index],next[index+delta]]=[next[index+delta],next[index]];draft.value.columns=next}
function changeTab(next){if(loading.value||next===tab.value)return;if(next==='form'&&pageKind.value!=='form')return;if(discard()){success.value='';tab.value=next;setDraft();router.replace({path:route.path,query:{...route.query,tab:next}})}}
watch(visibleDesignExtensions,items=>{if(route.query.tab&&items.some(item=>item.id===route.query.tab)&&loading.value)tab.value=route.query.tab})
onBeforeRouteLeave(discard)
onBeforeRouteUpdate((to, from) => to.path !== from.path ? discard() : true)
function beforeUnload(event){if(JSON.stringify(draft.value)!==savedDraft.value){event.preventDefault();event.returnValue=''}}
window.addEventListener('beforeunload',beforeUnload)
onBeforeUnmount(()=>{generation++;window.removeEventListener('beforeunload',beforeUnload)})
</script>
<template>
 <div class="application-shell" :class="{'designing':designing}">
  <aside class="application-sidebar">
   <div class="application-identity"><v-btn to="/home" icon="mdi-arrow-left" variant="text" size="small" aria-label="返回首页" title="返回首页"/><div class="application-name"><h2>{{appName}}</h2><small>{{ designing ? '应用设计' : '表单应用' }}</small></div></div>
   <div class="application-menu-scroll" aria-label="应用表单导航">
   <div class="menu-tools">
    <v-text-field v-model="formSearch" placeholder="搜索表单" aria-label="搜索本应用表单" prepend-inner-icon="mdi-magnify" density="compact" variant="outlined" hide-details clearable @click:clear="formSearch=''"/>
    <v-menu v-if="designing && canDesign" location="bottom start" origin="top start">
     <template #activator="{props}"><v-btn v-bind="props" icon="mdi-plus" variant="text" size="small" aria-label="新增分组或表单" title="新增"/></template>
     <v-list density="compact"><v-list-item v-if="permissions.includes('dashboard.edit')" title="新增看板" prepend-icon="mdi-chart-box-outline" @click="createBoard"/><v-list-item title="新建层级" prepend-icon="mdi-folder-plus-outline" @click="newNode('group')"/><v-list-item title="新建表单" prepend-icon="mdi-file-plus-outline" @click="createForm"/></v-list>
    </v-menu>
   </div>
   <ApplicationTree :key="formSearch" :nodes="filteredNodes" :selected="selected" :expanded="!!(formSearch||'').trim()" :editable="designing && canDesign" :disabled="busy||loading" @select="select" @edit="editNode" @move="moveMenu"/>
   <p v-if="nodes.length && !filteredNodes.length" class="menu-empty">未找到匹配的表单</p>
   <p v-if="!nodes.length&&!loading" class="menu-empty">{{ designing ? '点击上方“新建层级”或“新建表单”开始配置' : '暂无表单，请进入设计模式配置' }}</p>
   </div>
  </aside>
  <section class="application-content">
   <v-progress-linear v-if="loading" indeterminate color="primary"/>
   <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{error}}<v-btn variant="text" @click="load()">刷新</v-btn></v-alert>
   <v-alert v-if="success" type="success" variant="tonal" closable class="mb-4" @click:close="success=''">{{success}}</v-alert>
   <template v-if="designing">
    <div class="design-title"><div><span class="text-caption">应用设计</span><h1>{{tab==='application-features'?'应用功能':pageTitle||'选择页面开始设计'}}</h1></div></div>
    <v-tabs v-if="!loading" :model-value="tab" color="primary" class="design-tabs" @update:model-value="changeTab"><v-tab v-if="pageKind==='form'" value="form">表单设计</v-tab><v-tab v-for="item in visibleDesignExtensions" :key="item.id" :value="item.id">{{item.title}}</v-tab><v-tab v-if="canDesign&&applicationFeatures.length" value="application-features">应用功能</v-tab></v-tabs>
   </template>
   <div v-if="!active&&!loading&&!applicationPanel" class="application-empty"><v-icon icon="mdi-file-document-plus-outline" size="60"/><h2>{{ designing ? '为应用创建第一张表单' : '应用暂无表单' }}</h2><p>{{ designing ? '在左侧菜单创建分组和表单，并配置层级。' : '点击右上角“设计”，配置表单、流程和菜单层级。' }}</p><v-btn v-if="designing && canDesign" color="primary" @click="createForm">新建表单</v-btn></div>
   <div v-if="(active||applicationPanel)&&!loading" class="application-panel">
    <template v-if="designing&&tab==='application-features'"><component v-for="feature in applicationFeatures" :key="feature.id" :is="feature.component" :project-id="appId" @changed="reloadApplication" /></template>
    <component :is="designPanel" v-else-if="pageKind==='dashboard'&&(!designing||tab==='dashboard')" :key="selected" :page-id="selected" :design-only="designing"/><TableBuilder v-else-if="!designing||tab==='form'" ref="builder" :key="`${appId}-${selected}-${designing}`" embedded :designer="designing" :table-id="selected" :columns="config?.columns" :description="config?.description" :title-field="config?.title_field" @changed="load"/>
    <component v-else-if="designPanel" :is="designPanel" ref="workflow" :key="`${tab}-${selected}`" design-only :project-id="appId" :table-id="selected" :active="active" :draft="draft" :busy="busy" :can-design="canDesign&&!active?.shared" @save="savePresentation" @created="formCreated"/>
   </div>
  </section>
 </div>
 <v-dialog :model-value="!!nodeEditor" max-width="480" :persistent="busy" @update:model-value="!$event&&(nodeEditor=null)"><v-card v-if="nodeEditor" :title="nodeEditor.kind==='new-form'?'新建表单':createKind==='dashboard'?'新增看板':createKind?'新建层级':'菜单设置'"><v-card-text><v-alert v-if="error" type="error" class="mb-3">{{error}}</v-alert><div class="menu-icon-picker"><button v-for="(path,key) in menuIcons" :key="key" type="button" :aria-label="'选择图标 '+key" :class="{chosen:nodeEditor.icon===key}" @click="nodeEditor.icon=key" ><MenuIcon :name="key" /></button></div><v-text-field v-model="nodeEditor.name"  label="名称" maxlength="120" :disabled="busy||!!nodeEditor.createdTable" autofocus/><v-select v-model="nodeEditor.parent" :items="validParents" label="上级层级" :disabled="busy"/></v-card-text><v-card-actions><v-btn v-if="canDeleteNode" color="error" :disabled="busy" @click="requestRemoveNode">{{deleteNodeLabel}}</v-btn><v-spacer/><v-btn :disabled="busy" @click="nodeEditor=null">取消</v-btn><v-btn color="primary" :loading="busy" @click="nodeEditor.kind==='new-form'?beginForm():submitNode()">{{nodeEditor.kind==='new-form'?'创建并设计':'保存'}}</v-btn></v-card-actions></v-card></v-dialog>
 <v-dialog v-model="deleteOpen" max-width="480" :persistent="busy"><v-card :title="deleteNodeLabel"><v-card-text><v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{error}}</v-alert><p>{{deleteMessage}}</p></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="deleteOpen=false">取消</v-btn><v-btn color="error" :loading="busy" @click="removeNode">确认删除</v-btn></v-card-actions></v-card></v-dialog>
</template>
<style scoped>
 .application-shell { min-height: calc(100dvh - var(--app-header-height) - env(safe-area-inset-top)); }
.application-sidebar { position: fixed; inset: 0 auto 0 0; width: var(--application-sidebar-width); z-index: 1005; background: var(--sidebar-bg); color: var(--sidebar-text); border-right: 1px solid var(--sidebar-border); box-shadow: var(--sidebar-shadow); display:flex; flex-direction:column; overflow:hidden; }
.application-menu-scroll { flex:1; min-height:0; overflow-y:auto; overscroll-behavior:contain; padding:0 12px 20px; }
.application-identity { display: flex; flex:0 0 auto; align-items: center; gap: 6px; height: calc(var(--app-header-height) + env(safe-area-inset-top)); padding-top: env(safe-area-inset-top); padding-inline: 12px; border-bottom: 1px solid var(--sidebar-border); background: var(--sidebar-surface); }
.application-name { min-width: 0; }
.application-name small { display: block; margin-top: 3px; font-size: 11px; color: var(--sidebar-muted); }
.application-identity h2 { font-size: 18px; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.application-identity .v-btn { flex-shrink: 0; }
.menu-tools { display: flex; align-items: center; gap: 4px; padding: 12px 0; }
.menu-tools .v-input { min-width: 0; }
.menu-tools > .v-btn { flex: 0 0 32px; width: 32px; height: 32px; }
.menu-empty { padding: 20px 8px; color: var(--muted); font-size: 13px; }
.application-content { padding: 24px; min-width: 0; }
.design-title { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.design-title h1 { font-size: 22px; margin-top: 6px; }
.design-tabs { margin-bottom: 24px; border-bottom: 1px solid var(--line); }
.application-empty { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 18px; min-height: 400px; color: var(--muted); text-align: center; }
@media (max-width: 959px) { .application-content { padding: 16px; } }
@media (max-width: 600px) { .application-menu-scroll { padding-inline: 6px; } .application-identity { padding-inline: 6px; gap: 2px; } .application-name { min-width: 0; }
.application-name small { display: block; margin-top: 3px; font-size: 11px; color: var(--sidebar-muted); }
.application-identity h2 { font-size: 15px; } .application-content { padding: 12px; } }
</style>

<style scoped>.menu-tools :deep(.v-field__input){min-height:30px;padding-block:3px}.menu-tools :deep(.v-field__prepend-inner),.menu-tools :deep(.v-field__append-inner){padding-top:4px}.menu-icon-picker{display:grid;grid-template-columns:repeat(8,1fr);gap:6px;margin-bottom:16px}.menu-icon-picker button{display:grid;place-items:center;padding:8px;border:1px solid var(--line);border-radius:6px}.menu-icon-picker .chosen{border-color:var(--primary);background:var(--sidebar-active)}</style>

<style scoped>
.designing{height:calc(100dvh - var(--app-header-height) - env(safe-area-inset-top));min-height:0;overflow:hidden}
.designing .application-content{height:100%;display:flex;flex-direction:column;overflow:hidden}
.designing .design-title,.designing .design-tabs{flex-shrink:0}
.designing .application-panel{flex:1;min-height:0;overflow:hidden;display:flex;flex-direction:column}
.designing .application-panel>:deep(.v-card){height:100%;display:flex;flex-direction:column;min-height:0}
.designing .application-panel :deep(> .v-card > .v-card-text){flex:1;min-height:0;overflow:auto}
.designing .application-panel>:deep(div){min-height:0}
.designing .application-panel :deep(.builder-dialog){height:100%;max-height:100%;display:flex;flex-direction:column}
.designing .application-panel :deep(.builder-dialog-body){min-height:0;overflow:auto}
</style>

<style scoped>.designing .application-panel :deep(.workflow-center){height:100%;min-height:0}.designing .application-panel :deep(> .v-card > .v-card-title){flex-shrink:0}</style>

<style scoped>.designing .application-content > .v-alert{flex:0 0 auto}.designing .application-content > .v-progress-linear{flex:0 0 auto}</style>

<style scoped>
.designing .application-panel :deep(> div){height:100%;min-height:0}
.designing .application-panel :deep(> div > .v-card){height:100%;display:flex;flex-direction:column;min-height:0}
.designing .application-panel :deep(> div > .v-card > .v-card-text){flex:1;min-height:0;overflow:auto}
</style>
