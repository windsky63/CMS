<script setup>
import { useConfirmation } from '../../platform/confirmation'
const confirmUnsaved = useConfirmation()
import {computed,inject,ref,watch,onMounted,onBeforeUnmount} from 'vue'
import {onBeforeRouteLeave,onBeforeRouteUpdate} from 'vue-router'
import {language as uiLocale,translateUi} from '../../i18n'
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
const board=ref({widgets:[],results:[],revision:0}),draft=ref([]),snapshot=ref('[]')
const tables=ref([]),permissions=ref([]),busy=ref(false),error=ref(''),selected=ref(null),detail=ref(null),versions=ref(null)
const refreshKey=ref(0)
const drag=ref(null),drop=ref(null),full=ref(false),fullWidget=ref(null)
const canEdit=computed(()=>permissions.value.includes('dashboard.edit'))
const editing=computed(()=>props.designOnly&&canEdit.value)
const dirty=computed(()=>JSON.stringify(draft.value)!==snapshot.value)
const flatDraft=computed(()=>flattenWidgets(draft.value))
const editor=computed(()=>flatDraft.value.find(item=>item.id===selected.value))
const showProperties=computed(()=>props.designOnly&&!full.value&&editor.value&&editor.value.kind!=='layout')
const nestedEditor=computed(()=>draft.value.some(item=>item.kind==='layout'&&item.children.some(child=>child?.id===selected.value)))
const total=computed(()=>flattenWidgets(mergePageWidgets(board.value.widgets,draft.value,pagePrefix.value)).length)
const visibleWidgets=computed(()=>fullWidget.value?flatDraft.value.filter(item=>item.id===fullWidget.value):draft.value)
const clone=value=>JSON.parse(JSON.stringify(value))
const url=(suffix='')=>`/projects/${selectedProjectId.value}/data-dashboard/board/${suffix}`
let generation=0,ownsFullscreen=false

function resetDraft(){
  function normalize(item){
    const copy={...item,kind:item.kind||'metric',width:item.width||12,height:item.height||360}
    if(copy.kind==='metric'){copy.chart||='table';copy.query.group_by||=[]}
    if(copy.kind==='layout')copy.children=copy.children.map(child=>child?normalize(child):null)
    return copy
  }
  draft.value=clone(board.value.widgets.filter(item=>!pagePrefix.value||item.id.startsWith(pagePrefix.value))).map(normalize)
  snapshot.value=JSON.stringify(draft.value)
  if(!flatDraft.value.some(item=>item.id===selected.value))selected.value=null
}
async function discard(){
  if(!dirty.value)return true
  if(!await confirmUnsaved())return false
  resetDraft();return true
}
defineExpose({discard})
async function load(refreshPanels=false){
  const current=++generation
  if(!selectedProjectId.value)return
  busy.value=true;error.value=''
  try{
    const [data,me]=await Promise.all([requestJson(url()),requestJson(`/accounts/me/?project_id=${selectedProjectId.value}`)])
    if(current!==generation)return
    board.value=data;permissions.value=me.permissions||[];if(!dirty.value)resetDraft();if(refreshPanels)refreshKey.value++
    if(canEdit.value){const catalog=await fetchBusinessTables();if(current===generation)tables.value=catalog.tables}
  }catch(cause){if(current===generation)error.value=cause.message}
  finally{if(current===generation)busy.value=false}
}
async function run(operation){
  if(busy.value)return
  const current=generation;busy.value=true;error.value=''
  try{await operation(current)}catch(cause){if(current===generation)error.value=cause.message}
  finally{if(current===generation)busy.value=false}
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
      else if(item.query.group_by.length>(item.query.related_group?2:3))message=item.query.related_group?'关联维度启用时，本表分组最多两个':'分组维度最多三个'
      else if(item.query.related_group&&!item.query.related_group.field)message='请选择关联表分组字段'
      else if(item.chart==='metric'&&(item.query.group_by.length||item.query.related_group))message='指标卡请清除分组，或切换为图表展示。'
      else{
        const names=new Set()
        for(const metric of item.query.metrics){
          if(!/^[\p{L}][\p{L}\p{N}_]*$/u.test(metric.name)||names.has(metric.name)||item.query.group_by.includes(metric.name)||item.query.related_group?.name===metric.name){message='指标标识无效或重复';break}
          if(metric.op!=='count'&&!metric.field){message='请选择指标字段';break}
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
  const submitted=JSON.stringify(draft.value)
  const widgets=mergePageWidgets(board.value.widgets,JSON.parse(submitted),pagePrefix.value)
  run(async current=>{
    await postJson(url(),{revision:board.value.revision,widgets},{method:'PUT'})
    if(current===generation){snapshot.value=submitted;await load()}
  })
}
const resultFor=item=>board.value.results.find(result=>result.id===item.id)
function pending(item){const saved=flattenWidgets(board.value.widgets).find(widget=>widget.id===item.id);return !saved||saved.table_id!==item.table_id||JSON.stringify(saved.query?{...saved.query,group_by:saved.query.group_by||[]}:null)!==JSON.stringify(item.query||null)}
function drill(item,row,page=1){
  if(pending(item)||busy.value)return
  run(async current=>{
    const dimensions=[...(item.query.related_group?[item.query.related_group.name]:[]),...(item.query.group_by||[])]
    const group=Object.fromEntries(dimensions.map(key=>[key,row[key]]))
    const data=await postJson(url('drill/'),{widget_id:item.id,group,page})
    if(current===generation)detail.value={item,row,data}
  })
}
function history(){run(async current=>{const data=await requestJson(url('history/'));if(current===generation)versions.value=data.versions})}
async function restore(version){
  if(!await discard()||!window.confirm(translateUi('恢复此版本？当前配置会保留到历史中。')))return
  run(async current=>{await postJson(url('history/'),{revision:board.value.revision,audit_id:version.id});if(current===generation){versions.value=null;await load()}})
}
async function enterFullscreen(item=null){
  fullWidget.value=item?.id||null;full.value=true
  if(!document.fullscreenElement&&document.documentElement.requestFullscreen){
    try{await document.documentElement.requestFullscreen();ownsFullscreen=true}catch{/* Fixed layout also supports browsers without fullscreen permission. */}
  }
}
function exitFullscreen(){full.value=false;fullWidget.value=null;if(ownsFullscreen&&document.fullscreenElement)document.exitFullscreen().catch(()=>{});ownsFullscreen=false}
function fullscreenChanged(){if(!document.fullscreenElement){full.value=false;fullWidget.value=null;ownsFullscreen=false}}
function keydown(event){if(event.key==='Escape'&&full.value)exitFullscreen()}
function beforeUnload(event){if(dirty.value){event.preventDefault();event.returnValue=''}}
onMounted(()=>{document.addEventListener('fullscreenchange',fullscreenChanged);document.addEventListener('keydown',keydown);window.addEventListener('beforeunload',beforeUnload)})
onBeforeUnmount(()=>{generation++;exitFullscreen();document.removeEventListener('fullscreenchange',fullscreenChanged);document.removeEventListener('keydown',keydown);window.removeEventListener('beforeunload',beforeUnload)})
onBeforeRouteLeave(()=>props.designOnly ? true : discard())
onBeforeRouteUpdate((to,from)=>props.designOnly ? true : to.params.appId!==from.params.appId||to.params.mode!==from.params.mode||to.query.page!==from.query.page?discard():true)
watch([selectedProjectId,()=>props.pageId],()=>{selected.value=null;detail.value=null;versions.value=null;board.value={widgets:[],results:[],revision:0};permissions.value=[];tables.value=[];draft.value=[];snapshot.value='[]';load()},{immediate:true})
</script>
<template>
  <div class="board-workspace" :class="{'board-designer':designOnly,'has-properties':showProperties,'is-fullscreen':full,'single-fullscreen':fullWidget}">
    <aside v-if="designOnly&&!full" class="board-palette">
      <h3>{{ $label('组件库') }}</h3>
      <p class="palette-quota">{{ $label('应用组件 {count}/20',{count:total}) }}</p>
      <section v-for="group in palette" :key="group.name"><h4>{{group.plugin?$label('业务组件 · {plugin}',{plugin:group.plugin}):$label(group.name)}}</h4><div class="palette-items"><button v-for="kind in group.items" :key="kind.id" type="button" draggable="true" :disabled="busy||!editing||total>=20" @dragstart="startDrag($event,null,kind.id)" @dragend="endDrag" @click="addKind(kind.id)"><v-icon :icon="kind.icon" size="23"/><span>{{$label(kind.name)}}</span></button></div></section>
    </aside>
    <section class="board-canvas" @dragover.prevent @drop="dropWidget($event)">
      <div class="board-tools">
        <div class="board-status"><span v-if="designOnly">{{ $label('看板画布') }}</span><v-chip v-if="dirty" size="x-small" color="warning">{{ $label('未保存') }}</v-chip></div>
        <v-btn size="small" variant="text" prepend-icon="mdi-refresh" :disabled="busy" @click="refresh">{{ $label('刷新') }}</v-btn>
        <v-btn v-if="canEdit&&!full" size="small" variant="text" prepend-icon="mdi-history" :disabled="busy" @click="history">{{ $label('版本历史') }}</v-btn>
        <v-btn size="small" variant="text" :prepend-icon="full?'mdi-fullscreen-exit':'mdi-fullscreen'" @click="full?exitFullscreen():enterFullscreen()">{{ $label(full?'退出全屏':'全屏') }}</v-btn>
        <v-btn v-if="editing&&!full" color="primary" size="small" :loading="busy" :disabled="!dirty" @click="save">{{ $label('保存看板') }}</v-btn>
      </div>
      <v-progress-linear v-if="busy" indeterminate class="mb-3"/>
      <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{$label(error)}}</v-alert>
      <div v-if="!draft.length&&!busy" class="board-empty"><v-icon icon="mdi-view-dashboard-outline" size="64"/><strong>{{ $label('暂无图表或组件') }}</strong><p>{{ $label(designOnly?'从左侧拖入组件，然后在右侧配置属性':'请在应用设计中添加看板组件') }}</p></div>
      <div class="board-grid">
        <BoardWidget v-for="item in visibleWidgets" :key="item.id" :item="item" :result-for="resultFor" :is-pending="pending" :panels="panels" :tables="tables" :project-id="selectedProjectId" :busy="busy" :editing="editing" :full="full" :full-widget="fullWidget" :selected="selected" :drag="drag" :drop="drop" :refresh-key="refreshKey" :remaining="20-total" @select="selected=$event" @copy="duplicate" @remove="remove" @fullscreen="enterFullscreen" @drag-start="startDrag" @drag-end="endDrag" @drag-over="previewDrop" @drop-widget="dropWidget" @slot-over="previewSlot" @drop-slot="dropSlot" @drill="drill" @rename="renameWidget" @resize="resizeWidget" @columns="changeColumns"/>
      </div>
    </section>
    <aside v-if="showProperties" class="board-properties"><div class="properties-heading"><h3>{{ $label('组件属性') }}</h3><span v-if="editor" class="text-caption text-medium-emphasis">{{ $label('修改后保存看板') }}</span></div><WidgetProperties v-if="editor" :key="editor.id" :item="editor" :tables="tables" :panels="panels" :project-id="selectedProjectId" :disabled="busy||!editing" :nested="nestedEditor"/><div v-else class="properties-empty"><v-icon icon="mdi-cursor-default-click-outline" size="32"/><p>{{ $label('选择画布中的组件配置属性') }}</p></div></aside>
    <v-dialog :model-value="!!detail" max-width="1000" scrollable @update:model-value="!$event&&(detail=null)"><v-card v-if="detail" :title="$label('{p0} · 明细',{p0:detail.item.title})"><v-card-text><v-table><thead><tr><th v-for="field in detail.data.table.fields" :key="field.key">{{field.label}}</th></tr></thead><tbody><tr v-for="row in detail.data.rows" :key="row.id"><td v-for="field in detail.data.table.fields" :key="field.key">{{row.values[field.key]??'—'}}</td></tr></tbody></v-table><v-pagination :model-value="detail.data.page" :length="detail.data.totalPages" :disabled="busy" @update:model-value="page=>drill(detail.item,detail.row,page)"/></v-card-text><v-card-actions><v-spacer/><v-btn @click="detail=null">{{ $label('关闭') }}</v-btn></v-card-actions></v-card></v-dialog>
    <v-dialog :model-value="!!versions" max-width="720" scrollable @update:model-value="!$event&&(versions=null)"><v-card :title="$label('看板版本')"><v-card-text><v-list><v-list-item v-for="version in versions" :key="version.id" :title="$label('版本 {p0}',{p0:version.current.revision})" :subtitle="`${version.actor__username} · ${new Date(version.created_at).toLocaleString(uiLocale)}`"><template #append><v-btn v-if="permissions.includes('dashboard.restore')" :disabled="busy" @click="restore(version)">{{ $label('恢复') }}</v-btn></template></v-list-item></v-list></v-card-text><v-card-actions><v-spacer/><v-btn @click="versions=null">{{ $label('关闭') }}</v-btn></v-card-actions></v-card></v-dialog>
  </div>
</template>
<style scoped>
.board-workspace{min-width:0;background:var(--panel)}.board-designer{height:100%;min-height:0;display:grid;grid-template-columns:190px minmax(0,1fr);border:1px solid var(--line);border-radius:6px;overflow:hidden}.board-designer.has-properties{grid-template-columns:190px minmax(0,1fr) 310px}.board-palette{padding:18px 12px;border-right:1px solid var(--line);overflow:auto}.board-palette h3,.properties-heading h3{font-size:14px}.palette-quota{font-size:11px;line-height:1.7;color:var(--muted);margin-top:8px}.palette-quota{margin-bottom:18px}.board-palette section{margin:0 0 20px}.board-palette h4{font-size:12px;font-weight:500;color:var(--muted);margin-bottom:8px}.palette-items{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}.palette-items button{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:7px;padding:12px 4px;border:1px solid var(--line);border-radius:6px;font-size:12px;cursor:grab}.palette-items button:hover{background:var(--panel-soft);color:rgb(var(--v-theme-primary))}.palette-items button:disabled{opacity:.45;cursor:default}.board-canvas{padding:18px;min-width:0;overflow:auto;background:var(--panel-soft)}.board-tools{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:16px}.board-status{margin-right:auto;display:flex;align-items:center;gap:8px;font-size:13px}.board-grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:16px;align-items:stretch}.board-properties{padding:18px;overflow:auto;border-left:1px solid var(--line);min-width:0}.properties-heading{margin-bottom:20px;display:flex;flex-direction:column;gap:5px}.properties-empty,.board-empty{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;color:var(--muted);font-size:13px;text-align:center;min-height:160px}.board-empty{min-height:320px}.board-empty strong{font-size:16px;font-weight:500}.is-fullscreen{position:fixed;inset:0;z-index:1100;height:100dvh;display:block;border:0;border-radius:0}.is-fullscreen .board-canvas{height:100%;padding:24px;overflow:auto}.single-fullscreen .board-grid{min-height:calc(100dvh - 95px)}.single-fullscreen .board-widget{grid-column:span 12!important;min-height:0!important;height:auto!important}.single-fullscreen :deep(.metric-chart),.single-fullscreen :deep(.analytics-chart){height:calc(100dvh - 240px);min-height:260px}.board-widget :deep(.v-table){overflow:auto}
@media(max-width:1200px){.board-designer{grid-template-columns:150px minmax(0,1fr)}.board-designer.has-properties{grid-template-columns:150px minmax(0,1fr) 280px}}@media(max-width:800px){.board-designer,.board-designer.has-properties{grid-template-columns:120px minmax(0,1fr)}.board-properties{grid-column:1/-1;max-height:45vh;border-top:1px solid var(--line)}.board-widget{grid-column:span 12!important}.palette-items{grid-template-columns:1fr}.board-designer{overflow:auto}.board-canvas{min-height:360px}}
</style>
