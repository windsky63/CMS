<script setup>
import NativeField from './NativeField.vue'
import { fieldControls } from '../plugins/registry'
defineProps({field:Object,table:Object,disabled:Boolean,label:String})
const value=defineModel()
</script>
<template>
 <NativeField v-if="field?.control && fieldControls.some(item=>item.id===field.control)" v-model="value" :field="{...field,label:label||field.label}" :table="table" :disabled="disabled"/>
 <v-select v-else-if="field?.type==='boolean'" v-model="value" :items="[{title:$label(&quot;是&quot;),value:true},{title:$label(&quot;否&quot;),value:false}]" :label="label||field.label" :disabled="disabled" clearable hide-details density="compact"/>
 <NativeField v-else-if="field&&['date','integer','money','datetime','enum','dictionary','member'].includes(field.type)" v-model="value" :field="{...field,label:label||field.label}" :table="table" :disabled="disabled"/>
 <v-text-field v-else v-model="value" :type="field?.type==='number'?'number':'text'" :label="label||field?.label" :disabled="disabled" hide-details density="compact"/>
</template>
