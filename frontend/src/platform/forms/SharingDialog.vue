<script setup>
import { computed, ref } from 'vue'
import { requestJson, postJson } from '../../api/http'
const props=defineProps({tableId:Number,projectId:Number,apps:Array})
const emit=defineEmits(['changed'])
const open=ref(false),busy=ref(false),error=ref(''),shares=ref([]),target=ref(null),mode=ref('read')
const choices=computed(()=>(props.apps||[]).filter(app=>app.id!==props.projectId))
const url=()=>`/platform/forms/${props.tableId}/sharing/?project_id=${props.projectId}`
async function show(){open.value=true;error.value='';busy.value=true;target.value=null;mode.value='read';try{shares.value=(await requestJson(url())).shares}catch(e){error.value=e.message}finally{busy.value=false}}
async function save(){busy.value=true;error.value='';try{const d=await postJson(url(),{project_id:target.value,mode:mode.value,revision:shares.value.find(s=>s.project_id===target.value)?.revision||0});shares.value=d.shares;emit('changed')}catch(e){error.value=e.message}finally{busy.value=false}}
const names={read:'只读',write:'可写',none:'已撤销'}
</script>
<template>
  <v-btn size="small" variant="text" @click="show"> {{ $label("共享") }} </v-btn>
  <v-dialog v-model="open" max-width="600" :persistent="busy"><v-card :title="$label(&quot;表单跨应用共享&quot;)"><v-card-text><p class="mb-4"> {{ $label("默认仅所属应用可用。共享后，目标应用具有表单权限的成员可访问同一份数据；字段设计仍由所属应用管理。授权者需有两个应用的编辑权限。") }} </p><v-alert v-if="error" type="error" variant="tonal" class="mb-4">{{$label(error)}}</v-alert><v-list><v-list-item v-for="share in shares" :key="share.project_id" :title="apps.find(a=>a.id===share.project_id)?.project_name||$label(&quot;应用 #{p0}&quot;,{p0:(share.project_id)})" :subtitle="names[share.mode]"/></v-list><v-select v-model="target" :items="choices" item-title="project_name" item-value="id" :label="$label(&quot;目标应用&quot;)" variant="outlined" :disabled="busy"/><v-select v-model="mode" :items="[{title:$label(&quot;只读共享&quot;),value:'read'},{title:$label(&quot;读写共享&quot;),value:'write'},{title:$label(&quot;撤销共享&quot;),value:'none'}]" :label="$label(&quot;访问权限&quot;)" variant="outlined" :disabled="busy"/></v-card-text><v-card-actions><v-spacer/><v-btn :disabled="busy" @click="open=false"> {{ $label("关闭") }} </v-btn><v-btn color="primary" :disabled="!target" :loading="busy" @click="save"> {{ $label("保存授权") }} </v-btn></v-card-actions></v-card></v-dialog>
</template>
