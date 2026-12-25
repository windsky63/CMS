import test from 'node:test'
import assert from 'node:assert/strict'
import {placeWidget, widgetStyle, mergePageWidgets} from '../src/plugins/dashboard/layout.js'
import {chartOptions} from '../src/plugins/dashboard/chartOptions.js'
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
