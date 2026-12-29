<script setup>
import {computed} from 'vue'
const props=defineProps({field:Object,fields:Array,saved:Boolean,disabled:Boolean})
const rule=computed(()=>props.field.serial)
const periods=['none','year','month','day']
const sources=computed(()=>props.fields.filter(f=>!f.serial&&['text','enum','integer','number','money'].includes(f.type)))
function changeDate(date){
  if(!props.saved&&periods.indexOf(date)<periods.indexOf(rule.value.reset))rule.value.reset=date
}
const example=computed(()=>{
  const r=rule.value
  const date=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date()).replaceAll('-','')
  const label=sources.value.find(f=>f.key===r.source)?.label
  return [r.prefix?.trim(),date.slice(0,[0,4,6,8][periods.indexOf(r.date)]),label&&`{${label}}`,String(r.start).padStart(Math.min(8,r.digits),'0')].filter(Boolean).join(r.separator?.trim()||'')
})
</script>
<template>
  <div class="serial-rule">
    <strong>{{ $label('流水号示例') }} · {{ example }}</strong>
    <small>{{ $label('仅新建时生成，历史记录不变。起始值在新周期生效。') }}</small>
    <v-text-field v-model="rule.prefix" :disabled="disabled" maxlength="64" :label="$label('固定前缀')"/>
    <v-select v-model="rule.date" :disabled="disabled" :items="periods.map((value,i)=>({value,props:{disabled:saved&&i<periods.indexOf(rule.reset)},title:[$label('无'),'YYYY','YYYYMM','YYYYMMDD'][i]}))" :label="$label('编号日期')" @update:model-value="changeDate"/>
    <v-select :model-value="rule.source||null" :items="sources" item-title="label" item-value="key" :disabled="disabled" clearable :label="$label('拼接字段')" @update:model-value="rule.source=$event||''"/>
    <v-text-field v-model="rule.separator" :disabled="disabled" maxlength="8" :label="$label('分隔符')"/>
    <v-select v-model="rule.reset" :disabled="disabled||saved" :items="periods.slice(0,periods.indexOf(rule.date)+1).map((value,i)=>({value,title:[$label('不重置'),$label('每年'),$label('每月'),$label('每天')][i]}))" :label="$label('重置周期')"/>
    <v-select v-model="rule.digits" :disabled="disabled" :items="[1,2,3,4,5,6,7,8]" :label="$label('序号位数')"/>
    <v-text-field v-model.number="rule.start" type="number" min="1" max="99999999" :disabled="disabled" :label="$label('起始值')"/>
    <v-text-field v-model.number="rule.step" type="number" min="1" max="99999999" :disabled="disabled" :label="$label('步长')"/>
  </div>
</template>
<style scoped>
.serial-rule{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px 10px;margin-block:12px}
.serial-rule>*{min-width:0}.serial-rule strong,.serial-rule small{grid-column:1/-1;overflow-wrap:anywhere}
.serial-rule small{margin-bottom:12px;color:var(--muted)}
</style>
