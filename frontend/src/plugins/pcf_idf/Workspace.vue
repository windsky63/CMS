<script setup>
import { providePluginApplication } from '../../platform/applications'
import FileJobWorkspace from '../../platform/files/FileJobWorkspace.vue'
const { app, ready, error } = providePluginApplication()
const metrics=[{key:'component_count',label:'元件',icon:'mdi-cube-outline'},
 {key:'material_count',label:'材料记录',icon:'mdi-package-variant-closed'},
 {key:'weld_count',label:'焊口记录',icon:'mdi-vector-polyline'}]
</script>
<template>
  <v-container fluid class="parser-page pa-4 pa-md-6">
    <v-alert v-if="error" type="error" variant="tonal">{{$label(error)}}</v-alert>
    <v-progress-linear v-else-if="!ready" indeterminate color="primary"/>
    <template v-else>
      <FileJobWorkspace class="parser-workspace" :project-id="app.id" :application-name="app.name" :title="$label(&quot;PCF / IDF 解析&quot;)" :description="$label(&quot;解析设计文件，查看和导出结果。&quot;)" endpoint="/pcf_idf" kind="pcf_idf.parse" run-permission="pcf_idf.run" :input-title="$label(&quot;上传设计文件&quot;)" :submit-label="$label(&quot;开始解析&quot;)">
        <template #summary="{summary}">
          <dl class="parser-metrics"><div v-for="metric in metrics" :key="metric.key" class="parser-metric"><span class="metric-icon"><v-icon :icon="metric.icon" size="20"/></span><div><dt>{{$label(metric.label)}}</dt><dd>{{summary?.[metric.key]??0}}</dd></div></div></dl>
        </template>
      </FileJobWorkspace>
    </template>
  </v-container>
</template>
<style scoped>
.parser-page{max-width:1440px;margin:auto;min-width:0}.parser-metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:16px 0}.parser-metric{display:flex;gap:12px;align-items:center;padding:16px;border:1px solid var(--line);border-radius:10px;background:var(--panel-soft)}.parser-metric dt{color:var(--muted);font-size:12px}.parser-metric dd{margin:0;font-size:24px}.metric-icon{color:rgb(var(--v-theme-primary))}@media(max-width:600px){.parser-metrics{gap:6px}.parser-metric{padding:10px;gap:4px}.metric-icon{display:none}}
</style>
