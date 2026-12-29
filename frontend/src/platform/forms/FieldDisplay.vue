<script setup>
import { computed, ref } from 'vue'
import { fieldControls } from '../plugins/registry'
import { displayFieldValue } from './fieldDisplay'
import { downloadUrl } from '../files/api'
const props=defineProps({field:Object,row:Object,wrap:Boolean})
const custom=computed(()=>fieldControls.value.find(item=>item.id===props.field.control)?.displayComponent)
const text=computed(()=>displayFieldValue(props.field,props.row,props.wrap))
const element=ref(null),truncated=ref(false)
function measure(){truncated.value=!props.wrap&&!!element.value&&element.value.scrollWidth>element.value.clientWidth}
</script>
<template>
 <component v-if="custom" :is="custom" :field="field" :row="row" :wrap="wrap"/>
 <span v-else-if="field.type==='attachment'" class="attachment-values"><a v-for="file in row.attachmentFiles?.[field.key]||[]" :key="file.id" :href="downloadUrl(file.id)">{{file.name}}</a><span v-if="!row.attachmentFiles?.[field.key]?.length">—</span></span>
 <span v-else ref="element" class="field-display" :class="{'is-wrapped':wrap,'text-error':field.limits?.alert!=null&&row.values?.[field.key]!=null&&Number(row.values[field.key])>Number(field.limits.alert)}" @mouseenter="measure">{{text}}<v-tooltip v-if="!wrap" activator="parent" :text="text" :disabled="!truncated" location="top" max-width="500"/></span>
</template>
<style scoped>
.field-display{display:block;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.field-display.is-wrapped{white-space:pre-wrap;overflow-wrap:anywhere}.attachment-values{display:flex;gap:12px;flex-wrap:wrap}.attachment-values a{color:rgb(var(--v-theme-primary));overflow-wrap:anywhere}
</style>
