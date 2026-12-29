<script setup>
import {ref,onMounted} from 'vue'
import {requestJson} from '../../api/http'
import {selectedProjectParams} from '../../services/projectState'
const props=defineProps({node:Object,row:Object,table:Object})
const result=ref(null),error=ref('')
onMounted(async()=>{
 try{
  const params=selectedProjectParams({row_id:props.row.id,summary:props.node.id})
  result.value=await requestJson('/platform/data/tables/'+props.table.id+'/master-detail/?'+params)
 }catch(e){error.value=e.message}
})
</script>
<template>
 <v-alert v-if="error" type="warning">{{error}}</v-alert>
 <v-sheet v-else-if="result" class="pa-4">{{result.name}} · {{$label(({count:'记录数',distinct:'去重计数',sum:'求和',avg:'平均',min:'最小',max:'最大'})[result.op])}} <strong>{{result.value??'—'}}</strong></v-sheet>
</template>
