<script setup>
import { computed, watch } from 'vue'
import {recordExtensions} from '../plugins/registry'
import FieldDisplay from './FieldDisplay.vue'
import { recordTitle } from './fieldDisplay'
import SummaryValue from './SummaryValue.vue'
import { selectedProjectId } from '../../services/projectState'
import RecordPanel from './RecordPanel.vue'
import FormLayout from './FormLayout.vue'
import './fieldLayout.css'
const props=defineProps({table:Object,titleField:String,actorId:Number})
const row=defineModel()
const title=computed(()=>recordTitle(props.table,row.value,props.titleField))
watch([selectedProjectId,()=>props.table?.id],()=>{row.value=null})
</script>
<template>
 <RecordPanel :model-value="!!row" @update:model-value="value=>{if(!value)row=null}">
  <v-card v-if="row" class="record-view"><header class="record-view-heading"><div><h2>{{table?.name}}</h2><p> {{ $label("查看记录") }} </p></div><v-btn icon="mdi-close" variant="text" :aria-label="$label(&quot;关闭记录详情&quot;)" @click="row=null"/></header><v-card-text><h3 class="record-title">{{title}}</h3><p v-if="row.system" class="mb-3 text-caption">{{$label('创建人')}} {{row.system.creator||'—'}} · {{$label('创建时间')}} {{row.system.created?new Date(row.system.created).toLocaleString():'—'}} · {{$label('修改时间')}} {{new Date(row.system.updated).toLocaleString()}}</p><FormLayout class="record-detail-fields" :layout="table?.layout" :fields="table?.fields||[]"><template #detail="{node}"><SummaryValue v-if="node.summary" :key="node.id+':'+row.id" :table="table" :row="row" :node="node"/></template><template #default="{field}"><dl :data-field-key="field.key"><dt>{{field.label}}</dt><dd><FieldDisplay :field="field" :row="row" wrap/></dd></dl></template></FormLayout><component v-for="tool in recordExtensions" :key="tool.id" :is="tool.component" :row="row" :table="table" :heading="title" :actor-id="actorId"/></v-card-text><v-card-actions><slot name="actions" :row="row"/><v-spacer/><v-btn color="primary" variant="text" @click="row=null"> {{ $label("关闭") }} </v-btn></v-card-actions></v-card>
 </RecordPanel>
</template>
<style scoped>
.record-view{color:var(--text)}.record-view-heading{display:flex;align-items:center;justify-content:space-between;padding:20px 28px;border-bottom:1px solid var(--line);gap:16px}.record-view-heading h2{font-size:18px;margin:0}.record-view-heading p{font-size:12px;color:var(--muted);margin:5px 0 0}.record-title{font-size:24px;margin:0 0 28px;overflow-wrap:anywhere}.record-view>.v-card-text{padding:28px}.record-detail-fields{margin:0}.record-detail-fields dt,.record-detail-fields dd{min-width:0;overflow-wrap:anywhere;margin:0}.record-detail-fields dt{font-weight:500;color:var(--muted);font-size:13px;margin-bottom:10px}.record-detail-fields dd{min-height:42px;border-radius:8px;background:var(--panel-soft);padding:12px 14px}.record-view>.v-card-actions{padding:14px 28px;border-top:1px solid var(--line)}
</style>
