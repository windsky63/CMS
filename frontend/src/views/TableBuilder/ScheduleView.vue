<script setup>
import {ref,computed} from 'vue'
import {recordTitle} from '../../platform/forms/fieldDisplay'
const props=defineProps({mode:String,options:Object,rows:Array,table:Object,titleField:String})
defineEmits(['open'])
const start=computed(()=>props.options.start),end=computed(()=>props.options.end||props.options.start)
const date=value=>value?.length>10?new Date(Date.parse(value)+28800000).toISOString().slice(0,10):value
const month=ref(date(props.rows.find(r=>r.values[start.value])?.values[start.value]||new Date().toISOString()).slice(0,7))
const days=computed(()=>{
 if(!month.value)return []
 const [y,m]=month.value.split('-').map(Number)
 return Array.from({length:new Date(y,m,0).getDate()},(_,i)=>month.value+'-'+String(i+1).padStart(2,'0'))
})
const entries=computed(()=>props.rows.map(row=>{
 const from=date(row.values[start.value]),to=date(row.values[end.value])||from
 return {row,from,to,label:recordTitle(props.table,row,props.titleField)+' #'+row.id}
}))
</script>
<template>
 <div class="d-flex ga-3">
  <v-text-field v-model="month" type="month" :label="$label('当前页日程')"/>
 </div>
 <div v-if="mode==='calendar'" class="calendar">
  <strong v-for="day in ['日','一','二','三','四','五','六']" :key="day">{{day}}</strong>
  <section v-for="(day,i) in days" :key="day" :style="{gridColumnStart:i?undefined:new Date(day).getUTCDay()+1}">
   <b>{{i+1}}</b><button v-for="item in entries.filter(e=>e.from===day)" :key="item.row.id" @click="$emit('open',item.row)">{{item.label}}</button>
  </section>
 </div>
 <v-table v-else density="compact">
  <thead><tr><th>{{table.name}}</th><th v-for="(day,i) in days" :key="day">{{i+1}}</th></tr></thead>
  <tbody><tr v-for="item in entries" :key="item.row.id"><th><button @click="$emit('open',item.row)">{{item.label}}</button>{{item.from||'—'}} / {{item.to||'—'}}</th>
   <td v-for="day in days" :key="day" :class="{'bg-primary':item.from<=day&&item.to>=day}"/></tr></tbody>
 </v-table>
</template>
<style scoped>
.calendar{display:grid;grid-template-columns:repeat(7,minmax(96px,1fr));overflow:auto;gap:3px}.calendar section{border:1px solid var(--line);min-height:96px;padding:6px;border-radius:6px}
button{display:block;color:rgb(var(--v-theme-primary));text-align:left;overflow-wrap:anywhere;padding:4px}th{white-space:nowrap}
</style>
