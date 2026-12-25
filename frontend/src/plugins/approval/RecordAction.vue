<script setup>
import {ref} from 'vue'
import {postJson} from '../../api/http'
const props=defineProps({record:Object,table:Object,projectId:Number})
const emit=defineEmits(['changed'])
const busy=ref(false),message=ref('')
async function submit(){busy.value=true;try{await postJson(`/workflows/instances/?project_id=${props.projectId}`,{row_id:props.record.id,row_revision:props.record.revision});message.value='审批已发起';emit('changed')}catch(e){message.value=e.message}finally{busy.value=false}}
</script>
<template><v-btn size="small" variant="text" :loading="busy" @click="submit">{{ $label("提交审批") }}</v-btn><v-snackbar :model-value="!!message" @update:model-value="!$event&&(message='')">{{$label(message)}}<template #actions><v-btn @click="message=''">{{ $label("关闭") }}</v-btn></template></v-snackbar></template>
