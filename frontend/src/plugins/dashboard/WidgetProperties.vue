<script setup>
import MetricFilters from './MetricFilters.vue'
import {computed} from 'vue'
import {chartTypes, textTypes} from './catalog'
const props=defineProps({item:Object,sources:Array,tables:Array,panels:Array,disabled:Boolean,nested:Boolean,projectId:[String,Number]})
const source=computed(()=>props.tables.find(table=>table.id===props.item.table_id))
const fields=computed(()=>source.value?.fields.filter(field=>!['json','attachment'].includes(field.type))||[])
const numeric=computed(()=>fields.value.filter(field=>['number','integer','money'].includes(field.type)))
const relations=computed(()=>fields.value.filter(field=>field.reference?.table?.startsWith('custom:')))
const firstFields=computed(()=>{
  const relation=relations.value.find(field=>field.key===props.item.query?.related_group?.source)
  return props.tables.find(table=>`custom:${table.id}`===relation?.reference.table)?.fields.filter(field=>!['json','attachment'].includes(field.type))||[]
})
const viaOptions=computed(()=>firstFields.value.filter(f=>f.reference?.table?.startsWith('custom:')))
const relatedFields=computed(()=>{
 const via=props.item.query?.related_group?.via
 if(!via)return firstFields.value
 const relation=viaOptions.value.find(f=>f.key===via)
 return props.tables.find(t=>'custom:'+t.id===relation?.reference.table)?.fields.filter(f=>!['json','attachment'].includes(f.type))||[]
})
function setVia(key){
 const config=props.item.query.related_group
 if(key)config.via=key
 else delete config.via
 config.field=null
}
const extension=computed(()=>props.panels.find(panel=>panel.id===props.item.extension))
const groupLimit=computed(()=>props.item.query?.related_group?2:3)
const dateGroups=computed(()=>fields.value.filter(f=>['date','datetime'].includes(f.type)&&props.item.query.group_by.includes(f.key)))
const linkOptions=computed(()=>(props.item.bindings||[]).filter(b=>props.item.query.group_by.includes(b.field)&&b.name).map(b=>b.name))
function setGroups(keys){
 const item=props.item
 item.query.group_by=keys||[]
 for(const key of Object.keys(item.periods||{}))if(!item.query.group_by.includes(key))delete item.periods[key]
 if(!linkOptions.value.includes(item.link))delete item.link
}
function period(key,value){
 const item=props.item
 item.periods||={}
 if(value)item.periods[key]=value
 else delete item.periods[key]
}
const sourcesAvailable=computed(()=>(props.sources||[]).filter(w=>w.id!==props.item.id&&w.query&&w.chart!=='details'&&props.tables.some(t=>t.id===w.table_id)))
function reuse(id){
 const other=sourcesAvailable.value.find(w=>w.id===id)
 if(!other)return
 props.item.table_id=other.table_id
 changeSource()
 props.item.query=JSON.parse(JSON.stringify(other.query))
 if(other.periods)props.item.periods={...other.periods}
}
function changeChart(chart){
 if(props.item.display&&chart!=='table')delete props.item.display.yoy
 props.item.chart=chart
 if(['gauge','progress'].includes(chart))props.item.display||={}
 if(chart==='details'){delete props.item.link;props.item.columns_data||=fields.value.slice(0,5).map(f=>f.key)}
}
function changeSource(){
 for(const key of ['periods','bindings','link','columns_data','display'])delete props.item[key]
 changeChart(props.item.chart)
 props.item.query={metrics:[{name:'指标值',op:'count'}],group_by:[]}}
function changeRelation(source){if(source)props.item.query.related_group={source,field:null,name:'related_dimension'};else delete props.item.query.related_group}
function changeOp(metric,op){
 for(const key of ['left','right','operator','field'])delete metric[key]
 if(op==='calculate')Object.assign(metric,{left:null,right:null,operator:'/'})
}
function renameMetric(metric,name){
 const previous=metric.name
 metric.name=name
 if(previous==null)return
 if(props.item.display?.yoy===previous)props.item.display.yoy=name
 if(props.item.display?.sort===previous)props.item.display.sort=name
 for(const other of props.item.query.metrics){
  if(other.op!=='calculate')continue
  if(other.left===previous)other.left=name
  if(other.right===previous)other.right=name
 }
}
function referenced(metric){
 return props.item.query.metrics.some(other=>other.op==='calculate'&&[other.left,other.right].includes(metric.name))
}
function renameBinding(binding,value){
 const name=value.trim()
 if(binding.name&&props.item.link===binding.name)props.item.link=name
 binding.name=name
}
function addBinding(){
 const item=props.item
 item.bindings||=[]
 item.bindings.push({name:'',field:null,op:'eq'})
}
function mappingOps(binding){
 const kind=fields.value.find(f=>f.key===binding.field)?.type
 return [{title:'等于',value:'eq'},...(kind==='text'?[{title:'包含',value:'contains'}]:['integer','money','number','date','datetime'].includes(kind)?[{title:'大于等于',value:'gte'},{title:'小于等于',value:'lte'}]:[])]
}
function dropMetric(event){
 const key=event.dataTransfer.getData('application/cms-dimension')
 if(!fields.value.some(f=>f.key===key)||props.item.query.metrics.length>=20)return
 addMetric()
 Object.assign(props.item.query.metrics.at(-1),{field:key,op:numeric.value.some(f=>f.key===key)?'sum':'distinct'})
}
function dropDimension(event){
 const key=event.dataTransfer.getData('application/cms-dimension')
 if(fields.value.some(f=>f.key===key)&&!props.item.query.group_by.includes(key)&&props.item.query.group_by.length<groupLimit.value)setGroups([...props.item.query.group_by,key])
}
function addMetric(){let i=2;const used=props.item.query.metrics.map(metric=>metric.name);while(used.includes(`指标${i}`))i++;props.item.query.metrics.push({name:`指标${i}`,op:'count'})}
</script>
<template>
  <div class="widget-properties">
    <v-form :disabled="disabled" @submit.prevent>
    <fieldset :disabled="disabled">
      <template v-if="item.kind==='metric'">
        <v-select v-model="item.table_id" :items="tables" item-title="name" item-value="id" :label="$label('来源表单')" @update:model-value="changeSource"/>
        <v-select v-if="sourcesAvailable.length" :items="sourcesAvailable" item-title="title" item-value="id" :label="$label('复制已保存组件的数据配置')" @update:model-value="reuse"/>
        <h4>{{ $label('显示方式') }}</h4>
        <div class="chart-type-grid"><button v-for="type in chartTypes" :key="type.id" type="button" :class="{active:item.chart===type.id}" :aria-label="$label(type.name)" :aria-pressed="item.chart===type.id" v-tooltip:bottom="$label(type.name)" @click="changeChart(type.id)"><v-icon :icon="type.icon"/><span>{{ $label(type.name) }}</span></button></div>
        <p v-if="['pie','donut'].includes(item.chart)&&item.query.metrics.length>1" class="text-caption text-medium-emphasis mt-2">{{ $label('饼图和环形图仅展示第一个指标') }}</p>
        <v-select v-if="item.chart==='details'" v-model="item.columns_data" :items="fields" item-title="label" item-value="key" multiple chips :label="$label('明细显示字段')"/>
        <template v-else>
        <v-checkbox v-if="!['gauge','progress'].includes(item.chart)" :model-value="!!item.display" :label="$label('排序与外观')" hide-details @update:model-value="v=>v?item.display={}:delete item.display"/>
        <template v-if="item.display">
          <template v-if="['gauge','progress'].includes(item.chart)">
            <v-text-field v-model.number="item.display.target" type="number" :label="$label('目标值')"/>
            <v-text-field v-model.number="item.display.warning" type="number" placeholder="60" :label="$label('预警百分比')"/>
          </template>
          <template v-else>
            <v-select v-model="item.display.sort" clearable :items="item.query.metrics.filter(m=>!m.hidden).map(m=>m.name)" :label="$label('排序指标')" @update:model-value="v=>{if(!v){delete item.display.top;delete item.display.other}}"/>
            <template v-if="item.display.sort">
              <v-checkbox :model-value="item.display.desc!==false" @update:model-value="v=>item.display.desc=v" hide-details :label="$label('降序')"/>
              <v-text-field v-model.number="item.display.top" type="number" min="0" max="500" :label="$label('前 N 项（0 不限）')"/>
              <v-checkbox v-model="item.display.other" hide-details :label="$label('合并其他（单维求和或计数）')"/>
            </template>
            <v-checkbox v-model="item.display.skipNull" hide-details :label="$label('排除空维度')"/>
          </template>
          <v-select v-model="item.display.palette" clearable :items="[{title:$label('海蓝'),value:'blue'},{title:$label('暖色'),value:'warm'}]" :label="$label('配色')"/>
          <v-checkbox :model-value="item.display.legend!==false" @update:model-value="v=>item.display.legend=v" hide-details :label="$label('显示图例')"/>
          <v-checkbox :model-value="item.display.axis!==false" @update:model-value="v=>item.display.axis=v" hide-details :label="$label('显示横轴')"/>
        </template>
        <p v-if="item.chart==='calendar'">{{ $label('选择一个日期维度并按日分组') }}</p>
        <v-select v-if="item.display&&item.chart==='table'" v-model="item.display.yoy" clearable :items="item.query.metrics.filter(m=>!m.hidden).map(m=>m.name)" :label="$label('同比指标（查询范围内）')"/>
        <p v-if="item.chart==='pivot'">{{ $label('选择两个维度，分别作为行和列') }}</p>
        <p v-if="item.chart==='combo'">{{ $label('末项指标使用右轴折线，其余使用左轴柱形') }}</p>
        <h4>{{ $label('指标') }}</h4>
        <div v-for="(metric,index) in item.query.metrics" :key="index" class="metric-config">
          <v-text-field :model-value="metric.name" @update:model-value="renameMetric(metric,$event)" :label="$label('指标名称')" :hint="$label('支持中文、字母、数字及下划线，不能以数字开头')"/>
          <v-select v-model="metric.op" :items="[{title:$label('记录数'),value:'count'},{title:$label('去重计数'),value:'distinct'},{title:$label('计算指标'),value:'calculate',props:{disabled:index===0}},{title:$label('求和'),value:'sum'},{title:$label('平均'),value:'avg'},{title:$label('最小'),value:'min'},{title:$label('最大'),value:'max'}]" :label="$label('统计方式')" @update:model-value="changeOp(metric,$event)"/>
          <template v-if="metric.op==='calculate'">
            <v-select v-model="metric.left" :items="item.query.metrics.slice(0,index).map(m=>m.name)" :label="$label('左侧指标')"/>
            <v-select v-model="metric.operator" :items="['+','-','*','/']" :label="$label('运算符')"/>
            <v-select v-model="metric.right" :items="item.query.metrics.slice(0,index).map(m=>m.name)" :label="$label('右侧指标')"/>
          </template>
          <v-select v-else-if="metric.op!=='count'"  v-model="metric.field" :items="['sum','avg'].includes(metric.op)?numeric:fields" item-title="label" item-value="key" :label="$label('数值字段')"/>
          <v-checkbox v-if="item.query.metrics.length>1||metric.hidden" v-model="metric.hidden" hide-details :label="$label('仅用于计算')"/>
          <small v-if="referenced(metric)">{{ $label('已被计算指标引用') }}</small>
          <v-btn v-if="item.query.metrics.length>1" :disabled="disabled||referenced(metric)" size="small" variant="text" color="error" @click="item.query.metrics.splice(index,1)">{{ $label('删除指标') }}</v-btn>
        </div>
        <v-btn v-if="item.query.metrics.length<20" :disabled="disabled" size="small" variant="text" prepend-icon="mdi-plus" @click="addMetric">{{ $label('添加指标') }}</v-btn>
        <h4>{{ $label('分组与筛选') }}</h4>
        <details v-if="source"><summary>{{ $label('拖入分组维度') }}</summary>
          <v-chip v-for="f in fields" :key="f.key" draggable="true" class="ma-1" size="small" @dragstart="$event.dataTransfer.setData('application/cms-dimension',f.key)">{{f.label}}</v-chip>
          <div class="metric-config mt-2 pb-3" @dragover.prevent @drop.prevent="dropMetric">{{ $label('拖到此处新增指标') }}</div>
        </details>
        <div @dragover.prevent @drop.prevent="dropDimension">
        <v-select :model-value="item.query.group_by" @update:model-value="setGroups"  :items="fields" item-title="label" item-value="key" :item-props="field=>({disabled:item.query.group_by.length>=groupLimit&&!item.query.group_by.includes(field.key)})" multiple chips clearable :label="$label(item.query.related_group?'本表分组（最多两个）':'分组维度（最多三个）')"/>
        </div>
        <v-select v-for="f in dateGroups" :key="f.key" :model-value="item.periods?.[f.key]" clearable :label="f.label+' · '+$label('时间粒度')" :items="$uiOptions(['year','quarter','month','week','day'].map((value,i)=>({value,title:['年','季度','月','周','日'][i]})))" @update:model-value="period(f.key,$event)"/>
        <v-select :model-value="item.query.related_group?.source"  :items="relations" item-title="label" item-value="key" clearable :label="$label('关联维度来源（可选）')" @update:model-value="changeRelation"/>
        <v-select v-if="item.query.related_group&&viaOptions.length" :model-value="item.query.related_group.via" :items="viaOptions" item-title="label" item-value="key" :label="$label('继续关联下一张表（可选）')" clearable @update:model-value="setVia"/>
        <v-select v-if="item.query.related_group" v-model="item.query.related_group.field"  :items="relatedFields" item-title="label" item-value="key" :label="$label('关联表分组字段')"/>
        </template>
        <MetricFilters v-if="source" :query="item.query" :fields="fields" :table="source" :disabled="disabled"/>
        <h4>{{ $label('全局筛选与联动') }}</h4>
        <small>{{ $label('同名筛选会同时作用于多个组件') }}</small>
        <div v-for="(binding,i) in item.bindings" :key="i" class="metric-config">
          <v-text-field :model-value="binding.name" @update:model-value="renameBinding(binding,$event)" maxlength="40" :label="$label('筛选名称')"/>
          <v-select v-model="binding.field" :items="fields.filter(f=>!['member','dictionary'].includes(f.type))" item-title="label" item-value="key" :label="$label('映射字段')" @update:model-value="binding.op='eq';delete item.link"/>
          <v-select v-model="binding.op" :items="$uiOptions(mappingOps(binding))" :label="$label('筛选方式')"/>
          <v-btn variant="text" size="small" @click="item.bindings.splice(i,1);delete item.link">{{ $label('移除映射') }}</v-btn>
        </div>
        <v-btn v-if="(item.bindings?.length||0)<10" size="small" variant="text" @click="addBinding">{{ $label('添加全局筛选') }}</v-btn>
        <v-select v-if="linkOptions.length&&item.chart!=='details'" v-model="item.link" clearable :items="linkOptions" :label="$label('点击分组联动')"/>
        <v-checkbox v-if="item.chart!=='details'" :model-value="!!item.format"  :label="$label('自定义指标格式')" hide-details @update:model-value="value=>value?item.format={digits:2,grouping:true,percent:false,unit:''}:delete item.format"/>
        <template v-if="item.format&&item.chart!=='details'">
          <v-select v-model="item.format.digits" :items="[0,1,2,3,4,5,6]" :label="$label('小数位数')"/>
          <v-checkbox v-model="item.format.grouping" :label="$label('千分位')" hide-details/>
          <v-checkbox v-model="item.format.percent" :label="$label('百分比（乘以 100）')" hide-details/>
          <v-text-field v-model="item.format.unit" maxlength="16" :label="$label('单位后缀')"/>
        </template>
      </template>
      <template v-else-if="item.kind==='text'">
        <v-select v-if="item.style==='button'" v-model="item.content" :items="[{title:$label('流程中心'),value:'/workflows'},{title:$label('消息中心'),value:'/notifications'},...tables.map(t=>({title:t.name,value:String(t.id)}))]" :label="$label('内部跳转')"/>
        <v-text-field v-else-if="item.style==='image'" v-model="item.content" :label="$label('文件中心图片编号')"/>
        <v-textarea v-else v-model="item.content"  :label="$label('文本内容')" rows="6" maxlength="10000"/>
        <v-select v-model="item.style" :items="textTypes.map(type=>({title:$label(type.name),value:type.id}))" :label="$label('文字样式')"/>
      </template>
      <component v-else-if="extension?.editorComponent" :is="extension.editorComponent" v-model="item.options" :project-id="projectId"/>
      <template v-if="!nested">
       <h4>{{ $label('布局') }}</h4>
       <v-select v-model="item.width" :items="[{title:$label('整行'),value:12},{title:$label('四分之三'),value:9},{title:$label('三分之二'),value:8},{title:$label('二分之一'),value:6},{title:$label('三分之一'),value:4},{title:$label('四分之一'),value:3}]" :label="$label('组件宽度')"/>
      </template>
    </fieldset>
    </v-form>
  </div>
</template>
<style scoped>
fieldset{border:0;min-width:0;padding:0}h4{font-size:13px;margin:12px 0;color:var(--muted)}.chart-type-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px}.chart-type-grid button{border:1px solid var(--line);border-radius:6px;min-height:64px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:5px}.chart-type-grid button span{font-size:11px}.chart-type-grid button.active{color:rgb(var(--v-theme-primary));border-color:currentColor;background:rgba(var(--v-theme-primary),.06)}.metric-config{border:1px solid var(--line);border-radius:6px;padding:12px 10px 0;margin-bottom:8px}
</style>
