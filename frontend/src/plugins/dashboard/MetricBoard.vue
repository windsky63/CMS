<script setup>
import {computed,ref,watch} from 'vue'
import MetricChart from './MetricChart.vue'
import { VDialog } from 'vuetify/components'
const props=defineProps({designOnly:Boolean,pageId:String})
const dragging=ref(null)
function editWidget(item){const metric=item.query.metrics[0];editor.value={id:item.id,title:item.title,table_id:item.table_id,chart:item.chart,op:metric.op,field:metric.field,group:item.query.group_by?.[0],filterField:item.query.filter?.field,filterValue:item.query.filter?.value,relatedSource:item.query.related_group?.source,relatedField:item.query.related_group?.field}}
function dropWidget(event,index){event.preventDefault();const kind=event.dataTransfer.getData('application/erp-widget');if(kind){add();editor.value.chart=kind;return}if(dragging.value===null)return;const widgets=[...board.value.widgets];const moving=pageWidgets.value[dragging.value];const target=pageWidgets.value[index];const from=widgets.indexOf(moving);if(from<0)return;widgets.splice(from,1);widgets.splice(target?widgets.indexOf(target):widgets.length,0,moving);dragging.value=null;run(async current=>{await postJson(url(),{revision:board.value.revision,widgets},{method:'PUT'});if(current===generation)await load()})}

import {requestJson,postJson} from '../../api/http'
import {fetchBusinessTables} from '../../api/businessTables'
import {selectedProjectId} from '../../services/projectState'
const pagePrefix=computed(()=>props.pageId?'p'+props.pageId.replaceAll('-','_')+'__':'')
const pageWidgets=computed(()=>props.pageId?board.value.widgets.filter(item=>item.id.startsWith(pagePrefix.value)):board.value.widgets)
const board=ref({widgets:[],results:[],revision:0}),tables=ref([]),permissions=ref([]),busy=ref(false),error=ref(''),editor=ref(null),detail=ref(null),versions=ref(null)
let generation=0
const url=(suffix='')=>`/projects/${selectedProjectId.value}/data-dashboard/board/${suffix}`
const canEdit=computed(()=>permissions.value.includes('dashboard.edit'))
const source=computed(()=>tables.value.find(item=>item.id===editor.value?.table_id))
const options=computed(()=>source.value?.fields.filter(field=>!['json','attachment'].includes(field.type))||[])
const numeric=computed(()=>options.value.filter(field=>['number','integer','money'].includes(field.type)))
const relationSources=computed(()=>source.value?.fields.filter(field=>field.reference?.table?.startsWith('custom:'))||[])
const relationFields=computed(()=>{const sourceField=relationSources.value.find(field=>field.key===editor.value?.relatedSource);const target=tables.value.find(table=>`custom:${table.id}`===sourceField?.reference?.table);return target?.fields.filter(field=>!['json','attachment'].includes(field.type))||[]})
async function load(){const current=++generation;if(!selectedProjectId.value){board.value={widgets:[],results:[],revision:0};return}busy.value=true;error.value='';try{
  const [data,me]=await Promise.all([requestJson(url()),requestJson(`/accounts/me/?project_id=${selectedProjectId.value}`)])
  if(current!==generation)return;board.value=data;permissions.value=me.permissions||[]
  if(canEdit.value){const catalog=await fetchBusinessTables();if(current===generation)tables.value=catalog.tables}
}catch(cause){if(current===generation)error.value=cause.message}finally{if(current===generation)busy.value=false}}
async function run(operation){const current=generation;busy.value=true;error.value='';try{await operation(current)}catch(cause){if(current===generation)error.value=cause.message}finally{busy.value=false}}
function add(){editor.value={id:`${pagePrefix.value}metric_${Date.now()}`,title:'',table_id:tables.value[0]?.id,op:'count',field:null,group:null,filterField:null,filterValue:'',chart:'table'}}
function save(){run(async current=>{
 const item=editor.value;const spec={metrics:[{name:'value',op:item.op,...(item.op==='count'?{}:{field:item.field})}],group_by:item.group?[item.group]:[]}
 if(item.relatedSource)spec.related_group={source:item.relatedSource,field:item.relatedField,name:'related_dimension'}
 if(item.filterField){const field=source.value.fields.find(field=>field.key===item.filterField);spec.filter={field:item.filterField,op:'eq',value:field.type==='boolean'?item.filterValue==='true':item.filterValue}}
 await postJson(url(),{revision:board.value.revision,widgets:board.value.widgets.some(widget=>widget.id===item.id)?board.value.widgets.map(widget=>widget.id===item.id?{id:item.id,title:item.title,table_id:item.table_id,chart:item.chart,query:spec}:widget):[...board.value.widgets,{id:item.id,title:item.title,table_id:item.table_id,chart:item.chart,query:spec}]},{method:'PUT'})
 if(current===generation){editor.value=null;await load()}
})}
function remove(item){if(!window.confirm(`删除组件“${item.title}”？历史版本会保留。`))return;run(async current=>{await postJson(url(),{revision:board.value.revision,widgets:board.value.widgets.filter(widget=>widget.id!==item.id)},{method:'PUT'});if(current===generation)await load()})}
const groups=item=>board.value.results.find(result=>result.id===item.id)?.result.groups||[]
const dimensions=item=>[...(item.query.related_group?[item.query.related_group.name]:[]),...(item.query.group_by||[])]
const keys=item=>[...dimensions(item),...item.query.metrics.map(metric=>metric.name)]
const label=(item,key)=>key===item.query.related_group?.name?'关联维度':item.query.metrics.some(metric=>metric.name===key)?'指标值':tables.value.find(table=>table.id===item.table_id)?.fields.find(field=>field.key===key)?.label||key
function drill(item,row,page=1){run(async current=>{const group=Object.fromEntries(dimensions(item).map(key=>[key,row[key]]));const data=await postJson(url('drill/'),{widget_id:item.id,group,page});if(current===generation)detail.value={item,row,data}})}
function history(){run(async current=>{const data=await requestJson(url('history/'));if(current===generation)versions.value=data.versions})}
function restore(version){if(!window.confirm('恢复此版本？当前配置会保留到历史中。'))return;run(async current=>{await postJson(url('history/'),{revision:board.value.revision,audit_id:version.id});if(current===generation){versions.value=null;await load()}})}
watch(selectedProjectId,()=>{editor.value=null;detail.value=null;versions.value=null;load()},{immediate:true})
</script>
<template>
 <div :class="{'board-designer':designOnly}">
 <aside v-if="designOnly" class="board-palette"><h3>图表</h3><button v-for="kind in [{id:'bar',name:'分析图表',icon:'mdi-chart-bar'},{id:'line',name:'折线图',icon:'mdi-chart-line'},{id:'pie',name:'饼图',icon:'mdi-chart-pie'},{id:'table',name:'明细表',icon:'mdi-table'}]" :key="kind.id" draggable="true" :disabled="busy||!canEdit" @dragstart="$event.dataTransfer.setData('application/erp-widget',kind.id)" @click="add();editor.chart=kind.id"><v-icon :icon="kind.icon"/>{{kind.name}}</button><p>拖入画布配置来源表单、统计方式、分组和筛选。</p></aside>
 <v-card class="module-panel board-canvas" elevation="0" :loading="busy" @dragover.prevent @drop="dropWidget($event,board.widgets.length)"><div class="section-head"><h2>业务指标</h2><div><v-btn variant="text" :disabled="busy" @click="load">刷新指标</v-btn><v-btn v-if="canEdit" variant="text" :disabled="busy" @click="history">版本历史</v-btn><v-btn v-if="canEdit" color="primary" :disabled="busy||board.widgets.length>=20" @click="add">添加指标</v-btn></div></div>
 <v-alert v-if="error" type="error" variant="tonal" class="mb-3">{{error}}</v-alert>
 <p v-if="!pageWidgets.length" class="text-medium-emphasis py-4">暂无已配置指标。</p>
 <v-card v-for="(item,index) in pageWidgets" :key="item.id" variant="outlined" class="pa-4 mb-4 board-widget" :draggable="designOnly&&canEdit&&!busy" @dragstart="dragging=index" @dragend="dragging=null" @dragover.prevent @drop.stop="dropWidget($event,index)"><div class="d-flex align-center"><h3>{{item.title}}</h3><v-spacer/><v-btn v-if="canEdit" icon="mdi-pencil-outline" size="small" variant="text" aria-label="配置组件" :disabled="busy" @click="editWidget(item)"/><v-btn v-if="canEdit" size="small" variant="text" color="error" :disabled="busy" @click="remove(item)">删除</v-btn></div>
 <MetricChart v-if="item.chart!=='table'" :kind="item.chart" :rows="groups(item)" :dimensions="dimensions(item)" :metrics="item.query.metrics"/><v-table v-else density="compact"><thead><tr><th v-for="key in keys(item)" :key="key">{{label(item,key)}}</th><th>明细</th></tr></thead><tbody><tr v-for="(row,index) in groups(item)" :key="index"><td v-for="key in keys(item)" :key="key">{{row[key]??'空值'}}<div v-if="item.chart==='bar' && key===item.query.metrics[0].name" class="metric-bar" :style="{width:`${Math.max(1,Math.abs(Number(row[key]||0))/Math.max(1,...groups(item).map(row=>Math.abs(Number(row[key]||0))))*100)}%`}"/></td><td><v-btn size="small" variant="text" :disabled="busy" @click="drill(item,row)">查看记录</v-btn></td></tr></tbody></v-table>
 </v-card></v-card>
 <component :is="designOnly?'aside':VDialog" class="board-properties" :model-value="!!editor" max-width="640" :persistent="busy" @update:model-value="!$event&&(editor=null)"><p v-if="designOnly&&!editor" class="pa-5">选择图表以配置组件属性</p><v-card v-if="editor" title="添加业务指标"><v-card-text><v-alert v-if="error" type="error">{{error}}</v-alert><v-text-field v-model="editor.title" label="指标名称"/><v-select v-model="editor.table_id" :items="tables" item-title="name" item-value="id" label="来源表单" @update:model-value="editor.field=null;editor.group=null;editor.filterField=null"/><v-select v-model="editor.op" :items="[{title:'记录数',value:'count'},{title:'求和',value:'sum'},{title:'平均',value:'avg'},{title:'最小',value:'min'},{title:'最大',value:'max'}]" label="统计方式"/><v-select v-if="editor.op!=='count'" v-model="editor.field" :items="numeric" item-title="label" item-value="key" label="数值字段"/><v-select v-model="editor.relatedSource" :items="relationSources" item-title="label" item-value="key" label="关联维度来源（可选）" clearable @update:model-value="editor.relatedField=null"/><v-select v-if="editor.relatedSource" v-model="editor.relatedField" :items="relationFields" item-title="label" item-value="key" label="关联表分组字段"/><v-select v-model="editor.group" :items="options" item-title="label" item-value="key" label="分组维度（可选）" clearable/><v-select v-model="editor.filterField" :items="options" item-title="label" item-value="key" label="等值筛选字段（可选）" clearable/><v-text-field v-if="editor.filterField" v-model="editor.filterValue" label="筛选值（布尔使用 true/false）"/><v-select v-model="editor.chart" :items="[{title:'数据表',value:'table'},{title:'条形对比',value:'bar'},{title:'折线图',value:'line'},{title:'饼图',value:'pie'}]" label="显示方式"/></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="editor=null">取消</v-btn><v-btn color="primary" :loading="busy" @click="save">保存指标</v-btn></v-card-actions></v-card></component>
 <v-dialog :model-value="!!detail" max-width="1000" scrollable @update:model-value="!$event&&(detail=null)"><v-card v-if="detail" :title="`${detail.item.title} · 明细`"><v-card-text><v-table><thead><tr><th v-for="field in detail.data.table.fields" :key="field.key">{{field.label}}</th></tr></thead><tbody><tr v-for="row in detail.data.rows" :key="row.id"><td v-for="field in detail.data.table.fields" :key="field.key">{{row.values[field.key]??'—'}}</td></tr></tbody></v-table><v-pagination :model-value="detail.data.page" :length="detail.data.totalPages" :disabled="busy" @update:model-value="page=>drill(detail.item,detail.row,page)"/></v-card-text><v-card-actions><v-spacer/><v-btn @click="detail=null">关闭</v-btn></v-card-actions></v-card></v-dialog>
 <v-dialog :model-value="!!versions" max-width="720" scrollable @update:model-value="!$event&&(versions=null)"><v-card title="看板版本"><v-card-text><v-list><v-list-item v-for="version in versions" :key="version.id" :title="`版本 ${version.current.revision}`" :subtitle="`${version.actor__username} · ${new Date(version.created_at).toLocaleString()}`"><template #append><v-btn v-if="permissions.includes('dashboard.restore')" :disabled="busy" @click="restore(version)">恢复</v-btn></template></v-list-item></v-list></v-card-text><v-card-actions><v-spacer/><v-btn @click="versions=null">关闭</v-btn></v-card-actions></v-card></v-dialog>
</div>
</template>
<style scoped>.metric-bar{height:6px;background:rgb(var(--v-theme-primary));border-radius:3px;margin-top:4px;min-width:2px}</style>

<style scoped>
.board-designer{height:100%;min-height:0;display:grid;grid-template-columns:200px minmax(0,1fr) 310px;border:1px solid var(--line);border-radius:6px;overflow:hidden;background:var(--panel)}
.board-palette{padding:20px 12px;border-right:1px solid var(--line);overflow:auto}.board-palette h3{font-size:14px;margin-bottom:18px}.board-palette button{display:flex;align-items:center;gap:12px;width:100%;padding:14px 10px;border-radius:6px;text-align:left}.board-palette button:hover{background:var(--panel-soft)}.board-palette p{font-size:12px;color:var(--muted);line-height:1.8;margin-top:24px}
.board-designer .board-canvas{margin:0;padding:18px;background:var(--panel-soft);overflow:auto;border-radius:0!important}.board-designer .board-widget{background:var(--panel);cursor:grab}.board-designer .board-properties{overflow:auto;border-left:1px solid var(--line)}.board-properties :deep(.v-card-title){font-size:16px}.board-properties :deep(.v-card-text){padding:18px}.board-designer .section-head{display:flex;flex-wrap:wrap;gap:10px}.board-designer .section-head h2{font-size:16px}.board-designer .board-canvas>p{min-height:220px;display:grid;place-items:center}
@media(max-width:1100px){.board-designer{grid-template-columns:140px minmax(0,1fr) 260px}}
</style>
