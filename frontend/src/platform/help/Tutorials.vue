<script setup>
import { enabledPlugins } from '../plugins/registry'
function open(pluginId) { window.dispatchEvent(new CustomEvent('erp:tutorial-open', { detail: { pluginId } })) }
defineProps({ pluginId: { type: String, required: true } })
</script>
<template>
  <v-btn v-if="enabledPlugins.includes('tutorials')" variant="text" size="small" prepend-icon="mdi-book-open-page-variant-outline" @click="open(pluginId)">{{ $label("操作教程") }}</v-btn>
</template>
