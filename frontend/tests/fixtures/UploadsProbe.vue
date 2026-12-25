<script setup>
import { ref } from 'vue'
import { workbenchTheme } from '../../src/services/themeSettings'
import FileUpload from '../../src/platform/files/FileUpload.vue'
import DesignFileUpload from '../../src/platform/files/DesignFileUpload.vue'
import FileUploadDropzone from '../../src/plugins/pipecloud/business/components/FileUploadDropzone.vue'
import ImportDialog from '../../src/platform/forms/ImportDialog.vue'
const single = ref(null), designs = ref([]), legacy = ref([]), disabled = ref(false), open = ref(false)
</script>
<template>
  <v-app :theme="workbenchTheme"><div class="pa-5" style="max-width:1000px">
    <div class="section-head"><h2>表单</h2><div><v-btn data-probe="create" color="primary" prepend-icon="mdi-plus">新增记录</v-btn></div></div>
    <FileUpload data-probe="single" v-model="single" label="导入记录" accept=".csv,.xlsx" :disabled="disabled"/>
    <DesignFileUpload data-probe="design" v-model="designs" multiple/>
    <FileUploadDropzone data-probe="legacy" :files="legacy" accept=".xlsx" @files-selected="legacy = $event"/>
    <v-btn id="disable" @click="disabled = !disabled">切换禁用</v-btn>
    <v-btn id="open-import" @click="open = true">导入弹窗</v-btn>
    <ImportDialog v-model="open" :table="{id:1, name:'测试', fields:[]}"/>
  </div></v-app>
</template>
