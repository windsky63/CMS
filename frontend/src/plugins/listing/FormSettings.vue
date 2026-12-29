<script setup>
import DesignPanel from '../../components/DesignPanel.vue'
const props=defineProps({active:Object,draft:Object,busy:Boolean,canDesign:Boolean})
const emit=defineEmits(['save'])
function savePresentation(){emit('save')}
</script>
<template>
<DesignPanel :title="$label(&quot;表单设置&quot;)" :description="$label(&quot;设置表单说明和记录标题的展示方式。&quot;)" icon="mdi-file-cog-outline">
  <div class="settings-fields">
    <section class="design-section"><h3>{{ $label("表单说明") }}</h3><p>{{ $label("为填写人员提供业务说明或录入指引。") }}</p><v-textarea v-model="draft.description" :label="$label(&quot;表单说明&quot;)" maxlength="2000" counter="2000" rows="4" variant="outlined" :disabled="busy||!canDesign"/></section>
    <section class="design-section"><h3>{{ $label("记录标题") }}</h3><p>{{ $label("选择用于查看、填写记录时的标题字段，未设置时显示表单名称。") }}</p><v-select :model-value="draft.title_field?.split(',').filter(Boolean)||[]" multiple chips :items="active.fields" item-title="label" item-value="key" :label="$label(&quot;数据标题字段&quot;)" variant="outlined" clearable hide-details :disabled="busy||!canDesign" @update:model-value="draft.title_field=($event||[]).join(',')"/></section>
  </div>
  <template #footer><v-spacer/><v-btn color="primary" :loading="busy" :disabled="busy||!canDesign" @click="savePresentation">{{ $label("保存表单设置") }}</v-btn></template>
</DesignPanel>
</template>
<style scoped>.settings-fields{max-width:860px}</style>
