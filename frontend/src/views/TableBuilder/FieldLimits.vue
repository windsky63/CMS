<script setup>
defineProps({field:Object,disabled:Boolean})
</script>
<template>
 <fieldset :disabled="disabled" class="border-0">
  <v-checkbox :model-value="!!field.limits" :disabled="disabled" :label="$label('范围与格式')" hide-details @update:model-value="v=>v?field.limits={}:delete field.limits"/>
  <template v-if="field.limits">
   <div class="d-flex ga-2">
    <v-text-field v-model="field.limits.min" type="number" :label="$label(field.type==='text'?'最短长度':'最小值')"/>
    <v-text-field v-model="field.limits.max" type="number" :label="$label(field.type==='text'?'最长长度':'最大值')"/>
   </div>
   <v-select v-if="field.type==='text'" v-model="field.limits.format" :disabled="disabled" clearable :label="$label('格式')" :items="[{title:$label('邮箱'),value:'email'},{title:$label('中国大陆手机号'),value:'phone'},{title:$label('英文数字编码'),value:'code'}]"/>
   <template v-else>
    <v-text-field v-model.number="field.limits.digits" type="number" min="0" max="12" :label="$label('小数位数')"/>
    <v-text-field v-model="field.limits.suffix" maxlength="16" :label="$label('单位后缀')"/>
    <v-checkbox v-model="field.limits.percent" :disabled="disabled" :label="$label('百分比（乘以 100）')"/>
    <v-text-field v-model="field.limits.alert" type="number" :label="$label('超过此原值标红')"/>
   </template>
  </template>
 </fieldset>
</template>
