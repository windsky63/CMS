<script setup>
import { inject } from 'vue'
defineProps({ message: { type: String, required: true }, retry: Function })
const fallback = inject('retryWorkspace', null)
</script>

<template>
  <div class="load-failure" role="status">
    <v-icon size="18" icon="mdi-alert-circle-outline" color="warning"/>
    <span>{{ message }}</span>
    <v-btn v-if="retry || fallback" size="small" color="primary" variant="text" @click="(retry || fallback)()">{{ $label('重试') }}</v-btn>
  </div>
</template>

<style scoped>
.load-failure{display:flex;align-items:center;gap:8px;justify-content:center;padding:12px;font-size:14px;overflow-wrap:anywhere;color:var(--muted)}
</style>
