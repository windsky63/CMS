<script setup>
import DesignPanel from '../../components/DesignPanel.vue'
const props=defineProps({active:Object,draft:Object,busy:Boolean,canDesign:Boolean})
const emit=defineEmits(['save'])
function savePresentation(){emit('save')}
</script>
<template>
<DesignPanel title="表单设置" description="设置表单说明和记录标题的展示方式。" icon="mdi-file-cog-outline">
  <div class="settings-fields">
    <section class="design-section"><h3>表单说明</h3><p>为填写人员提供业务说明或录入指引。</p><v-textarea v-model="draft.description" label="表单说明" maxlength="2000" counter="2000" rows="4" variant="outlined" :disabled="busy||!canDesign"/></section>
    <section class="design-section"><h3>记录标题</h3><p>选择用于查看、填写记录时的标题字段，未设置时显示表单名称。</p><v-select v-model="draft.title_field" :items="active.fields" item-title="label" item-value="key" label="数据标题字段" variant="outlined" clearable hide-details :disabled="busy||!canDesign" @update:model-value="draft.title_field=$event||''"/></section>
  </div>
  <template #footer><v-spacer/><v-btn color="primary" :loading="busy" :disabled="busy||!canDesign" @click="savePresentation">保存表单设置</v-btn></template>
</DesignPanel>
</template>
<style scoped>.settings-fields{max-width:860px}</style>
