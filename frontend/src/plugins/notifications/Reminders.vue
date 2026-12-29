<script setup>
import {ref,computed,watch} from 'vue'
import {useConfirmation} from '../../platform/confirmation'
const confirmAction=useConfirmation()
import {postJson} from '../../api/http'
import {fetchCapabilities} from '../../platform/forms/dataApi'
import FieldValue from '../../platform/forms/FieldValue.vue'
import DesignPanel from '../../components/DesignPanel.vue'
const props=defineProps({active:Object,projectId:Number,canDesign:Boolean})
const caps=ref(null),action=ref(null)
watch(()=>props.active.id,async id=>{
 caps.value=null;action.value=null
 try{const result=await fetchCapabilities(id);if(props.active.id===id)caps.value=result}
 catch(e){if(props.active.id===id)error.value=e.message}
},{immediate:true})
const date=ref(null),days=ref(7),recipient=ref(null),condition=ref(null),value=ref(null),busy=ref(false),message=ref(''),error=ref('')
const fields=computed(()=>props.active.fields.filter(f=>!f.control&&['text','enum','number','integer','money','boolean','date'].includes(f.type)))
const field=computed(()=>fields.value.find(f=>f.key===condition.value))
watch(()=>props.active.id,()=>{date.value=null;recipient.value=null;condition.value=null;message.value='';error.value=''})
watch(condition,()=>value.value=null)
async function create(){
 busy.value=true;message.value='';error.value=''
 const id=props.active.id
 try{
  const payload={table_id:id,date:date.value,days:days.value,recipient:recipient.value}
  if(action.value){
   if(!await confirmAction({title:'启用定时提醒',text:'满足条件时将自动执行所选业务动作并发送提醒，确认启用？'})||id!==props.active.id)return
   Object.assign(payload,{action:action.value,behavior_revision:caps.value.behavior_revision,schema_revision:props.active.revision})
  }
  if(field.value)payload.filter={field:field.value.key,op:'eq',value:value.value}
  await postJson('/platform/jobs/schedules/?project_id='+props.projectId,{kind:'notifications.remind',interval:3600,payload,title:props.active.name+' · 记录提醒'})
  if(id===props.active.id)message.value='已启用每小时检查，可在任务中心管理'
 }catch(e){if(id===props.active.id)error.value=e.message}
 finally{busy.value=false}
}
</script>
<template>
 <DesignPanel :title="$label('自动提醒')" :description="$label('每小时检查一次，同一记录的同一到期日或条件版本只提醒一次。')" icon="mdi-bell-clock">
  <v-alert v-if="error" type="error">{{error}}</v-alert><v-alert v-if="message" type="success">{{message}}</v-alert>
  <v-select v-model="date" clearable :items="active.fields.filter(f=>f.type==='date')" item-title="label" item-value="key" :label="$label('到期日期字段')"/>
  <v-text-field v-if="date" v-model.number="days" type="number" min="0" max="365" :label="$label('提前天数')"/>
  <v-select v-model="condition" clearable :items="fields" item-title="label" item-value="key" :label="$label('满足条件的字段')"/>
  <FieldValue v-if="field" v-model="value" :field="field" :table="active" :label="$label('等于')"/>
  <v-select v-model="recipient" clearable :items="active.fields.filter(f=>f.type==='member')" item-title="label" item-value="key" :label="$label('接收人员字段（留空提醒自己）')"/>
  <v-select v-if="caps?.actions?.length" v-model="action" clearable :items="caps.actions.filter(a=>!a.from.includes(a.to))" item-title="label" item-value="id" :label="$label('同时执行业务动作（可选）')"/>
  <v-btn color="primary" :loading="busy" :disabled="!canDesign||(!date&&!field)||!!field&&value==null" @click="create">{{ $label('启用定时提醒') }}</v-btn>
 </DesignPanel>
</template>
