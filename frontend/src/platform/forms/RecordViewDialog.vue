<script setup>
import { computed, watch } from 'vue'
import FieldDisplay from './FieldDisplay.vue'
import { recordTitle } from './fieldDisplay'
import { selectedProjectId } from '../../services/projectState'
const props=defineProps({table:Object,titleField:String})
const row=defineModel()
const title=computed(()=>recordTitle(props.table,row.value,props.titleField))
watch([selectedProjectId,()=>props.table?.id],()=>{row.value=null})
</script>
<template>
 <v-dialog :model-value="!!row" max-width="820" scrollable @update:model-value="value=>{if(!value)row=null}">
  <v-card v-if="row" class="record-view" title="查看记录"><v-card-subtitle>{{title}}</v-card-subtitle><v-card-text><dl class="record-detail-fields"><template v-for="field in table?.fields||[]" :key="field.key"><dt>{{field.label}}</dt><dd><FieldDisplay :field="field" :row="row" wrap/></dd></template></dl></v-card-text><v-card-actions><v-spacer/><v-btn color="primary" variant="text" @click="row=null">关闭</v-btn></v-card-actions></v-card>
 </v-dialog>
</template>
<style scoped>
.record-view{color:var(--text)}.record-view :deep(.v-card-subtitle){white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.record-detail-fields{display:grid;grid-template-columns:140px minmax(0,1fr);margin:0}.record-detail-fields dt,.record-detail-fields dd{padding:14px 0;border-bottom:1px solid var(--line);margin:0;min-width:0;overflow-wrap:anywhere}.record-detail-fields dt{font-weight:600;color:var(--muted);padding-right:16px}
@media(max-width:600px){.record-detail-fields{grid-template-columns:minmax(0,1fr)}.record-detail-fields dt{border:0;padding-bottom:4px}.record-detail-fields dd{padding-top:4px}}
</style>
