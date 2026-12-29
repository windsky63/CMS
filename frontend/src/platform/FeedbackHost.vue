<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { notice, dismissNotice } from './feedback'
const route = useRoute()
const offline = ref(!navigator.onLine)
function connectionChanged() { offline.value = !navigator.onLine }
onMounted(() => {
  window.addEventListener('online', connectionChanged)
  window.addEventListener('offline', connectionChanged)
})
onBeforeUnmount(() => {
  window.removeEventListener('online', connectionChanged)
  window.removeEventListener('offline', connectionChanged)
  dismissNotice()
})
watch(() => route.path, dismissNotice)
</script>

<template>
  <Teleport to="body">
    <aside v-if="notice || offline" class="cms-notice" :class="'cms-notice--' + (notice?.type || 'warning')"
      :role="notice?.type === 'error' ? 'alert' : 'status'">
      <v-icon :icon="notice?.type === 'success' ? 'mdi-check-circle' : 'mdi-alert-circle'" size="19" />
      <div v-if="notice">
        {{ notice.text }}
        <details v-if="notice.detail" :key="notice.detail"><summary>{{ $label('查看详情') }}</summary>{{ notice.detail }}</details>
      </div>
      <span v-else>{{ $label('网络连接已断开，等待恢复') }}</span>
      <v-btn v-if="notice" icon="mdi-close" variant="text" size="x-small" :aria-label="$label('关闭提示')" @click="dismissNotice"/>
    </aside>
  </Teleport>
</template>

<style scoped>
.cms-notice{position:fixed;top:16px;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:9px;padding:7px 12px;z-index:3000;max-width:min(560px,94vw);width:max-content;border-radius:9px;box-shadow:0 4px 20px #13233c20;background:var(--panel,#fff);color:var(--text,#233047);border:1px solid var(--line,#ddd);font-size:14px;overflow-wrap:anywhere}
.cms-notice--success>.v-icon{color:#21966b}
.cms-notice--warning>.v-icon{color:#cd8615}
.cms-notice--error>.v-icon{color:#d95555}
details{max-height:32vh;overflow:auto;white-space:pre-line}
summary{cursor:pointer;color:rgb(var(--v-theme-primary))}
</style>
