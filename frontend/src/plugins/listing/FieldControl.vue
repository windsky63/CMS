<script setup>
import { computed } from 'vue'
import AttachmentInput from '../../platform/forms/AttachmentInput.vue'
const props=defineProps({field:Object,table:Object,disabled:Boolean})
const model=defineModel()
const emit=defineEmits(['busy'])
const kind=computed(()=>props.field.control.split('.').at(-1))
const choices=computed(()=>props.field.control_options?.choices || [])
function toggle(choice,value){const current=new Set(Array.isArray(model.value)?model.value:[]);value?current.add(choice):current.delete(choice);model.value=choices.value.filter(item=>current.has(item))}
</script>
<template>
 <v-textarea v-if="kind==='multiline'" v-model="model" :aria-label="field.label" :disabled="disabled" rows="4" auto-grow maxlength="10000" counter variant="outlined"/>
 <v-radio-group v-else-if="kind==='radio'" v-model="model" :aria-label="field.label" :disabled="disabled" hide-details><v-radio v-for="option in field.options" :key="option" :label="option" :value="option" density="compact"/></v-radio-group>
 <div v-else-if="kind==='checkboxes'" role="group" :aria-label="field.label"><v-checkbox v-for="option in choices" :key="option" :label="option" :model-value="(Array.isArray(model)?model:[]).includes(option)" :disabled="disabled" density="compact" hide-details @update:model-value="toggle(option,$event)"/></div>
 <AttachmentInput v-else-if="kind==='images'" v-model="model" :field="field" :table="table" :disabled="disabled" accept=".png,.jpg,.jpeg,.gif,.webp" previews @busy="emit('busy',$event)"/>
 <div v-else-if="kind==='rating'" class="rating-field"><v-rating :model-value="Number(model)||0" :aria-label="field.label" :readonly="disabled" color="warning" active-color="warning" length="5" density="compact" clearable @update:model-value="model=$event"/><span>{{ model??0 }} / 5</span></div>
 <v-text-field v-else v-model="model" :aria-label="field.label" :disabled="disabled" :type="kind==='email'?'email':kind==='url'?'url':'tel'" :prepend-inner-icon="kind==='email'?'mdi-email-outline':kind==='url'?'mdi-link-variant':'mdi-phone-outline'" variant="outlined" hide-details/>
</template>
<style scoped>.rating-field{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.rating-field span{color:var(--muted);font-size:12px}</style>
