<script setup>
import {computed} from 'vue'
import {recordTitle,displayFieldValue} from '../../platform/forms/fieldDisplay'
import FieldDisplay from '../../platform/forms/FieldDisplay.vue'
const props=defineProps({rows:Array,table:Object,fields:Array,titleField:String,mode:String,options:Object})
defineEmits(['open'])
const day=v=>v?.length>10?new Date(Date.parse(v)+28800000).toISOString().slice(0,10):v||'—'
const columns=computed(()=>{
 const field=props.table.fields.find(f=>f.key===(props.options.group||props.options.start))
 const result=new Map()
 for(const row of props.rows){
  const key=props.mode==='cards'?'':props.mode==='timeline'?day(row.values[field.key]):displayFieldValue(field,row)
  if(!result.has(key))result.set(key,[])
  result.get(key).push(row)
 }
 return props.mode==='timeline'?[...result].sort(([a],[b])=>a.localeCompare(b)):[...result]
})
</script>
<template>

 <div :class="mode">
  <section v-for="[name,items] in columns" :key="name">
   <h4 v-if="name">{{name}} · {{items.length}}</h4>
   <div class="cards-grid">
    <article v-for="row in items" :key="row.id">
     <v-btn size="small" variant="text" color="primary" @click="$emit('open',row)">{{recordTitle(table,row,titleField)}} #{{row.id}}</v-btn>
     <div v-for="field in fields" :key="field.key" class="card-value"><span>{{field.label}}</span><FieldDisplay :field="field" :row="row"/></div>
    </article>
   </div>
  </section>
 </div>
 <p v-if="!rows.length">{{$label('暂无数据')}}</p>
</template>
<style scoped>
.kanban{display:flex;gap:16px;overflow:auto}.kanban section{flex:0 0 280px;min-width:0}
.timeline section{border-left:3px solid rgb(var(--v-theme-primary));padding:0 0 16px 16px}
.cards-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(270px,100%),1fr));gap:12px;margin-top:8px}
article{min-width:0;padding:12px;background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:auto}
.card-value{display:grid;grid-template-columns:32% 1fr;gap:8px;padding:5px;font-size:13px}.card-value>span:first-child{color:var(--muted);overflow-wrap:anywhere}
</style>
