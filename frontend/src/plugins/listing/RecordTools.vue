<script setup>
import {computed,ref,watch} from 'vue'
import {requestJson,postJson} from '../../api/http'
import {selectedProjectId,selectedProjectParams} from '../../services/projectState'
import {displayFieldValue} from '../../platform/forms/fieldDisplay'
const props=defineProps({table:Object,row:Object,actorId:Number,heading:String,design:Boolean,disabled:Boolean})
const emit=defineEmits(['restore'])
const prefix=computed(()=>'/projects/'+selectedProjectId.value+'/forms/'+props.table.id+'/')
const comments=ref([]),text=ref(''),busy=ref(false),error=ref(''),more=ref(false),draft=ref(null),saved=ref(false)
const keys=ref([]),landscape=ref(false),heading=ref(''),withDetails=ref(true)
const editable=computed(()=>props.table.access!=='read'&&props.table.permissions?.includes('form.record.edit'))
const layoutKey=computed(()=>['cms.print',props.actorId,selectedProjectId.value,props.table.id,props.table.revision].join('.'))
const layoutSaved=ref(false)
function saveLayout(){
 try{
  localStorage.setItem(layoutKey.value,JSON.stringify({keys:keys.value,landscape:landscape.value,details:withDetails.value}))
  layoutSaved.value=true
 }catch{error.value='浏览器无法保存打印设置'}
}
let requestId
const uuid=()=>[4,2,2,2,6].map(n=>Array.from(crypto.getRandomValues(new Uint8Array(n)),v=>v.toString(16).padStart(2,'0')).join('')).join('-')
watch(text,()=>requestId=null)
async function load(action='read'){
 const uri=prefix.value+(props.design?'draft/':'rows/'+props.row.id+'/comments/')
 const key=prefix.value
 busy.value=true;error.value=''
 try{
  let result
  if(action==='save'){
   const {name,fields,layout,revision}=props.table
   result=await postJson(uri,{definition:{name,fields,layout},revision:draft.value?.revision||0,schema_revision:revision})
  }else if(action==='comment'){
   requestId||=uuid()
   result=await postJson(uri,{body:text.value,request_id:requestId,revision:props.row.revision})
  }else result=await requestJson(uri+(action==='more'?'?before='+comments.value.at(-1).id:''))
  if(prefix.value!==key)return
  if(props.design){draft.value=result.draft;saved.value=action==='save';return}
  if(action==='comment')text.value=''
  comments.value=action==='more'?[...comments.value,...result.items]:result.items
  more.value=result.items.length===50
 }catch(e){error.value=e.message}
 finally{busy.value=false}
}
watch(()=>[prefix.value,props.row?.id],()=>{
 draft.value=null;comments.value=[];text.value='';heading.value=props.heading||props.table.name
 keys.value=props.table.fields.map(f=>f.key)
 if(props.design)load()
 else if(props.actorId){
  try{
   const layout=JSON.parse(localStorage.getItem(layoutKey.value))
   if(layout&&Array.isArray(layout.keys)&&layout.keys.every(k=>keys.value.includes(k))){
    keys.value=layout.keys;landscape.value=layout.landscape;withDetails.value=layout.details
   }
  }catch{error.value='打印设置无法读取'}
 }
},{immediate:true})
function add(doc,parent,tag,value){
 const node=doc.createElement(tag)
 if(value!=null)node.textContent=value
 parent.append(node)
 return node
}
function cell(doc,parent,field,row){
 const value=row.directoryNames?.[field.key]||displayFieldValue(field,row)
 if(field.control==='listing.signature'&&Array.isArray(row.values[field.key])){
  const svg=doc.createElementNS('http://www.w3.org/2000/svg','svg')
  svg.setAttribute('viewBox','0 0 1000 1000');svg.setAttribute('preserveAspectRatio','none')
  for(const line of row.values[field.key]){
   const path=doc.createElementNS(svg.namespaceURI,'polyline')
   path.setAttribute('points',line.join(' '));path.setAttribute('stroke','black');path.setAttribute('stroke-width','6');path.setAttribute('fill','none');svg.append(path)
  }
  parent.append(svg)
 }else parent.textContent=value
}
async function print(){
 busy.value=true;error.value=''
 const key=prefix.value
 let frame
 try{
  const groups=[]
  for(const node of props.table.layout||[]){
   if(node.type!=='detail'||!withDetails.value)continue
   const params=selectedProjectParams({row_id:props.row.id,child_table_id:node.table_id,field:node.field})
   const data=await requestJson('/platform/data/tables/'+props.table.id+'/master-detail/?'+params)
   if(data.rows.length<data.total)throw Error('明细超过打印上限，请先导出')
   groups.push(data)
  }
  if(key!==prefix.value)return
  frame=document.createElement('iframe')
  frame.style.cssText='position:fixed;left:-200vw;width:960px;height:700px'
  document.body.append(frame)
  const doc=frame.contentDocument
  add(doc,doc.head,'style','@page{size:A4 '+(landscape.value?'landscape':'portrait')+';margin:14mm}body{font:12px sans-serif}table{border-collapse:collapse;width:100%;table-layout:fixed}th,td{border:1px solid #555;padding:7px;white-space:pre-wrap;overflow-wrap:anywhere}th{background:#eee}tr{break-inside:avoid}h2{break-before:page}svg{width:120px;height:60px}')
  add(doc,doc.body,'h1',heading.value)
  add(doc,doc.body,'p',props.table.name+' #'+props.row.id+' · v'+props.row.revision)
  const main=add(doc,doc.body,'table')
  for(const k of keys.value){
   const field=props.table.fields.find(f=>f.key===k)
   const tr=add(doc,main,'tr')
   add(doc,tr,'th',field.label)
   cell(doc,add(doc,tr,'td'),field,props.row)
  }
  for(const group of groups){
   add(doc,doc.body,'h2',group.table.name)
   const table=add(doc,doc.body,'table'),head=add(doc,add(doc,table,'thead'),'tr'),body=add(doc,table,'tbody')
   for(const field of group.table.fields)add(doc,head,'th',field.label)
   for(const row of group.rows){
    const tr=add(doc,body,'tr')
    for(const field of group.table.fields)cell(doc,add(doc,tr,'td'),field,row)
   }
  }
  frame.contentWindow.print()
 }catch(e){error.value=e.message}
 finally{busy.value=false;if(frame)setTimeout(()=>frame.remove(),30000)}
}
</script>
<template>
 <template v-if="design">
  <v-btn size="small" :disabled="disabled||busy" @click="load('save')">{{ $label('保存个人草稿') }}</v-btn>
  <v-btn v-if="draft" size="small" :disabled="disabled||busy||draft.schema_revision!==table.revision" @click="emit('restore',draft.definition)">{{ $label(draft.schema_revision===table.revision?'载入草稿':'草稿版本已过期') }}</v-btn>
  <small v-if="saved">{{ $label('已暂存') }}</small>
 </template>
 <template v-else>
  <details class="my-4">
   <summary>{{ $label('单据打印') }}</summary>
   <v-text-field v-model="heading" :label="$label('单据标题')"/>
   <v-select v-model="keys" multiple chips :items="table.fields" item-title="label" item-value="key" :label="$label('打印字段')"/>
   <v-checkbox v-model="landscape" hide-details :label="$label('横向打印')"/>
   <v-checkbox v-model="withDetails" hide-details :label="$label('包含内嵌明细')"/>
   <v-btn v-if="actorId" variant="text" :disabled="busy||!keys.length" @click="saveLayout">{{$label('保存个人打印模板')}}</v-btn>
   <span v-if="layoutSaved">{{$label('已暂存')}}</span>
   <v-btn :disabled="busy||!keys.length"  @click="print">{{ $label('打印') }}</v-btn>
  </details>
  <details @toggle="$event.target.open&&load()">
   <summary>{{ $label('记录评论') }}</summary>
   <template v-if="editable">
    <v-textarea v-model="text" rows="2" maxlength="2000" :disabled="busy" :label="$label('评论内容')"/>
    <v-btn :disabled="busy||!text.trim()" @click="load('comment')">{{ $label('发表评论') }}</v-btn>
   </template>
   <article v-for="item in comments" :key="item.id" class="py-2">
    <strong>{{item.actor__username}}</strong> · {{new Date(item.created_at).toLocaleString()}}
    <p style="white-space:pre-wrap;overflow-wrap:anywhere">{{item.body}}</p>
   </article>
   <v-btn v-if="more" :disabled="busy" @click="load('more')">{{ $label('加载更多') }}</v-btn>
  </details>
 </template>
 <span v-if="error" class="text-error">{{error}}</span>
</template>
