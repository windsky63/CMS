<script setup>
import SignaturePad from './SignaturePad.vue'
import { computed,ref } from 'vue'
import { downloadUrl } from '../../platform/files/api'
const props=defineProps({field:Object,row:Object,wrap:Boolean})
const value=computed(()=>props.row.values?.[props.field.key]),kind=computed(()=>props.field.control.split('.').at(-1)),failed=ref(new Set())
</script>
<template>
 <span v-if="value==null || value==='' || Array.isArray(value)&&!value.length">—</span>
 <SignaturePad v-else-if="kind==='signature'" disabled :model-value="value"/>
 <span v-else-if="['people','department'].includes(kind)">{{row.directoryNames?.[field.key]||'—'}}</span>
 <span v-else-if="kind==='checkboxes'">{{ Array.isArray(value)?value.join('、'):value }}</span>
 <div v-else-if="kind==='images'" class="image-values"><a v-for="file in row.attachmentFiles?.[field.key]||[]" :key="file.id" :href="downloadUrl(file.id)" target="_blank" rel="noopener"><img v-if="!failed.has(file.id)" :src="downloadUrl(file.id)" :alt="file.name" loading="lazy" @error="failed=new Set([...failed,file.id])"/><span v-else>{{ file.name }}</span></a></div>
 <span v-else-if="kind==='rating'" :aria-label="`${value} / 5`"><v-icon v-for="star in 5" :key="star" :icon="star<=Number(value)?'mdi-star':'mdi-star-outline'" color="warning" size="16"/> {{ value }} / 5</span>
 <a v-else-if="kind==='url' && /^https?:\/\//i.test(value)" :href="value" target="_blank" rel="noopener noreferrer">{{ value }}</a>
 <span v-else class="control-text" :class="{'is-wrapped':wrap}">{{ value }}</span>
</template>
<style scoped>.image-values{display:flex;gap:8px;flex-wrap:wrap}.image-values img{display:block;max-width:100px;max-height:70px;object-fit:contain;border-radius:6px}.control-text{display:block;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.control-text.is-wrapped{white-space:pre-wrap;overflow-wrap:anywhere}</style>
