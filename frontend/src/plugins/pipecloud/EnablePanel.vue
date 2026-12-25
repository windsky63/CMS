<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { requestJson, postJson } from '../../api/http'
import FieldUpgrade from './FieldUpgrade.vue'
import MaintenancePanel from './MaintenancePanel.vue'
import DesignPanel from '../../components/DesignPanel.vue'

const props = defineProps({ projectId: { type: Number, required: true } })
const emit = defineEmits(['changed'])
const feature = ref(null), loading = ref(false), busy = ref(false), error = ref('')
let generation = 0
watch(() => props.projectId, async id => {
  const current = ++generation
  feature.value = null; loading.value = true; error.value = ''
  try {
    const data = await requestJson(`/projects/${id}/plugins/`)
    if (current === generation) feature.value = data.features.find(item => item.id === 'pipecloud')
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { if (current === generation) loading.value = false }
}, { immediate: true })
onBeforeUnmount(() => { generation++ })
async function enable() {
  if (busy.value) return
  const current = generation, id = props.projectId
  busy.value = true; error.value = ''
  try {
    await postJson(`/projects/${id}/plugins/pipecloud/enable/`, {})
    if (current === generation) emit('changed')
  } catch (cause) { if (current === generation) error.value = cause.message }
  finally { if (current === generation) busy.value = false }
}
</script>

<template>
  <DesignPanel class="management-ui feature-card" :title="$label(&quot;PipeCloud 管道施工&quot;)" :description="$label(&quot;为当前应用启用管道施工功能，保留已有表单和数据。&quot;)" icon="mdi-pipe" :loading="loading">
    <template #actions><v-chip v-if="feature" size="small" :color="feature.enabled?'success':'default'" variant="tonal">{{feature.enabled?$label('已启用'):feature.configured?$label('待完成初始化'):$label('未启用')}}</v-chip></template>
    <v-alert v-if="error" type="error" variant="tonal" class="mb-4" role="alert">{{$label(error)}}</v-alert>
    <template v-if="feature">
      <section class="design-section"><h3>{{ $label("业务表单分组") }}</h3><p class="feature-menu-description">{{ $label("启用后，在表单菜单创建“PipeCloud”层级，并按业务功能分组装载 45 类标准表单。") }}</p>
      <div class="feature-groups"><span v-for="group in ['项目与规则', '初始化与焊口', '到货与库存', '材料匹配与预排产', '施工计划', '施工与质量', '解析与模型', '来源与运行记录']" :key="group" class="management-role"><v-icon icon="mdi-folder-outline" size="14" />{{ group }}</span></div>
      </section>
      <p v-if="!feature.enabled" class="management-description">{{ $label("初始化可重试，已创建的表单不会重复生成。同名人工表单需要先明确绑定或调整名称。") }}</p>
      <p v-if="feature.last_error" class="feature-error">{{ feature.last_error }}</p>
      <div v-if="!feature.enabled" class="management-actions feature-actions">
        <v-btn v-if="!feature.enabled && feature.can_enable" color="primary" :loading="busy" :disabled="loading" data-tour="enable-pipecloud" @click="enable">{{ feature.configured ? $label('继续初始化 PipeCloud') : $label('启用 PipeCloud') }}</v-btn>
        <span v-if="!feature.enabled && !feature.can_enable" class="management-muted">{{ $label("请联系具有应用设计和 PipeCloud 配置权限的管理员启用。") }}</span>
      </div>
      <FieldUpgrade v-if="feature.enabled && feature.update_available && feature.can_enable" :project-id="projectId" @ready="enable" />
      <MaintenancePanel v-if="feature.enabled && !feature.update_available && feature.can_enable" :project-id="projectId" />
    </template>
  </DesignPanel>
</template>

<style src="../../styles/management.css"></style>
<style scoped>
.feature-card { width:100%; }
.feature-menu-description { margin-bottom: 14px; color: var(--text); font-size: 13px; line-height: 1.8; }
.feature-groups { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }
.feature-actions { margin-top: 18px; }.feature-error { margin: 12px 0; color: rgb(var(--v-theme-error)); font-size: 13px; }
</style>
