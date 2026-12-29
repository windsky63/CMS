import test from 'node:test'
import assert from 'node:assert/strict'
import {placeWidget, widgetStyle, mergePageWidgets} from '../src/plugins/dashboard/layout.js'
import {chartOptions,metricFormatter} from '../src/plugins/dashboard/chartOptions.js'
import {widgetId} from '../src/plugins/dashboard/catalog.js'

test('HTTP 局域网缺少 randomUUID 时仍可创建合法组件ID', () => {
  const id=widgetId('pboard__',{getRandomValues(values){values[0]=123;values[1]=456;return values}})
  assert.match(id,/^pboard__w_[a-z0-9]+$/)
  assert.ok(id.length<=64)
  assert.match(widgetId('pboard__',null),/^pboard__w_[a-z0-9]+$/)
})

test('左右插入等分同排，上下插入另起一排且不修改输入', () => {
  const widgets = [{id:'a',width:8}, {id:'b',width:4}, {id:'c',width:12}]
  const original = structuredClone(widgets)
  const placed = placeWidget(widgets, {id:'new',width:6}, 'b', 'before')
  assert.deepEqual(placed.map(x=>[x.id,x.width,x.start_row]), [['a',4,true],['new',4,false],['b',4,false],['c',12,true]])
  const moved = placeWidget(placed, placed[1], 'c', 'below')
  assert.deepEqual(moved.map(x=>[x.id,x.width]), [['a',6],['b',6],['c',12],['new',12]])
  assert.deepEqual(widgets, original)
})

test('拒绝第五个同排组件、自身放置和无效目标', () => {
  const row = ['a','b','c','d'].map(id=>({id,width:3}))
  assert.equal(placeWidget(row,{id:'e',width:6},'a','after'),null)
  assert.equal(placeWidget(row,row[0],'a','above'),null)
  assert.equal(placeWidget(row,{id:'e'},'missing','below'),null)
})

test('旧宽度8/9保持自然流，新换行明确起始列', () => {
  assert.deepEqual(widgetStyle({width:9,height:120}), {gridColumn:'span 9',minHeight:'120px'})
  assert.deepEqual(widgetStyle({width:8,height:200,start_row:true}), {gridColumn:'1 / span 8',minHeight:'200px'})
})

test('拖拽设定的高度使用固定尺寸，旧配置继续采用最小高度',()=>{
  assert.deepEqual(widgetStyle({width:12,height:240,fixed_height:true}),{gridColumn:'span 12',height:'240px',minHeight:'80px'})
  assert.deepEqual(widgetStyle({width:12,height:240}),{gridColumn:'span 12',minHeight:'240px'})
})

test('页面保存保留其他页面及本页原有插入位置', () => {
  const all = [{id:'other__a'},{id:'page__old'},{id:'other__b'},{id:'page__old2'}]
  assert.deepEqual(mergePageWidgets(all,[{id:'page__new'}],'page__'), [{id:'other__a'},{id:'page__new'},{id:'other__b'}])
})

test('面积、横向条形、多指标和环形有独立显示配置', () => {
  const rows=[{group:'工程',value:3,total:7}], metrics=[{name:'value'},{name:'total'}]
  const area=chartOptions('area',rows,['group'],metrics)
  assert.equal(area.series.length,2)
  assert.equal(area.series[0].type,'line')
  assert.ok(area.series[0].areaStyle)
  const horizontal=chartOptions('horizontal_bar',rows,['group'],metrics)
  assert.equal(horizontal.xAxis.type,'value')
  assert.deepEqual(horizontal.yAxis.data,['工程'])
  assert.deepEqual(chartOptions('donut',rows,['group'],metrics).series[0].radius,['40%','70%'])
  assert.equal(chartOptions('pie',rows,['group'],metrics).series[0].radius,'70%')
})

test('metric formatting keeps chart data numeric and labels consistent',()=>{
  const format={digits:2,grouping:true,percent:true,unit:''}
  const options=chartOptions('bar',[{amount:0.1234}],[],[{name:'amount'}],format)
  assert.equal(options.series[0].data[0],0.1234)
  assert.equal(options.yAxis.axisLabel.formatter(0.1234),'12.34%')
  assert.equal(options.tooltip.valueFormatter(null),'—')
  assert.equal(metricFormatter({...format,percent:false,unit:'元'})('1234.5'),'1,234.50元')
})

test('双轴图按末项指标绘制右轴曲线并保留原始数值',()=>{
 const options=chartOptions('combo',[{sum:10,rate:.25}],[],[{name:'sum'},{name:'rate'}],{digits:1,percent:true,unit:'',grouping:false})
 assert.equal(options.yAxis[1].axisLabel.formatter(.25),'25.0%')
 assert.deepEqual(options.series.map(s=>[s.type,s.yAxisIndex,s.data[0]]),[['bar',0,10],['line',1,.25]])
})

test('堆叠保留空值，百分比按每组分母计算，零和不绘制',()=>{
 const rows=[{a:1,b:3},{a:0,b:0},{a:null,b:2}],metrics=[{name:'a'},{name:'b'}]
 const ratio=chartOptions('ratio',rows,[],metrics)
 assert.deepEqual(ratio.series[0].data,[25,null,null])
 assert.deepEqual(ratio.series[1].data,[75,null,100])
 assert.equal(chartOptions('stack',rows,[],metrics).series[1].stack,'total')
 assert.equal(chartOptions('gauge',rows,[],metrics).title.text,'—')
 assert.equal(chartOptions('progress',rows,[],metrics,null,{target:5}).series[0].max,5)
})
