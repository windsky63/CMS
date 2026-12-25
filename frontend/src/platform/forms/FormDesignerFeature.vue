<script setup>
import {ref} from 'vue'
import TableBuilder from '../../views/TableBuilder/index.vue'
defineProps({active:Object})
const emit=defineEmits(['changed']),builder=ref(null)
defineExpose({discard:()=>builder.value?.discard?.()??true})
</script>
<template><div class="feature-form-designer"><TableBuilder v-if="active" ref="builder" :key="active.id" embedded designer :table-id="active.id" @changed="emit('changed')"/></div></template>
<style scoped>.feature-form-designer{height:100%;min-height:0}.feature-form-designer :deep(.builder-dialog){height:100%;max-height:100%;min-height:0}.feature-form-designer :deep(.control-palette){width:160px}.feature-form-designer :deep(.visual-properties){width:270px}</style>
