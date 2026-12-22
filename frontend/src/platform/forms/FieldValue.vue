<script setup>
import NativeField from './NativeField.vue'
defineProps({field:Object,table:Object,disabled:Boolean,label:String})
const value=defineModel()
</script>
<template>
 <v-select v-if="field?.type==='boolean'" v-model="value" :items="[{title:'是',value:true},{title:'否',value:false}]" :label="label||field.label" :disabled="disabled" clearable hide-details density="compact"/>
 <NativeField v-else-if="field&&['integer','money','datetime','enum','dictionary','member'].includes(field.type)" v-model="value" :field="{...field,label:label||field.label}" :table="table" :disabled="disabled"/>
 <v-text-field v-else v-model="value" :type="field?.type==='date'?'date':field?.type==='number'?'number':'text'" :label="label||field?.label" :disabled="disabled" hide-details density="compact"/>
</template>
