<script setup>
defineProps({field:Object,disabled:Boolean})
const options=defineModel({default:()=>({choices:[]})})
</script>
<template><v-combobox :model-value="options.choices" :label="$label('复选选项')" multiple chips closable-chips :disabled="disabled" :hint="$label('输入选项后按回车添加，最多 100 个，不允许重复。')" persistent-hint @update:model-value="options={choices:$event}"/></template>
