<script setup>
import { uuid } from '../platform/uuid.js'
import { useConfirmation } from '../platform/confirmation'
const confirmUnsaved = useConfirmation()
import {translateUi as uiCopy} from "../i18n"
import FormTemplatePicker from '../platform/forms/FormTemplatePicker.vue'
import { createFromTemplate } from '../platform/forms/templateApi'

import { computed, inject, ref, watch, onBeforeUnmount } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import MenuIcon from '../components/MenuIcon.vue'
import {selectableMenuIcons, canonicalMenuIcon} from '../platform/coloredMenuIcons'
import ApplicationTree from '../components/ApplicationTree.vue'
import { moveMenuNode, placeMenuNode } from '../platform/applicationMenu'
import TableBuilder from './TableBuilder/index.vue'
import ApplicationFeatures from '../platform/ApplicationFeatures.vue'
import { applicationFeatures, designExtensions, formImporters } from '../platform/plugins/registry'
import { isPluginEnabled } from '../platform/applications'
import { requestJson, postJson } from '../api/http'
import { isDiscardingPreview } from '../platform/requestTransport'
import { setSelectedProjectId } from '../services/projectState'

const route=useRoute(), router=useRouter(), {apps,reload}=inject('erpApps')
const designPanel=computed(()=>visibleDesignExtensions.value.find(item=>item.id===tab.value)?.component)
const designHeaderOpen=inject('designHeaderOpen',ref(false))
const appId=computed(()=>Number(route.params.appId)), designing=computed(()=>route.params.mode==='design')
const appName=computed(()=>apps.value.find(app=>app.id===appId.value)?.project_name||'应用')
const formSearch=ref('')
const expandedGroups=ref({})
function restoreMenuExpansion(){
 try{
  const saved=JSON.parse(window.sessionStorage.getItem(`erp.application.menu.expanded.${appId.value}`)||'{}')
  expandedGroups.value=saved&&typeof saved==='object'&&!Array.isArray(saved)?Object.fromEntries(Object.entries(saved).filter(([,open])=>typeof open==='boolean')):{}
 }catch{expandedGroups.value={}}
}
function toggleMenuGroup({id,open}){
 if(expandedGroups.value[id]===open)return
 expandedGroups.value={...expandedGroups.value,[id]:open}
 try{window.sessionStorage.setItem(`erp.application.menu.expanded.${appId.value}`,JSON.stringify(expandedGroups.value))}catch{/* Navigation remains usable when browser storage is unavailable. */}
}
const catalogSnapshot=ref(null)
const tables=ref([]),nodes=ref([]),revision=ref(0),presentations=ref([]),permissions=ref([]),selected=ref(null),tab=ref('form')
const error=ref(''),success=ref(''),loading=ref(false),busy=ref(false),builder=ref(null),workflow=ref(null),nodeEditor=ref(null),createKind=ref('')
const deleteOpen=ref(false)
const draft=ref({views:{},columns:[],description:'',title_field:'',revision:0}),savedDraft=ref('')
const pageKind=computed(()=>flat.value.find(n=>n.id===selected.value)?.kind==='dashboard'?'dashboard':'form')
const active=computed(()=>tables.value.find(t=>t.id===selected.value))
const canDesign=computed(()=>permissions.value.includes('form.design'))
const visibleDesignExtensions=computed(()=>designExtensions.value.filter(item=>
 (item.pageTypes||['form']).includes(pageKind.value)
 &&(!item.applicationPlugin||isPluginEnabled(apps.value.find(app=>app.id===appId.value),item.applicationPlugin))
 &&(!item.permissions||item.permissions.every(code=>permissions.value.includes(code)))
 &&(!item.visibleFor||item.visibleFor(active.value))
))
const topDesignExtensions=computed(()=>visibleDesignExtensions.value.filter(item=>!item.featureMenu))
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
function setDraft(){draft.value={views:JSON.parse(JSON.stringify(config.value?.views||{})),columns:config.value?.columns?.filter(k=>active.value?.fields.some(f=>f.key===k))||active.value?.fields.map(f=>f.key)||[],description:config.value?.description||'',title_field:config.value?.title_field||'',revision:config.value?.revision||0};savedDraft.value=JSON.stringify(draft.value)}
async function discard(){
 if(isDiscardingPreview())return true
 if(await builder.value?.discard?.()===false)return false
 if(await workflow.value?.discard?.()===false)return false
 return JSON.stringify(draft.value)===savedDraft.value || await confirmUnsaved()
}
async function load(prefer){
 const id=appId.value,current=++generation;loading.value=true;error.value=''
 try{
  const [layout,catalog]=await Promise.all([requestJson(`/projects/${id}/application/`),requestJson(`/business-tables/?project_id=${id}&statistics=false`)])
  if(current!==generation)return
  catalogSnapshot.value=catalog;tables.value=catalog.tables;permissions.value=layout.permissions;revision.value=layout.revision;presentations.value=layout.presentations;nodes.value=normalized(layout.nodes)
  const next=prefer||route.query.page||Number(route.query.form)||selected.value
  selected.value=flat.value.some(n=>n.kind==='dashboard'&&n.id===next)||tables.value.some(t=>t.id===next)?next:tables.value[0]?.id||flat.value.find(n=>n.kind==='dashboard')?.id||null
  setDraft()
  if(!designing.value){tab.value=pageKind.value==='dashboard'?'dashboard':'form';return}
  if(designing.value&&!canDesign.value&&!permissions.value.includes('workflow.design')){await router.replace({path:`/apps/${id}`,query:selected.value?{form:selected.value}:{}});return}
  if(!canDesign.value&&!route.query.tab&&permissions.value.includes('workflow.design')){tab.value=topDesignExtensions.value[0]?.id||'form';return}
  if(canDesign.value&&pageKind.value==='form'&&(!route.query.tab||route.query.tab==='form'||route.query.tab==='application-features'&&route.query.feature==='platform.form-design')){
   tab.value='form';await router.replace({path:route.path,query:{...route.query,tab:'form',feature:undefined}});return
  }
  if(canDesign.value&&visibleDesignExtensions.value.some(item=>item.id===route.query.tab&&item.featureMenu)){
   const feature=`${visibleDesignExtensions.value.find(item=>item.id===route.query.tab).plugin}.${route.query.tab}`
   tab.value='application-features';await router.replace({path:route.path,query:{...route.query,tab:'application-features',feature}});return
  }
  if(route.query.tab==='application-features'&&canDesign.value&&applicationFeatures.value.length)tab.value='application-features'
  else if(route.query.tab&&visibleDesignExtensions.value.some(item=>item.id===route.query.tab))tab.value=route.query.tab
  else if(tab.value!=='application-features'&&!visibleDesignExtensions.value.some(item=>item.id===tab.value))tab.value=pageKind.value==='dashboard'?'dashboard':'form'
 }catch(e){if(current===generation)error.value=e.message}finally{if(current===generation)loading.value=false}
}
async function reloadApplication(){if(!await discard())return;await reload();await load(selected.value)}
async function formCreated(tableId){await load(tableId);tab.value='form';await router.replace({path:route.path,query:{form:tableId,tab:'form'}})}
watch(appId,()=>{restoreMenuExpansion();setSelectedProjectId(appId.value);selected.value=null;nodes.value=[];tables.value=[];load()},{immediate:true})
watch(selected,setDraft)
async function select(id){
 if(id===selected.value||!await discard())return
 const previous=tab.value;selected.value=id
 tab.value=designing.value&&pageKind.value==='form'?(previous==='application-features'||topDesignExtensions.value.some(item=>item.id===previous)?previous:'form'):pageKind.value==='dashboard'?'dashboard':'form'
 success.value='';router.replace({path:route.path,query:{...(pageKind.value==='dashboard'?{page:id}:{form:id}),...(designing.value?{tab:tab.value}:{}),...(tab.value==='application-features'?{feature:route.query.feature}:{})}})
}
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
function createBoard(){createKind.value='dashboard';nodeEditor.value={id:uuid(),name:'',kind:'dashboard',parent:'',icon:'chart'}}
function newNode(kind){createKind.value=kind;nodeEditor.value={id:uuid(),name:'',kind,children:[],parent:'',icon:'folder',color:'#64748b'}}
function editNode(node){const original=flat.value.find(item=>item.id===node.id)||node;createKind.value='';nodeEditor.value={...JSON.parse(JSON.stringify(original)),icon:original.icon||(original.kind==='group'?'folder':'document'),color:original.color||'#64748b',parent:original.parent||''}}
const validParents=computed(()=>{if(!nodeEditor.value)return parents.value;const banned=new Set([nodeEditor.value.id,...flatten(nodeEditor.value.children||[]).map(n=>n.id)]);return parents.value.filter(p=>!banned.has(p.value))})
const deleteNodeLabel=computed(()=>({group:'删除空分组',form:'删除表单',dashboard:'删除看板'}[nodeEditor.value?.kind]||'删除'))
const canDeleteNode=computed(()=>{
 const node=nodeEditor.value
 if(!node||createKind.value||!canDesign.value)return false
 if(node.kind==='group')return true
 if(node.kind==='dashboard')return permissions.value.includes('dashboard.edit')
 const table=tables.value.find(item=>item.id===node.table_id)
 return node.kind==='form'&&permissions.value.includes('form.delete')&&table&&!table.shared&&!table.design_policy?.delete_locked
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
async function requestRemoveNode(){
 if(!canDeleteNode.value||busy.value)return
 if(nodeEditor.value.kind==='group'&&nodeEditor.value.children?.length){error.value='请先将分组内的表单、看板和子分组移出';return}
 if(!await discard())return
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
const templateDesignerOpen = ref(false)
const formChoiceOpen=ref(false), formMode=ref('new'), importer=ref(null), importBusy=ref(false)
const availableImporters=computed(()=>formImporters.value.filter(item=>item.permissions.every(code=>permissions.value.includes(code))))
async function createForm(){
 if(!await discard())return
 formChoiceOpen.value=true
}
function chooseForm(mode){
 formChoiceOpen.value=false;formMode.value=mode
 createKind.value='form';nodeEditor.value={template:null,name:'',kind:'new-form',parent:'',icon:'document',color:'#64748b'}
}
async function importedForm(tableId){importer.value=null;await formCreated(tableId)}
async function beginForm(){
 if(!nodeEditor.value.name.trim())return
 busy.value=true;error.value=''
 try{
  const editor=nodeEditor.value
  if(!editor.createdTable){
   if(formMode.value==='template'&&!editor.template?.ready)throw new Error(uiCopy('请选择模板并完整配置关联目标表'))
   const result=editor.template ? await createFromTemplate(appId.value,editor.template,editor.name.trim()) : await postJson(`/business-tables/?project_id=${appId.value}`,{name:editor.name.trim(),fields:[{key:'code',label:'编号',type:'text',required:true,unique:true}]})
   editor.createdTable=result.table
  }
  const table=editor.createdTable
  const next=placeMenuNode(nodes.value,{id:`form-${table.id}`,kind:'form',name:table.name,table_id:table.id,icon:editor.icon,color:editor.color},editor.parent)
  await saveMenu(next,table)
  nodeEditor.value=null
  await load(table.id)
  tab.value='form';await router.push({path:`/apps/${appId.value}/design`,query:{form:table.id,tab:'form'}})
 }catch(e){error.value=e.message}finally{busy.value=false}
}
async function savePresentation(){
 busy.value=true;error.value=''
 try{await postJson(`/projects/${appId.value}/forms/${selected.value}/presentation/`,draft.value,{method:'PATCH'});await load(selected.value);success.value='设置已保存'}catch(e){error.value=e.message}finally{busy.value=false}
}
function moveColumn(index,delta){const next=[...draft.value.columns];[next[index],next[index+delta]]=[next[index+delta],next[index]];draft.value.columns=next}
async function changeFeature(item){
 const failure=await router.replace({path:route.path,query:{...route.query,feature:item.id}})
 if(!failure)setDraft()
 return !failure
}
async function changeTab(next){if(loading.value||next===tab.value)return;if(next==='form'&&pageKind.value!=='form')return;if(await discard()){success.value='';tab.value=next;setDraft();router.replace({path:route.path,query:{...route.query,tab:next,feature:next==='application-features'?route.query.feature:undefined}})}}
watch(visibleDesignExtensions,items=>{if(route.query.tab&&items.some(item=>item.id===route.query.tab)&&loading.value)tab.value=route.query.tab})
onBeforeRouteLeave(discard)
onBeforeRouteUpdate((to, from) => to.path !== from.path || to.query.feature !== from.query.feature ? discard() : true)
function beforeUnload(event){if(JSON.stringify(draft.value)!==savedDraft.value){event.preventDefault();event.returnValue=''}}
window.addEventListener('beforeunload',beforeUnload)
onBeforeUnmount(()=>{generation++;window.removeEventListener('beforeunload',beforeUnload)})
</script>
<template>
 <div class="application-shell" :class="{'designing':designing}">
  <aside class="application-sidebar">
   <div class="application-identity">
    <v-btn v-if="designing && !designHeaderOpen" :to="{path:`/apps/${appId}`,query:route.query}" icon="mdi-arrow-left" size="small" variant="text" :aria-label="$label('返回应用')" v-tooltip:bottom="$label('返回应用')"/>
    <v-btn v-else to="/home" icon="mdi-arrow-left" variant="text" size="small" :aria-label="$label(&quot;返回首页&quot;)" v-tooltip:bottom="$label(&quot;返回首页&quot;)"/><div class="application-name"><h2>{{appName}}</h2><small>{{ designing ? $label("应用设计") : $label("表单应用") }}</small></div>
    <v-btn v-if="designing" class="ml-auto" size="small" variant="text" :icon="designHeaderOpen?'mdi-chevron-up':'mdi-chevron-down'" :aria-expanded="designHeaderOpen" :aria-label="$label(designHeaderOpen?'收起顶部工具栏':'展开顶部工具栏')" v-tooltip:bottom="$label(designHeaderOpen?'收起顶部工具栏':'展开顶部工具栏')" @click="designHeaderOpen=!designHeaderOpen"/>
   </div>
   <div class="application-menu-scroll" :aria-label="$label(&quot;应用表单导航&quot;)">
   <div class="menu-tools">
    <v-text-field v-model="formSearch" :placeholder="$label(&quot;搜索表单&quot;)" :aria-label="$label(&quot;搜索本应用表单&quot;)" prepend-inner-icon="mdi-magnify" density="compact" variant="outlined" hide-details clearable @click:clear="formSearch=''"/>
    <v-menu v-if="designing && canDesign" location="bottom start" origin="top start">
     <template #activator="{props}"><v-btn v-bind="props" data-tour="form-menu" icon="mdi-plus" variant="text" size="small" :aria-label="$label(&quot;新增分组或表单&quot;)" v-tooltip:bottom="$label(&quot;新增&quot;)"/></template>
     <v-list density="compact"><v-list-item v-if="permissions.includes('dashboard.edit')" :title="$label(&quot;新增看板&quot;)" prepend-icon="mdi-chart-box-outline" @click="createBoard"/><v-list-item :title="$label(&quot;新建层级&quot;)" prepend-icon="mdi-folder-plus-outline" @click="newNode('group')"/><v-list-item :title="$label(&quot;新建模板&quot;)" prepend-icon="mdi-file-document-multiple-outline" @click="templateDesignerOpen=true"/><v-list-item data-tour="new-form-menu-item" :title="$label(&quot;新建表单&quot;)" prepend-icon="mdi-file-plus-outline" @click="createForm"/></v-list>
    </v-menu>
   </div>
   <ApplicationTree data-tour="form-tree" :key="formSearch" :nodes="filteredNodes" :selected="selected" :expanded="!!(formSearch||'').trim()" :expanded-groups="expandedGroups" :editable="designing && canDesign" :disabled="busy||loading" @toggle-group="toggleMenuGroup" @select="select" @edit="editNode" @move="moveMenu"/>
   <p v-if="nodes.length && !filteredNodes.length" class="menu-empty"> {{ $label("未找到匹配的表单") }} </p>
   <p v-if="!nodes.length&&!loading" class="menu-empty">{{ designing ? $label("点击上方“新建层级”或“新建表单”开始配置") : $label("暂无表单，请进入设计模式配置") }}</p>
   </div>
  </aside>
  <section class="application-content">
   <v-progress-linear v-if="loading" indeterminate color="primary"/>
   <v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{$label(error)}}<v-btn variant="text" @click="load()"> {{ $label("刷新") }} </v-btn></v-alert>
   <v-alert v-if="success" type="success" variant="tonal" closable class="mb-4" @click:close="success=''">{{$label(success)}}</v-alert>
   <template v-if="designing">
    <v-tabs v-if="!loading" :model-value="tab" color="primary" class="design-tabs" @update:model-value="changeTab"><v-tab v-if="canDesign&&pageKind==='form'" value="form">{{ $label('表单设计') }}</v-tab><v-tab v-for="item in topDesignExtensions" :key="item.id" :value="item.id">{{item.title}}</v-tab><v-tab v-if="canDesign&&applicationFeatures.length" data-tour="application-features" value="application-features"> {{ $label("应用功能") }} </v-tab></v-tabs>
   </template>
   <div v-if="!active&&!loading&&!applicationPanel" class="application-empty"><v-icon icon="mdi-file-document-plus-outline" size="60"/><h2>{{ designing ? $label("为应用创建第一张表单") : $label("应用暂无表单") }}</h2><p>{{ designing ? $label("在左侧菜单创建分组和表单，并配置层级。") : $label("点击右上角“设计”，配置表单、流程和菜单层级。") }}</p><v-btn v-if="designing && canDesign" color="primary" data-tour="create-form" @click="createForm"> {{ $label("新建表单") }} </v-btn></div>
   <div v-if="(active||applicationPanel)&&!loading" class="application-panel">
    <ApplicationFeatures v-if="designing&&tab==='application-features'" ref="workflow" :project-id="appId" :active="active" :tables="tables" :draft="draft" :busy="busy" :can-design="canDesign" :extensions="visibleDesignExtensions" :before-change="changeFeature" @changed="reloadApplication" @save="savePresentation" @create="createForm"/>
    <component :is="designPanel" v-else-if="pageKind==='dashboard'&&(!designing||tab==='dashboard')" ref="workflow" :key="selected" :page-id="selected" :design-only="designing"/><TableBuilder v-else-if="!designing||tab==='form'" ref="builder" :key="`${appId}-${selected}-${designing}`" embedded :designer="designing" :catalog="catalogSnapshot" :table-id="selected" :views="config?.views" :columns="config?.columns" :description="config?.description" :title-field="config?.title_field" @changed="load"/>
    <component v-else-if="designPanel" :is="designPanel" ref="workflow" :key="`${tab}-${selected}`" design-only :project-id="appId" :table-id="selected" :active="active" :draft="draft" :busy="busy" :can-design="canDesign&&!active?.shared" @save="savePresentation" @created="formCreated"/>
   </div>
  </section>
 </div>
 <v-dialog data-tour="form-choice-dialog" v-model="formChoiceOpen" max-width="920"><v-card class="form-choice-dialog"><header class="form-choice-heading"><div><h2> {{ $label("新建表单") }} </h2><p> {{ $label("选择适合的方式，开始搭建业务表单") }} </p></div><v-btn icon="mdi-close" variant="text" :aria-label="$label(&quot;关闭新建表单&quot;)" @click="formChoiceOpen=false"/></header><v-card-text class="form-choice-grid">
  <button type="button" class="form-choice" data-tour="blank-form" @click="chooseForm('new')"><span class="choice-icon"><v-icon icon="mdi-file-plus-outline" size="32"/></span><strong> {{ $label("新建") }} </strong><span> {{ $label("从空白表单开始，自由设计字段") }} </span></button>
  <button type="button" class="form-choice" @click="chooseForm('template')"><span class="choice-icon choice-template"><v-icon icon="mdi-file-document-multiple-outline" size="32"/></span><strong> {{ $label("模板") }} </strong><span> {{ $label("复用已有模板，快速创建表单") }} </span></button>
  <button v-for="item in availableImporters" :key="item.id" type="button" class="form-choice" @click="formChoiceOpen=false;importer=item"><span class="choice-icon choice-import"><v-icon :icon="item.icon" size="32"/></span><strong>{{item.title}}</strong><span>{{item.description}}</span></button>
  <button v-if="!availableImporters.length" type="button" class="form-choice" disabled><span class="choice-icon choice-import"><v-icon icon="mdi-file-import-outline" size="32"/></span><strong> {{ $label("导入") }} </strong><span> {{ $label("需启用导入插件并具有建表权限") }} </span></button>
 </v-card-text></v-card></v-dialog>
 <v-dialog :model-value="!!importer" max-width="1200" scrollable :persistent="importBusy" @update:model-value="!$event&&(importer=null)"><v-card class="form-import-dialog"><header class="form-choice-heading"><h2> {{ $label("导入表单") }} </h2><v-btn icon="mdi-close" variant="text" :aria-label="$label(&quot;关闭导入表单&quot;)" :disabled="importBusy" @click="importer=null"/></header><v-card-text><component v-if="importer" :is="importer.component" :project-id="appId" @busy="importBusy=$event" @created="importedForm"/></v-card-text></v-card></v-dialog>
 <v-dialog :model-value="!!nodeEditor" max-width="720" :persistent="busy" @update:model-value="!$event&&(nodeEditor=null)"><v-card v-if="nodeEditor" class="template-create-dialog" :title="nodeEditor.kind==='new-form'?(formMode==='template'?$label(&quot;从模板创建表单&quot;):$label(&quot;新建表单&quot;)):createKind==='dashboard'?$label(&quot;新增看板&quot;):createKind?$label(&quot;新建层级&quot;):$label(&quot;菜单设置&quot;)"><v-card-text><v-alert v-if="error" type="error" class="mb-3">{{$label(error)}}</v-alert><div class="menu-icon-picker"><button v-for="(_,key) in selectableMenuIcons" :key="key" type="button" :aria-label="$label(&quot;选择图标 &quot;)+key" :class="{chosen:canonicalMenuIcon(nodeEditor.icon)===key}" @click="nodeEditor.icon=key" ><MenuIcon :name="key" /></button></div><v-text-field data-tour="form-name" v-model="nodeEditor.name" :label="$label(&quot;名称&quot;)" maxlength="120" :disabled="busy||!!nodeEditor.createdTable" autofocus/><FormTemplatePicker v-if="nodeEditor.kind==='new-form'&&formMode==='template'" v-model="nodeEditor.template" :project-id="appId" :disabled="busy||!!nodeEditor.createdTable"/><v-select v-model="nodeEditor.parent" :items="validParents" :label="$label(&quot;上级层级&quot;)" :disabled="busy"/></v-card-text><v-card-actions><v-btn v-if="canDeleteNode" color="error" :disabled="busy" @click="requestRemoveNode">{{deleteNodeLabel}}</v-btn><v-btn v-if="nodeEditor.kind==='new-form'" :disabled="busy||!!nodeEditor.createdTable" @click="nodeEditor=null;formChoiceOpen=true"> {{ $label("返回") }} </v-btn><v-spacer/><v-btn :disabled="busy" @click="nodeEditor=null"> {{ $label("取消") }} </v-btn><v-btn color="primary" :loading="busy" :disabled="nodeEditor.kind==='new-form'&&formMode==='template'&&!nodeEditor.template?.ready" data-tour="save-form" @click="nodeEditor.kind==='new-form'?beginForm():submitNode()">{{nodeEditor.kind==='new-form'?$label("创建并设计"):$label("保存")}}</v-btn></v-card-actions></v-card></v-dialog>
 <TableBuilder v-if="templateDesignerOpen" embedded template-only @template-saved="templateDesignerOpen=false;success='模板已创建，可在新建表单时选择'" @template-cancel="templateDesignerOpen=false"/>
 <v-dialog v-model="deleteOpen" max-width="480" :persistent="busy"><v-card :title="deleteNodeLabel"><v-card-text><v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{$label(error)}}</v-alert><p>{{deleteMessage}}</p></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="deleteOpen=false"> {{ $label("取消") }} </v-btn><v-btn color="error" :loading="busy" @click="removeNode"> {{ $label("确认删除") }} </v-btn></v-card-actions></v-card></v-dialog>
</template>
<style scoped>
.form-choice-heading{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:24px 28px;border-bottom:1px solid var(--line)}.form-choice-heading h2{font-size:22px;margin:0}.form-choice-heading p{font-size:13px;color:var(--muted);margin:6px 0 0}.form-choice-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px;padding:28px!important}.form-choice{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;min-height:208px;padding:24px 16px;border:1px solid var(--line);border-radius:16px;background:var(--panel);color:var(--text);text-align:center;transition:border-color .15s,background .15s;cursor:pointer}.form-choice:hover,.form-choice:focus-visible{border-color:rgb(var(--v-theme-primary));background:rgba(var(--v-theme-primary),.035);outline:2px solid rgba(var(--v-theme-primary),.15)}.form-choice:disabled{opacity:.5;cursor:default}.form-choice strong{font-size:18px}.form-choice>span:last-child{font-size:12px;line-height:1.7;color:var(--muted)}.choice-icon{display:grid;place-items:center;width:62px;height:62px;border-radius:18px;background:rgba(var(--v-theme-primary),.08);color:rgb(var(--v-theme-primary))}.choice-template{background:rgba(var(--v-theme-secondary),.1);color:rgb(var(--v-theme-secondary))}.choice-import{background:rgba(var(--v-theme-success),.1);color:rgb(var(--v-theme-success))}.form-import-dialog>.v-card-text{padding:0!important;min-height:0}@media(max-width:600px){.form-choice-grid{grid-template-columns:minmax(0,1fr);gap:12px;padding:18px!important}.form-choice{min-height:136px;gap:10px}.form-choice-heading{padding:18px}.choice-icon{width:46px;height:46px;border-radius:12px}}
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
.design-tabs { margin-bottom: 12px; border-bottom: 1px solid var(--line); }
.application-empty { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 18px; min-height: 400px; color: var(--muted); text-align: center; }
@media (max-width: 959px) { .application-content { padding: 16px; } }
@media (max-width: 600px) { .application-menu-scroll { padding-inline: 6px; } .application-identity { padding-inline: 6px; gap: 2px; } .application-name { min-width: 0; }
.application-name small { display: block; margin-top: 3px; font-size: 11px; color: var(--sidebar-muted); }
.application-identity h2 { font-size: 15px; } .application-content { padding: 12px; } }
</style>

<style scoped>.menu-tools :deep(.v-field__input){min-height:30px;padding-block:3px}.menu-tools :deep(.v-field__prepend-inner),.menu-tools :deep(.v-field__append-inner){padding-top:4px}.menu-icon-picker{display:grid;grid-template-columns:repeat(8,1fr);gap:6px;margin-bottom:16px}.menu-icon-picker button{display:grid;place-items:center;padding:8px;border:1px solid var(--line);border-radius:6px}.menu-icon-picker .chosen{border-color:var(--primary);background:var(--sidebar-active)}</style>

<style scoped>
.designing{height:calc(100dvh - var(--design-header-height, var(--app-header-height)) - env(safe-area-inset-top));min-height:0;overflow:hidden}
.designing .application-content{height:100%;padding-top:8px;display:flex;flex-direction:column;overflow:hidden}
.designing .design-tabs{flex-shrink:0}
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

<style scoped>
.template-create-dialog{border:1px solid var(--line);background:var(--panel)}.template-create-dialog :deep(.v-card-text){display:grid;gap:18px}.template-create-dialog .menu-icon-picker{padding:12px;background:rgba(var(--v-theme-on-surface),.025);border:1px solid var(--line);border-radius:12px}@media(max-width:600px){}
</style>

<style scoped>
.template-create-dialog :deep(.v-card-text){grid-template-columns:minmax(0,1fr)}.template-create-dialog :deep(.v-card-text)>*{min-width:0;max-width:100%}.template-create-dialog .menu-icon-picker{grid-template-columns:repeat(8,minmax(0,1fr));margin-bottom:0}.template-create-dialog .menu-icon-picker button{min-width:0;padding:6px}@media(max-width:600px){.template-create-dialog .menu-icon-picker{grid-template-columns:repeat(6,minmax(0,1fr));padding:10px;gap:6px}}
</style>
