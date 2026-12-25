<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { language } from '../../i18n'
import { dateText, parseDay } from './dateValues'
const props = defineProps({modelValue:[String,Date,Array],multiple:Boolean,min:String,max:String,disabled:Boolean,highlightedDates:{type:Array,default:()=>[]}})
const emit = defineEmits(['update:modelValue'])
const root = ref(null), view = ref('days'), display = ref(new Date()), focusDate = ref('')
const selected = computed(() => new Set((Array.isArray(props.modelValue) ? props.modelValue : [props.modelValue]).map(dateText).filter(Boolean)))
const highlighted = computed(() => new Set(props.highlightedDates.map(dateText)))
const today = () => dateText(new Date())
const available = text => !!dateText(text) && !props.disabled && (!dateText(props.min) || text >= dateText(props.min)) && (!dateText(props.max) || text <= dateText(props.max))
function dayAt(year,monthIndex,day=1) { const value=new Date(0);value.setFullYear(year,monthIndex,day);value.setHours(0,0,0,0);return value }
const month = value => dayAt(value.getFullYear(),value.getMonth())
function reset() {
  const candidate = parseDay([...selected.value][0]) || new Date()
  const bounded = dateText(props.min) && dateText(candidate)<dateText(props.min) ? parseDay(props.min) : dateText(props.max) && dateText(candidate)>dateText(props.max) ? parseDay(props.max) : candidate
  display.value = month(bounded); focusDate.value = dateText(bounded); view.value = 'days'
}
watch(() => props.modelValue,() => { if (!props.multiple) reset() },{deep:true})
watch(() => [props.min,props.max],reset)
reset()
const label = computed(() => new Intl.DateTimeFormat(language.value,{year:'numeric',month:'long'}).format(display.value))
const weekdays = computed(() => language.value === 'en-US' ? ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'] : ['一','二','三','四','五','六','日'])
const days = computed(() => {
  const first = month(display.value), offset = (first.getDay()+6)%7
  return Array.from({length:42},(_,i) => {
    const day = dayAt(first.getFullYear(),first.getMonth(),1-offset+i), text = dateText(day)
    return {text,day:day.getDate(),outside:day.getMonth()!==first.getMonth(),selected:selected.value.has(text),today:text===today(),highlighted:highlighted.value.has(text),disabled:!available(text)}
  })
})
function canMove(amount) {
  if (props.disabled) return false
  if (view.value === 'years') amount=Math.sign(amount)*12
  const target = dayAt(display.value.getFullYear(),display.value.getMonth()+amount), end = dayAt(target.getFullYear(),target.getMonth()+1,0)
  return target.getFullYear() >= 1 && target.getFullYear() <= 9999 && (!dateText(props.min) || dateText(end)>=dateText(props.min)) && (!dateText(props.max) || dateText(target)<=dateText(props.max))
}
function move(amount) { if (canMove(amount)) display.value = dayAt(display.value.getFullYear(),display.value.getMonth()+(view.value==='years'?Math.sign(amount)*12:amount)) }
function choose(text) {
  if (!available(text)) return
  focusDate.value=text; display.value=month(parseDay(text))
  if (props.multiple) { const values = new Set(selected.value); values.has(text) ? values.delete(text) : values.add(text); emit('update:modelValue',[...values].sort()) }
  else emit('update:modelValue',text)
}
async function keyboard(event, text) {
  const offsets = {ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7,Home:-(parseDay(text).getDay()+6)%7,End:6-(parseDay(text).getDay()+6)%7}
  if (!Object.hasOwn(offsets,event.key) && !['PageUp','PageDown'].includes(event.key)) return
  event.preventDefault(); event.stopPropagation()
  const next = parseDay(text)
  if (event.key === 'PageUp' || event.key === 'PageDown') { const day=next.getDate(); next.setDate(1); next.setMonth(next.getMonth()+(event.key==='PageUp'?-1:1)); next.setDate(Math.min(day,dayAt(next.getFullYear(),next.getMonth()+1,0).getDate())) }
  else next.setDate(next.getDate()+offsets[event.key])
  const value=dateText(next); if (!available(value)) return
  focusDate.value=value; display.value=month(next); await nextTick(); root.value?.querySelector(`[data-date="${value}"]`)?.focus()
}
const years = computed(() => { const start=Math.floor(display.value.getFullYear()/12)*12; return Array.from({length:12},(_,i)=>start+i).filter(y=>y>=1&&y<=9999) })
const caption = computed(() => view.value === 'years' ? `${years.value[0]} – ${years.value.at(-1)}` : label.value)
function periodAvailable(year, monthIndex=null) {
  const start=dayAt(year,monthIndex??0),end=dayAt(year,(monthIndex??11)+1,0)
  return !props.disabled && (!dateText(props.min) || dateText(end)>=dateText(props.min)) && (!dateText(props.max) || dateText(start)<=dateText(props.max))
}
function pickYear(year) { display.value=dayAt(year,display.value.getMonth()); view.value='months' }
function pickMonth(value) { display.value=dayAt(display.value.getFullYear(),value); view.value='days' }
const monthLabel = value => new Intl.DateTimeFormat(language.value,{month:'short'}).format(new Date(2026,value,1))
</script>
<template>
  <div ref="root" class="date-calendar" :aria-label="$label('选择日期')" @keydown.enter.stop @keydown.space.stop>
    <header class="picker-header">
      <v-btn icon="mdi-chevron-double-left" size="small" variant="text" :aria-label="$label('上一年')" :disabled="!canMove(-12)" @click="move(-12)"/>
      <v-btn icon="mdi-chevron-left" size="small" variant="text" :aria-label="$label('上个月')" :disabled="!canMove(-1)" @click="move(-1)"/>
      <button type="button" class="picker-caption" :disabled="disabled" :aria-label="$label('选择年月')" @click="view = view === 'days' ? 'years' : 'days'">{{ caption }}</button>
      <v-btn icon="mdi-chevron-right" size="small" variant="text" :aria-label="$label('下个月')" :disabled="!canMove(1)" @click="move(1)"/>
      <v-btn icon="mdi-chevron-double-right" size="small" variant="text" :aria-label="$label('下一年')" :disabled="!canMove(12)" @click="move(12)"/>
    </header>
    <template v-if="view === 'days'">
      <div class="picker-weekdays"><span v-for="day in weekdays" :key="day">{{ day }}</span></div>
      <div class="picker-days" role="group" :aria-label="label">
        <button v-for="day in days" :key="day.text" type="button" class="picker-day" :data-date="day.text" :aria-label="day.text" :aria-pressed="day.selected" :aria-current="day.today ? 'date' : undefined" :tabindex="day.text === focusDate ? 0 : -1" :class="{'is-outside':day.outside,'is-selected':day.selected,'is-today':day.today,'is-highlighted':day.highlighted}" :disabled="day.disabled" @click="choose(day.text)" @keydown="keyboard($event,day.text)">{{ day.day }}</button>
      </div>
    </template>
    <div v-else-if="view === 'years'" class="picker-choices"><button v-for="year in years" :key="year" type="button" :disabled="!periodAvailable(year)" @click="pickYear(year)">{{ year }}</button></div>
    <div v-else class="picker-choices"><button v-for="value in 12" :key="value" type="button" :disabled="!periodAvailable(display.getFullYear(),value-1)" @click="pickMonth(value-1)">{{ monthLabel(value-1) }}</button></div>
    <footer><v-btn variant="text" color="primary" :disabled="!available(today())" @click="choose(today())">{{ $label('今天') }}</v-btn></footer>
  </div>
</template>
<style scoped>
.date-calendar{width:320px;max-width:calc(100vw - 32px);background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:9px;overflow:hidden}
.picker-header{display:grid;grid-template-columns:30px 30px minmax(0,1fr) 30px 30px;align-items:center;gap:2px;padding:10px 12px;border-bottom:1px solid var(--line)}
.picker-header .v-btn{width:30px;height:30px;color:var(--muted)}.picker-caption{font:inherit;font-weight:600;font-size:14px;color:var(--text);padding:5px 0}
.picker-caption,.picker-choices button,.picker-day{cursor:pointer;border:0;background:transparent}.picker-weekdays,.picker-days{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:4px}
.picker-weekdays{padding:16px 12px 4px;text-align:center;font-size:13px}.picker-days{padding:4px 12px 16px}
.picker-day{justify-self:center;width:32px;height:32px;border-radius:6px;font:inherit;font-size:13px;color:var(--text)}
.picker-day.is-outside{color:var(--muted);opacity:.5}.picker-day:hover:not(:disabled),.picker-choices button:hover:not(:disabled){background:rgba(var(--v-theme-primary),.08)}
.picker-day.is-highlighted{box-shadow:inset 0 0 0 1px rgb(var(--v-theme-error))}.picker-day.is-today:not(.is-selected){color:rgb(var(--v-theme-primary));font-weight:700}
.picker-day.is-selected{background:rgb(var(--v-theme-primary));color:rgb(var(--v-theme-on-primary));opacity:1}
.picker-day:focus-visible,.picker-caption:focus-visible,.picker-choices button:focus-visible{outline:2px solid rgb(var(--v-theme-primary));outline-offset:2px}
.picker-day:disabled,.picker-choices button:disabled{opacity:.3;cursor:default}.picker-choices{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;padding:24px 16px;min-height:294px}.picker-choices button{font:inherit;color:var(--text);border-radius:6px}
footer{display:flex;justify-content:center;border-top:1px solid var(--line);padding:4px}footer .v-btn{width:100%}
</style>
