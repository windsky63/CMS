<script setup>
import DateCalendar from '../../../../platform/forms/DateCalendar.vue'
defineProps({modelValue:[Array,String,Date],multiple:Boolean,min:String,max:String,highlightedDates:{type:Array,default:()=>[]},disabled:Boolean})
defineEmits(['update:modelValue'])
</script>
<template>
  <DateCalendar class="schedule-calendar" :model-value="modelValue" :multiple="multiple" :min="min" :max="max" :highlighted-dates="highlightedDates" :disabled="disabled" @update:model-value="$emit('update:modelValue',$event)"/>
</template>
