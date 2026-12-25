<script setup>
import { downloadUrl } from './api'
defineProps({item:Object,busy:Boolean,trash:Boolean,canMove:Boolean,allowDownload:{type:Boolean,default:true},allowVersions:{type:Boolean,default:true},allowReplace:{type:Boolean,default:true},allowDelete:{type:Boolean,default:true}})
defineEmits(['versions','replace','state','move'])
</script>
<template><div class="file-entry-actions"><template v-if="!trash"><v-btn v-if="allowDownload" :href="downloadUrl(item.id)" size="small" variant="text">{{ $label('下载') }}</v-btn><v-btn v-if="allowVersions" size="small" variant="text" :disabled="busy" data-tour="file-versions" @click="$emit('versions',item)">{{ $label('版本') }}</v-btn><v-btn v-if="allowReplace&&item.capabilities?.can_replace" size="small" variant="text" :disabled="busy" @click="$emit('replace',item)">{{ $label('上传新版') }}</v-btn><v-btn v-if="canMove" size="small" variant="text" :disabled="busy" @click="$emit('move',item)">{{ $label('移动') }}</v-btn></template><v-btn v-if="allowDelete&&(trash?item.capabilities?.can_restore:item.capabilities?.can_delete)" size="small" variant="text" :color="trash?'primary':'error'" :disabled="busy" @click="$emit('state',item)">{{ trash?$label('恢复'):$label('删除') }}</v-btn></div></template>
<style scoped>.file-entry-actions{display:flex;align-items:center;flex-wrap:wrap;gap:2px}</style>
