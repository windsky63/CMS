<script setup>
import { useEditGroup } from '../../platform/designHistory'
const editGroup = useEditGroup()
import { useConfirmation } from '../../platform/confirmation'
const confirmUnsaved = useConfirmation()
import {computed,inject,ref,watch,onMounted,onBeforeUnmount} from 'vue'
import {onBeforeRouteLeave,onBeforeRouteUpdate} from 'vue-router'
import {showNotice} from '../../platform/feedback'
import {language as uiLocale,translateUi,t} from '../../i18n'
import {submitJob} from '../../platform/jobs/api'
import FieldValue from '../../platform/forms/FieldValue.vue'
import BoardWidget from './BoardWidget.vue'
import WidgetProperties from './WidgetProperties.vue'
import {componentGroups,createWidget,widgetId} from './catalog'
import {placeWidget,mergePageWidgets} from './layout'
import {flattenWidgets,placeInSlot,detachWidget,removeWidget as removeFromBoard,resizeLayout as resizeColumns} from './containers'
import {dashboardPanels as registeredPanels} from '../../platform/plugins/registry'
import {isPluginEnabled} from '../../platform/applications'
import {requestJson,postJson} from '../../api/http'
import {fetchBusinessTables} from '../../api/businessTables'
import {selectedProjectId} from '../../services/projectState'

const props=defineProps({designOnly:Boolean,pageId:String})
const {apps}=inject('erpApps')
const panels=computed(()=>registeredPanels.value.filter(panel=>isPluginEnabled(apps.value.find(app=>app.id===Number(selectedProjectId.value)),panel.plugin)))
const palette=computed(()=>componentGroups(panels.value))
const pagePrefix=computed(()=>props.pageId?'p'+props.pageId.replaceAll('-','_')+'__':'')
const capture=ref(null)
async function snapshotImage(){
 if(!capture.value)return
 busy.value=true;error.value=''
 try{
  const {toPng}=await import('html-to-image')
  const node=capture.value
  if(node.scrollHeight*node.scrollWidth>24000000||Math.max(node.scrollHeight,node.scrollWidth)>16000)throw Error('页面过大，请拆分后导出')
  const link=document.createElement('a')
  link.download='看板.png'
  link.href=await toPng(node,{pixelRatio:1,skipFonts:true,backgroundColor:getComputedStyle(document.body).backgroundColor,width:node.scrollWidth,height:node.scrollHeight})
  link.click()
 }catch(e){error.value=e.message}
 finally{busy.value=false}
}
const board=ref({widgets:[],results:[],revision:0}),draft=ref([]),snapshot=ref('[]')
const tables=ref([]),permissions=ref([]),busy=ref(false),error=ref(''),selected=ref(null),detail=ref(null),versions=ref(null)
const dialogError=ref('')
watch([detail,versions],()=>{dialogError.value=''})
const refreshKey=ref(0)
const drag=ref(null),drop=ref(null),full=ref(false),fullWidget=ref(null)
const canEdit=computed(()=>permissions.value.includes('dashboard.edit'))
const editing=computed(()=>props.designOnly&&canEdit.value)
const draftState=computed(()=>JSON.stringify(draft.value))
const dirty=computed(()=>draftState.value!==snapshot.value)
const flatDraft=computed(()=>flattenWidgets(draft.value))
const editor=computed(()=>flatDraft.value.find(item=>item.id===selected.value))
const showProperties=computed(()=>props.designOnly&&!full.value&&editor.value&&editor.value.kind!=='layout')
const nestedEditor=computed(()=>draft.value.some(item=>item.kind==='layout'&&item.children.some(child=>child?.id===selected.value)))
const total=computed(()=>flattenWidgets(mergePageWidgets(board.value.widgets,draft.value,pagePrefix.value)).length)
const visibleWidgets=computed(()=>fullWidget.value?flatDraft.value.filter(item=>item.id===fullWidget.value):draft.value)
const clone=value=>JSON.parse(JSON.stringify(value))
const url=(suffix='')=>`/projects/${selectedProjectId.value}/data-dashboard/board/${suffix}`
let generation=0,ownsFullscreen=false

const undo=ref([]),redo=ref([])
let lastDraft='[]'
watch(draftState,value=>{
 if(value===lastDraft)return
 if(editing.value){if(editGroup.begin())undo.value=[...undo.value.slice(-49),lastDraft];redo.value=[]}
 lastDraft=value
})
function travel(from,to){
 if(!from.length||busy.value)return
 editGroup.reset()
 to.push(draftState.value)
 lastDraft=from.pop()
 draft.value=JSON.parse(lastDraft)
 if(!editor.value)selected.value=null
}
const exportMessage=ref('')
function exportBoard(widget){
 run(async current=>{
  const {filters,link}=runtime()
  await submitJob(selectedProjectId.value,'dashboard.export',{widget_id:widget.id,revision:board.value.revision,filters,link},widgetId('export_'))
  if(current===generation)exportMessage.value=translateUi('导出已提交，可在后台管理的任务中心查看进度和下载结果。')
 })
}
const inputs=ref({}),applied=ref({}),link=ref(null),pages=ref({})
const savedWidgets=computed(()=>flattenWidgets(board.value.widgets.filter(w=>!pagePrefix.value||w.id.startsWith(pagePrefix.value))))
const controls=computed(()=>{
 const result=new Map()
 for(const widget of savedWidgets.value){
  const table=resultFor(widget)?.result?.table
  for(const b of widget.bindings||[]){
   const field=table?.fields.find(f=>f.key===b.field)
   if(field&&!result.has(b.name))result.set(b.name,{name:b.name,field,table})
  }
 }
 return [...result.values()]
})
function clearRuntime(){
 exportMessage.value='';inputs.value={};applied.value={};link.value=null;pages.value={};detail.value=null
}
function runtime(filters=applied.value,current=link.value,positions=pages.value){
 return {pagePrefix:pagePrefix.value,filters,link:current&&{id:current.id,value:current.value},pages:positions,widgets:savedWidgets.value.map(w=>w.id)}
}
function updateResults(filters,current=null,positions={}){
 if(dirty.value)return
 run(async generationId=>{
  try{
   const response=await postJson(url(),runtime(filters,current,positions),{readOnly:true})
   if(generationId!==generation)return
   if(response.revision!==board.value.revision){clearRuntime();board.value=response;resetDraft();return}
   board.value=response;applied.value=clone(filters);link.value=current;pages.value=positions;detail.value=null
  }catch(e){
   if(generationId===generation&&[401,403,404].includes(e.status)){board.value.results=[];clearRuntime()}
   throw e
  }
 })
}
function changePage(item,page){updateResults(applied.value,link.value,{...pages.value,[item.id]:page})}
function resetDraft(){
  function normalize(item){
    const copy={...item,kind:item.kind||'metric',width:item.width||12,height:item.height||360}
    if(copy.kind==='metric'){copy.chart||='table';copy.query.group_by||=[]}
    if(copy.kind==='layout')copy.children=copy.children.map(child=>child?normalize(child):null)
    return copy
  }
  draft.value=clone(board.value.widgets.filter(item=>!pagePrefix.value||item.id.startsWith(pagePrefix.value))).map(normalize)
  editGroup.reset()
  snapshot.value=draftState.value
  lastDraft=snapshot.value;undo.value=[];redo.value=[]
  if(!flatDraft.value.some(item=>item.id===selected.value))selected.value=null
}
async function discard(){
  if(!dirty.value)return true
  if(!await confirmUnsaved())return false
  resetDraft();return true
}
defineExpose({discard})
async function load(refreshPanels=false,afterSave=false){
  const current=++generation
  if(!selectedProjectId.value)return
  busy.value=true;error.value=''
  try{
    const [data,me]=await Promise.all([pagePrefix.value?postJson(url(),{pagePrefix:pagePrefix.value},{readOnly:true}):requestJson(url()),requestJson(`/accounts/me/?project_id=${selectedProjectId.value}`)])
    if(current!==generation)return
    clearRuntime();board.value=data;permissions.value=me.permissions||[];if(!dirty.value)resetDraft();if(refreshPanels)refreshKey.value++
    if(editing.value){const catalog=await fetchBusinessTables({statistics:false});if(current===generation)tables.value=catalog.tables}
  }catch(cause){
    if(current===generation){
      if([401,403,404].includes(cause.status)){clearRuntime();board.value.results=[]}
      error.value=afterSave?t('refreshAfterSave'):cause.message
    }
  }
  finally{if(current===generation)busy.value=false}
}
async function run(operation){
  if(busy.value)return
  const current=generation;busy.value=true;error.value='';dialogError.value=''
  try{await operation(current)}catch(cause){
    if(current===generation){
      if(detail.value||versions.value)dialogError.value=cause.message
      else error.value=cause.message
    }
  }
  finally{if(current===generation)busy.value=false}
}
async function reloadSaved(){
  const reload=load(false,true)
  const expected=generation
  await reload
  if(expected===generation&&!error.value)showNotice('success',t('boardSaved'))
}
async function refresh(){if(!busy.value&&await discard())await load(true)}
function addKind(kind,target,position){
  if(!editing.value||busy.value||total.value>=20)return
  const item=createWidget(kind,pagePrefix.value,panels.value)
  if(!item)return
  const placed=target?placeWidget(draft.value,item,target,position):[...draft.value,{...item,start_row:true}]
  if(!placed){error.value=translateUi('同一行最多放置四个组件，请拖到上下边缘换行。');return}
  draft.value=placed;selected.value=item.id;error.value=''
}
function duplicate(item){
  if(!editing.value||busy.value||total.value+flattenWidgets([item]).length>20)return
  const copy={...clone(item),start_row:true}
  for(const widget of flattenWidgets([copy]))widget.id=widgetId(pagePrefix.value)
  const index=draft.value.findIndex(widget=>widget.id===item.id||widget.kind==='layout'&&widget.children.some(child=>child?.id===item.id))
  draft.value.splice(index+1,0,copy);selected.value=copy.id
}
function remove(item){if(!editing.value||busy.value)return;draft.value=removeFromBoard(draft.value,item.id);if(!flatDraft.value.some(widget=>widget.id===selected.value))selected.value=null}
function changeColumns(id,columns){if(editing.value&&!busy.value){draft.value=resizeColumns(draft.value,id,columns);selected.value=id}}
function renameWidget(id,title){
 if(!editing.value||busy.value||typeof title!=='string')return
 const item=flatDraft.value.find(widget=>widget.id===id)
 if(item)item.title=title.slice(0,120)
}
function resizeWidget(id,{height,fixed}){
 if(!editing.value||busy.value||!Number.isFinite(height))return
 const item=flatDraft.value.find(widget=>widget.id===id)
 if(!item)return
 item.height=Math.max(80,Math.min(1200,Math.round(height)))
 if(fixed===undefined)delete item.fixed_height
 else item.fixed_height=fixed
}
function startDrag(event,item,kind){
  if(!editing.value||busy.value){event.preventDefault();return}
  drag.value=kind?{kind}:{id:item.id};drop.value=null
  event.dataTransfer.effectAllowed=kind?'copy':'move'
  event.dataTransfer.setData('application/erp-dashboard',JSON.stringify(drag.value))
}
function endDrag(){drag.value=null;drop.value=null}
function previewSlot(event,item,index){
  if(!drag.value||!editing.value||busy.value)return
  event.preventDefault();event.stopPropagation();drop.value={layoutId:item.id,slot:index}
}
function dropSlot(event,item,index){
  event.preventDefault();event.stopPropagation()
  if(!editing.value||busy.value||!drag.value){endDrag();return}
  const moving=drag.value.kind?total.value<20?createWidget(drag.value.kind,pagePrefix.value,panels.value):null:flatDraft.value.find(widget=>widget.id===drag.value.id)
  if(moving){
    const next=placeInSlot(draft.value,moving,item.id,index)
    if(next){draft.value=next;selected.value=moving.id;error.value=''}
    else error.value=translateUi('请选择空列放置新组件；容器不能放入另一个容器。')
  }
  endDrag()
}
function previewDrop(event,item){
  if(!drag.value||!editing.value||busy.value)return
  event.preventDefault();event.stopPropagation()
  const bounds=event.currentTarget.getBoundingClientRect(),x=(event.clientX-bounds.left)/bounds.width,y=(event.clientY-bounds.top)/bounds.height
  drop.value={id:item.id,position:y<0.24?'above':y>0.76?'below':x<0.5?'before':'after'}
}
function dropWidget(event,item){
  event.preventDefault();event.stopPropagation()
  if(!editing.value||busy.value||!drag.value){endDrag();return}
  const moving=drag.value,position=item&&drop.value?.id===item.id?drop.value.position:'below'
  if(moving.kind)addKind(moving.kind,item?.id,position)
  else{
    const source=flatDraft.value.find(widget=>widget.id===moving.id)
    if(source&&source.id!==item?.id){
      const roots=draft.value.some(widget=>widget.id===source.id)?draft.value:detachWidget(draft.value,source.id)
      const next=item?placeWidget(roots,source,item.id,position):[...detachWidget(roots,source.id),{...source,start_row:true}]
      if(next){draft.value=next;error.value=''}
      else error.value=translateUi('同一行最多放置四个组件，请拖到上下边缘换行。')
    }
  }
  endDrag()
}
function validateDraft(){
  for(const item of flatDraft.value){
    let message=''
    if(!item.title?.trim())message='请填写组件名称'
    else if(!Number.isInteger(item.height)||item.height<80||item.height>1200)message='组件最小高度须在 80 至 1200 像素之间'
    else if(item.kind==='metric'){
      if(!item.table_id)message='请选择来源表单'
      else if(item.chart==='details'){
        if(!item.columns_data?.length)message='请选择明细显示字段'
      }
      else if(item.query.metrics.every(metric=>metric.hidden))message='至少展示一个指标'
      else if(item.query.group_by.length>(item.query.related_group?2:3))message=item.query.related_group?'关联维度启用时，本表分组最多两个':'分组维度最多三个'
      else if(item.query.related_group&&!item.query.related_group.field)message='请选择关联表分组字段'
      else if(item.chart==='metric'&&(item.query.group_by.length||item.query.related_group))message='指标卡请清除分组，或切换为图表展示。'
      else{
        const names=new Set()
        for(const metric of item.query.metrics){
          if(!/^[\p{L}][\p{L}\p{N}_]*$/u.test(metric.name)||names.has(metric.name)||item.query.group_by.includes(metric.name)||item.query.related_group?.name===metric.name){message='指标标识无效或重复';break}
          if(!['count','calculate'].includes(metric.op)&&!metric.field){message='请选择指标字段';break}
          if(metric.op==='calculate'&&(!names.has(metric.left)||!names.has(metric.right))){message='请先选择计算指标的左右两项';break}
          names.add(metric.name)
        }
      }
    }
    if(message){selected.value=item.id;error.value=`${item.title||translateUi('组件名称')}：${translateUi(message)}`;return false}
  }
  return true
}
function save(){
  if(!editing.value||!validateDraft())return
  const submitted=draftState.value
  const widgets=mergePageWidgets(board.value.widgets,JSON.parse(submitted),pagePrefix.value)
  run(async current=>{
    await postJson(url(),{revision:board.value.revision,widgets},{method:'PUT'})
    if(current===generation){snapshot.value=submitted;await reloadSaved()}
  })
}
const resultsById=computed(()=>new Map(board.value.results.map(result=>[result.id,result])))
const resultFor=item=>resultsById.value.get(item.id)
function querySignature(item){
 const query=item.query?{...item.query,group_by:item.query.group_by||[]}:null
 return JSON.stringify([item.table_id,item.chart==='details',item.periods,item.columns_data,item.display,query])
}
const savedSignatures=computed(()=>new Map(savedWidgets.value.map(item=>[item.id,querySignature(item)])))
const draftSignatures=computed(()=>new Map(flatDraft.value.map(item=>[item.id,querySignature(item)])))
function pending(item){return !savedSignatures.value.has(item.id)||savedSignatures.value.get(item.id)!==draftSignatures.value.get(item.id)}
function step(item,group={}){
 const dimensions=item.query.group_by
 if(Object.keys(group).length===dimensions.length)return drill(item,group,1,true)
 run(async current=>{
  const data=await postJson(url('drill/'),{...runtime(),widget_id:item.id,group,step:true},{readOnly:true})
  if(current===generation)detail.value={item,row:group,data}
 })
}
function drill(item,row,page=1,force=false){
  const data=resultFor(item)?.result
  if(data?.otherIndex!=null&&data.groups[data.otherIndex]===row)return
  if(pending(item)||busy.value)return
  if(!force&&item.link&&!dirty.value){
    const binding=item.bindings.find(b=>b.name===item.link)
    if(binding){updateResults(applied.value,{id:item.id,name:item.link,value:row[binding.field],row});return}
  }
  run(async current=>{
    const dimensions=[...(item.query.related_group?[item.query.related_group.name]:[]),...(item.query.group_by||[])]
    const group=Object.fromEntries(dimensions.map(key=>[key,row[key]]))
    const data=await postJson(url('drill/'),{...runtime(),widget_id:item.id,group,page},{readOnly:true})
    if(current===generation)detail.value={item,row,data}
  })
}
function history(){run(async current=>{const data=await requestJson(url('history/'));if(current===generation)versions.value=data.versions})}
async function restore(version){
  if(!await discard()||!window.confirm(translateUi('恢复此版本？当前配置会保留到历史中。')))return
  run(async current=>{await postJson(url('history/'),{revision:board.value.revision,audit_id:version.id});if(current===generation){versions.value=null;await reloadSaved()}})
}
async function enterFullscreen(item=null){
  fullWidget.value=item?.id||null;full.value=true
  if(!document.fullscreenElement&&document.documentElement.requestFullscreen){
    try{await document.documentElement.requestFullscreen();ownsFullscreen=true}catch{/* Fixed layout also supports browsers without fullscreen permission. */}
  }
}
function exitFullscreen(){full.value=false;fullWidget.value=null;if(ownsFullscreen&&document.fullscreenElement)document.exitFullscreen().catch(()=>{});ownsFullscreen=false}
function fullscreenChanged(){if(!document.fullscreenElement){full.value=false;fullWidget.value=null;ownsFullscreen=false}}
function keydown(event){
 if(editing.value&&(event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='z'&&!event.target.closest('input,textarea,[contenteditable=true]')){
  event.preventDefault()
  if(event.shiftKey)travel(redo.value,undo.value)
  else travel(undo.value,redo.value)
 }
 if(event.key==='Escape'&&full.value)exitFullscreen()}
function beforeUnload(event){if(dirty.value){event.preventDefault();event.returnValue=''}}
onMounted(()=>{document.addEventListener('fullscreenchange',fullscreenChanged);document.addEventListener('keydown',keydown);window.addEventListener('beforeunload',beforeUnload)})
onBeforeUnmount(()=>{generation++;exitFullscreen();document.removeEventListener('fullscreenchange',fullscreenChanged);document.removeEventListener('keydown',keydown);window.removeEventListener('beforeunload',beforeUnload)})
onBeforeRouteLeave(()=>props.designOnly ? true : discard())
onBeforeRouteUpdate((to,from)=>props.designOnly ? true : to.params.appId!==from.params.appId||to.params.mode!==from.params.mode||to.query.page!==from.query.page?discard():true)
watch([selectedProjectId,()=>props.pageId],()=>{clearRuntime();selected.value=null;detail.value=null;versions.value=null;board.value={widgets:[],results:[],revision:0};permissions.value=[];tables.value=[];draft.value=[];snapshot.value='[]';load()},{immediate:true})
</script>
<template>
  <div class="board-workspace" :class="{'board-designer':designOnly,'has-properties':showProperties,'is-fullscreen':full,'single-fullscreen':fullWidget}">
    <aside v-if="designOnly&&!full" class="board-palette">
      <h3>{{ $label('组件库') }}</h3>
      <p class="palette-quota">{{ $label('应用组件 {count}/20',{count:total}) }}</p>
      <section v-for="group in palette" :key="group.name"><h4>{{group.plugin?$label('业务组件 · {plugin}',{plugin:group.plugin}):$label(group.name)}}</h4><div class="palette-items"><button v-for="kind in group.items" :key="kind.id" type="button" draggable="true" :disabled="busy||!editing||total>=20" @dragstart="startDrag($event,null,kind.id)" @dragend="endDrag" @click="addKind(kind.id)"><v-icon :icon="kind.icon" size="23"/><span>{{$label(kind.name)}}</span></button></div></section>
    </aside>
    <section class="board-canvas" @click.self="selected=null" @dragover.prevent @drop="dropWidget($event)">
      <div class="board-tools">
        <div class="board-status"><span v-if="designOnly">{{ $label('看板画布') }}</span><v-chip v-if="dirty" size="x-small" color="warning">{{ $label('未保存') }}</v-chip></div>
        <template v-if="editing&&!full">
          <v-btn icon="mdi-undo" size="small" variant="text" :disabled="busy||!undo.length" :aria-label="$label('撤销')" v-tooltip:bottom="$label('撤销')" @click="travel(undo,redo)"/>
          <v-btn icon="mdi-redo" size="small" variant="text" :disabled="busy||!redo.length" :aria-label="$label('重做')" v-tooltip:bottom="$label('重做')" @click="travel(redo,undo)"/>
        </template>
        <v-btn size="small" variant="text" prepend-icon="mdi-refresh"  :disabled="busy" @click="refresh">{{ $label('刷新') }}</v-btn>
        <v-btn v-if="!editing" :disabled="busy" size="small" variant="text" @click="snapshotImage">{{ $label('导出当前页图片') }}</v-btn>
        <v-menu v-if="savedWidgets.some(w=>!w.kind||w.kind==='metric')">
          <template #activator="{props:menu}"><v-btn v-bind="menu" size="small" variant="text" prepend-icon="mdi-download-outline" :disabled="dirty||busy">{{ $label('导出看板数据') }}</v-btn></template>
          <v-list><v-list-item v-for="widget in savedWidgets.filter(w=>!w.kind||w.kind==='metric')" :key="widget.id" :title="widget.title" @click="exportBoard(widget)"/></v-list>
        </v-menu>
        <v-btn v-if="canEdit&&!full"  size="small" variant="text" prepend-icon="mdi-history" :disabled="busy" @click="history">{{ $label('版本历史') }}</v-btn>
        <v-btn size="small" variant="text" :prepend-icon="full?'mdi-fullscreen-exit':'mdi-fullscreen'" @click="full?exitFullscreen():enterFullscreen()">{{ $label(full?'退出全屏':'全屏') }}</v-btn>
        <v-btn v-if="editing&&!full" color="primary" size="small" :loading="busy" :disabled="!dirty" @click="save">{{ $label('保存看板') }}</v-btn>
      </div>
      <v-alert v-if="exportMessage" type="success" closable @click:close="exportMessage=''">{{exportMessage}}</v-alert>
      <div v-if="controls.length"  class="board-filters">
        <div v-for="control in controls" :key="control.name"><FieldValue v-model="inputs[control.name]" :table="control.table" :field="control.field" :label="control.name" :disabled="busy||dirty"/></div>
        <v-btn size="small" :disabled="busy||dirty" @click="updateResults(inputs)">{{ $label('应用筛选') }}</v-btn>
        <v-btn size="small" variant="text" :disabled="busy||dirty" @click="inputs={};updateResults({})">{{ $label('重置') }}</v-btn>
      </div>
      <div v-if="link" class="mb-3">
        <v-chip closable :disabled="busy||dirty" @click:close="updateResults(applied)">{{ link.name }} · {{link.value??$label('空值')}}</v-chip>
        <v-btn size="small" variant="text" :disabled="busy||dirty" @click="drill(savedWidgets.find(w=>w.id===link.id),link.row,1,true)">{{ $label('查看记录') }}</v-btn>
      </div>
      <v-progress-linear v-if="busy"  indeterminate class="mb-3"/>
      <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{$label(error)}}</v-alert>
      <div v-if="!draft.length&&!busy&&!error" class="board-empty" @click="selected=null"><v-icon icon="mdi-view-dashboard-outline" size="64"/><strong>{{ $label('暂无图表或组件') }}</strong><p>{{ $label(designOnly?'从左侧拖入组件，然后在右侧配置属性':'请在应用设计中添加看板组件') }}</p></div>
      <div ref="capture" class="board-grid" @click.self="selected=null">
        <BoardWidget v-for="item in visibleWidgets" :key="item.id" :item="item" :result-for="resultFor" :is-pending="pending" :panels="panels" :tables="tables" :project-id="selectedProjectId" :busy="busy" :editing="editing" :full="full" :full-widget="fullWidget" :selected="selected" :drag="drag" :drop="drop" :refresh-key="refreshKey" :remaining="20-total" @select="selected=$event" @copy="duplicate" @remove="remove" @fullscreen="enterFullscreen" @drag-start="startDrag" @drag-end="endDrag" @drag-over="previewDrop" @drop-widget="dropWidget" @slot-over="previewSlot" @drop-slot="dropSlot" @drill="drill" @page="changePage" @rename="renameWidget" @resize="resizeWidget" @columns="changeColumns"/>
      </div>
    </section>
    <aside v-if="showProperties" class="board-properties"><div class="properties-heading"><h3>{{ $label('组件属性') }}</h3><span v-if="editor" class="text-caption text-medium-emphasis">{{ $label('修改后保存看板') }}</span></div><WidgetProperties v-if="editor" :key="editor.id" :item="editor" :sources="flattenWidgets(board.widgets)" :tables="tables" :panels="panels" :project-id="selectedProjectId" :disabled="busy||!editing" :nested="nestedEditor"/><div v-else class="properties-empty"><v-icon icon="mdi-cursor-default-click-outline" size="32"/><p>{{ $label('选择画布中的组件配置属性') }}</p></div></aside>
    <v-dialog :model-value="!!detail" max-width="1000" scrollable @update:model-value="!$event&&(detail=null)"><v-card v-if="detail" :title="$label('{p0} · 明细',{p0:detail.item.title})"><v-card-text><v-alert v-if="dialogError" type="error" role="alert" variant="tonal" class="mb-3">{{dialogError}}</v-alert>
      <div v-if="!detail.item.query.related_group&&detail.item.query.group_by.length>1" class="mb-2">
       <v-btn size="small" @click="step(detail.item)">{{ $label('逐层钻取') }}</v-btn>
       <v-btn v-for="(key,i) in detail.item.query.group_by.filter(k=>Object.hasOwn(detail.row,k))" :key="key" variant="text" @click="step(detail.item,Object.fromEntries(detail.item.query.group_by.slice(0,i+1).map(k=>[k,detail.row[k]])))">{{detail.row[key]??'—'}}</v-btn>
      </div>
      <v-table v-if="detail.data.groups"><thead><tr><th>{{detail.data.table.fields.find(f=>f.key===detail.data.group_by[0])?.label}}</th><th v-for="m in detail.data.metrics.filter(m=>!m.hidden)" :key="m.name">{{m.name}}</th></tr></thead>
       <tbody><tr v-for="(row,i) in detail.data.groups" :key="i"><td><v-btn variant="text" @click="step(detail.item,{...detail.row,[detail.data.group_by[0]]:row[detail.data.group_by[0]]})">{{row[detail.data.group_by[0]]??'—'}}</v-btn></td><td v-for="m in detail.data.metrics.filter(m=>!m.hidden)" :key="m.name">{{row[m.name]??'—'}}</td></tr></tbody>
      </v-table>
      <v-table v-else><thead><tr><th v-for="field in detail.data.table.fields"  :key="field.key">{{field.label}}</th></tr></thead><tbody><tr v-for="row in detail.data.rows" :key="row.id"><td v-for="field in detail.data.table.fields" :key="field.key">{{row.values[field.key]??'—'}}</td></tr></tbody></v-table><v-pagination v-if="detail.data.rows" :model-value="detail.data.page"  :length="detail.data.totalPages" :disabled="busy" @update:model-value="page=>drill(detail.item,detail.row,page,true)"/></v-card-text><v-card-actions><v-spacer/><v-btn @click="detail=null">{{ $label('关闭') }}</v-btn></v-card-actions></v-card></v-dialog>
    <v-dialog :model-value="!!versions" max-width="720" scrollable @update:model-value="!$event&&(versions=null)"><v-card :title="$label('看板版本')"><v-card-text><v-alert v-if="dialogError" type="error" role="alert" variant="tonal" class="mb-3">{{dialogError}}</v-alert><v-list><v-list-item v-for="version in versions" :key="version.id" :title="$label('版本 {p0}',{p0:version.current.revision})" :subtitle="`${version.actor__username} · ${new Date(version.created_at).toLocaleString(uiLocale)}`"><template #append><v-btn v-if="permissions.includes('dashboard.restore')" :disabled="busy" @click="restore(version)">{{ $label('恢复') }}</v-btn></template></v-list-item></v-list></v-card-text><v-card-actions><v-spacer/><v-btn @click="versions=null">{{ $label('关闭') }}</v-btn></v-card-actions></v-card></v-dialog>
  </div>
</template>
<style scoped>
.board-filters{display:flex;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:16px}.board-filters>div{min-width:155px;flex:1 0 155px;max-width:280px}
.board-workspace{min-width:0;background:var(--panel)}.board-designer{height:100%;min-height:0;display:grid;grid-template-columns:190px minmax(0,1fr);border:1px solid var(--line);border-radius:6px;overflow:hidden}.board-designer.has-properties{grid-template-columns:190px minmax(0,1fr) 310px}.board-palette{padding:18px 12px;border-right:1px solid var(--line);overflow:auto}.board-palette h3,.properties-heading h3{font-size:14px}.palette-quota{font-size:11px;line-height:1.7;color:var(--muted);margin-top:8px}.palette-quota{margin-bottom:18px}.board-palette section{margin:0 0 20px}.board-palette h4{font-size:12px;font-weight:500;color:var(--muted);margin-bottom:8px}.palette-items{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}.palette-items button{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:7px;padding:12px 4px;border:1px solid var(--line);border-radius:6px;font-size:12px;cursor:grab}.palette-items button:hover{background:var(--panel-soft);color:rgb(var(--v-theme-primary))}.palette-items button:disabled{opacity:.45;cursor:default}.board-canvas{padding:18px;min-width:0;overflow:auto;background:var(--panel-soft)}.board-tools{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:16px}.board-status{margin-right:auto;display:flex;align-items:center;gap:8px;font-size:13px}.board-grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:16px;align-items:stretch}.board-properties{padding:18px;overflow:auto;border-left:1px solid var(--line);min-width:0}.properties-heading{margin-bottom:20px;display:flex;flex-direction:column;gap:5px}.properties-empty,.board-empty{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;color:var(--muted);font-size:13px;text-align:center;min-height:160px}.board-empty{min-height:320px}.board-empty strong{font-size:16px;font-weight:500}.is-fullscreen{position:fixed;inset:0;z-index:1100;height:100dvh;display:block;border:0;border-radius:0}.is-fullscreen .board-canvas{height:100%;padding:24px;overflow:auto}.single-fullscreen .board-grid{min-height:calc(100dvh - 95px)}.single-fullscreen .board-widget{grid-column:span 12!important;min-height:0!important;height:auto!important}.single-fullscreen :deep(.metric-chart),.single-fullscreen :deep(.analytics-chart){height:calc(100dvh - 240px);min-height:260px}.board-widget :deep(.v-table){overflow:auto}
@media(max-width:1200px){.board-designer{grid-template-columns:150px minmax(0,1fr)}.board-designer.has-properties{grid-template-columns:150px minmax(0,1fr) 280px}}@media(max-width:800px){.board-designer,.board-designer.has-properties{grid-template-columns:120px minmax(0,1fr)}.board-properties{grid-column:1/-1;max-height:45vh;border-top:1px solid var(--line)}.board-widget{grid-column:span 12!important}.palette-items{grid-template-columns:1fr}.board-designer{overflow:auto}.board-canvas{min-height:360px}}
</style>
