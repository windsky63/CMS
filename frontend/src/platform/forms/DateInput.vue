<script setup>
import { computed, nextTick, ref, useAttrs, watch } from 'vue'
import DateCalendar from './DateCalendar.vue'
import { dateText, localDateTime, parseLocalDateTime } from './dateValues'
import { translateUi } from '../../i18n'
defineOptions({inheritAttrs:false})
const props = defineProps({mode:{type:String,default:'date'},valueType:{type:String,default:'local'},disabled:Boolean,readonly:Boolean,min:String,max:String,clearable:{type:Boolean,default:true}})
const model = defineModel({default:null})
const attrs = useAttrs(), menu = ref(false), input = ref(null), draft = ref(''), selectedDay = ref(''), selectedTime = ref(''), error = ref('')
const datetime = computed(() => props.mode === 'datetime')
function display(value) {
  if (!value) return ''
  if (!datetime.value) return value instanceof Date ? dateText(value) : String(value)
  const text=String(value)
  const zoned=/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})$/.test(text) && !!dateText(text)
  return (props.valueType === 'iso' && zoned ? localDateTime(value) || text : text).replace('T',' ')
}
watch(() => [model.value,props.mode,props.valueType], ([value]) => { draft.value = display(value); const parsed=normalized(draft.value); if(parsed!==undefined && validRange(parsed))error.value='' }, {immediate:true})
function normalized(value) {
  if (!value) return null
  if (!datetime.value) return /^\d{4}-\d{2}-\d{2}$/.test(value) ? dateText(value) || undefined : undefined
  const date = parseLocalDateTime(value)
  return date ? props.valueType === 'iso' ? date.toISOString() : localDateTime(date) : undefined
}
function validRange(value) {
  if (!value) return true
  const comparable = datetime.value ? new Date(value).getTime() : value
  const boundary = (v, upper=false) => datetime.value ? (/^\d{4}-\d{2}-\d{2}$/.test(v) ? parseLocalDateTime(`${v}T${upper?'23:59:59.999':'00:00:00'}`)?.getTime() : new Date(v).getTime()) : dateText(v)
  return (!props.min || comparable >= boundary(props.min)) && (!props.max || comparable <= boundary(props.max,true))
}
function typed(value) {
  if (props.disabled || props.readonly) return
  const text = String(value || ''), result = normalized(text)
  error.value = result === undefined ? translateUi(datetime.value ? '请输入有效日期时间，格式为 YYYY-MM-DD HH:mm:ss' : '请输入有效日期，格式为 YYYY-MM-DD') : !validRange(result) ? translateUi('日期超出可选范围') : ''
  model.value = error.value ? text : result
}
function show() {
  if (props.disabled || props.readonly) return
  const current = display(model.value)
  selectedDay.value = dateText(current)
  selectedTime.value = current.match(/[T ](\d{2}:\d{2}(?::\d{2}(?:\.\d{1,3})?)?)/)?.[1] || '00:00'
  menu.value = true
}
async function commit(value) {
  if (props.disabled || props.readonly) return
  const result = normalized(value)
  if (result === undefined || !validRange(result)) { error.value = translateUi('日期或时间无效，或超出可选范围'); return }
  error.value = ''; model.value = result; menu.value = false
  await nextTick(); input.value?.focus()
}
function choose(value) { selectedDay.value = value; if (!datetime.value) commit(value) }
function clear() { if (!props.disabled && !props.readonly) { error.value='';model.value=null;draft.value='';menu.value=false } }
watch(() => [props.disabled,props.readonly], () => { if (props.disabled || props.readonly) menu.value=false })
</script>
<template>
  <v-menu v-model="menu" :close-on-content-click="false" :open-on-click="false" location="bottom start" :max-width="336" :min-width="0">
    <template #activator="{props:activator}">
      <v-text-field ref="input" v-bind="{...attrs,...activator}" class="platform-date-input" :model-value="draft" :placeholder="attrs.placeholder || (datetime ? 'YYYY-MM-DD HH:mm:ss' : 'YYYY-MM-DD')" :disabled="disabled" :readonly="readonly" :clearable="clearable" append-inner-icon="mdi-calendar-blank-outline" :error-messages="error || attrs['error-messages']" :hide-details="error ? false : attrs['hide-details']" @update:model-value="typed" @click:control="show" @click:append-inner="show" @click:clear="clear" @keydown.down.prevent="show"/>
    </template>
    <div class="date-input-popover">
      <DateCalendar :model-value="selectedDay" :min="dateText(min)" :max="dateText(max)" :disabled="disabled || readonly" @update:model-value="choose"/>
      <div v-if="datetime" class="date-time-controls">
        <v-text-field v-model="selectedTime" type="time" step="0.001" :label="$label('时间')" density="compact" hide-details :disabled="disabled"/>
        <div class="date-time-actions"><v-btn variant="text" @click="menu=false">{{ $label('取消') }}</v-btn><v-btn variant="flat" color="primary" :disabled="!selectedDay || !selectedTime" @click="commit(`${selectedDay}T${selectedTime}`)">{{ $label('确定') }}</v-btn></div>
      </div>
    </div>
  </v-menu>
</template>
<style scoped>
.date-input-popover{width:320px;border-radius:9px;border:1px solid var(--line);background:var(--panel);box-shadow:0 8px 24px rgba(15,23,42,.14);overflow:hidden;max-width:calc(100vw - 32px)}
.date-input-popover :deep(.date-calendar){border:0;width:100%}.date-time-controls{border-top:1px solid var(--line);padding:12px}.date-time-actions{display:flex;justify-content:flex-end;gap:8px;margin-top:12px}
</style>
