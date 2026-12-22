<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import FileJobWorkspace from '../../platform/files/FileJobWorkspace.vue'

const props = defineProps({ projectId: [Number, String], active: { default: true } })
const route = useRoute()
const currentProject = computed(() => props.projectId || route.query.project_id)
</script>
<template>
  <FileJobWorkspace v-if="currentProject && active !== false" :project-id="currentProject" title="PCF / IDF 解析" description="解析设计文件中的元件、材料、焊口与连接事实。结果独立保存，可用于核查和后续业务处理。" endpoint="/pcf_idf" kind="pcf_idf.parse" run-permission="pcf_idf.run">
    <template #summary="{ summary }"><div class="d-flex ga-4 flex-wrap mt-4"><v-chip>元件 {{ summary.component_count }}</v-chip><v-chip>材料记录 {{ summary.material_count }}</v-chip><v-chip>焊口记录 {{ summary.weld_count }}</v-chip></div></template>
  </FileJobWorkspace>
  <v-alert v-else-if="!currentProject" type="info">请先选择应用。</v-alert>
</template>
