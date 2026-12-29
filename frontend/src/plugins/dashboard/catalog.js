export const chartTypes = [
  {id:'calendar',name:'日历',icon:'mdi-calendar',category:'表格'},
  {id:'stack',name:'堆叠柱图',icon:'mdi-chart-bar-stacked',category:'趋势对比'},
  {id:'ratio',name:'百分比堆叠',icon:'mdi-percent',category:'趋势对比'},
  {id:'scatter',name:'散点图',icon:'mdi-chart-scatter-plot',category:'分布'},
  {id:'funnel',name:'漏斗图',icon:'mdi-filter',category:'分布'},
  {id:'gauge',name:'仪表图',icon:'mdi-gauge',category:'指标'},
  {id:'progress',name:'目标进度',icon:'mdi-progress-check',category:'指标'},
  {id:'details',name:'明细表',icon:'mdi-table-large',category:'表格'},
  {id:'pivot',name:'透视表',icon:'mdi-table-pivot',category:'表格'},
  {id:'combo',name:'双轴图',icon:'mdi-chart-areaspline-variant',category:'趋势对比'},
  {id:'table',name:'统计表格',icon:'mdi-table',category:'表格'},
  {id:'bar',name:'柱状图',icon:'mdi-chart-bar',category:'趋势对比'},
  {id:'horizontal_bar',name:'条形图',icon:'mdi-chart-bar-stacked',category:'趋势对比'},
  {id:'line',name:'折线图',icon:'mdi-chart-line',category:'趋势对比'},
  {id:'area',name:'面积图',icon:'mdi-chart-areaspline',category:'趋势对比'},
  {id:'metric',name:'指标卡',icon:'mdi-numeric',category:'指标'},
  {id:'pie',name:'饼图',icon:'mdi-chart-pie',category:'分布'},
  {id:'donut',name:'环形图',icon:'mdi-chart-donut',category:'分布'},
]
export const textTypes = [
  {id:'button',name:'内部跳转',icon:'mdi-link'},
  {id:'image',name:'图片',icon:'mdi-image'},
  {id:'title',name:'标题',icon:'mdi-format-title'},
  {id:'subtitle',name:'副标题',icon:'mdi-format-header-2'},
  {id:'body',name:'文本',icon:'mdi-text'},
  {id:'note',name:'说明',icon:'mdi-text-box-outline'},
]

export function widgetId(prefix, randomSource=globalThis.crypto) {
  const values=randomSource?.getRandomValues?.(new Uint32Array(2))
  const suffix=values?Array.from(values,value=>value.toString(36).padStart(7,'0')).join(''):Date.now().toString(36)+Math.random().toString(36).slice(2,10)
  return `${prefix}w_${suffix}`
}

export function componentGroups(panels) {
  const groups = ['表格','趋势对比','指标','分布'].map(name=>({name,items:chartTypes.filter(item=>item.category===name)}))
  groups.unshift({name:'布局',items:[{id:'layout',name:'分栏容器',icon:'mdi-view-column-outline'},{id:'tabs',name:'标签容器',icon:'mdi-tab'}]})
  groups.push({name:'基础展示',items:textTypes.map(item=>({...item,id:`text:${item.id}`}))})
  for (const panel of panels) {
    const name = `业务组件 · ${panel.plugin}`
    let group = groups.find(item=>item.name===name)
    if (!group) { group={name,plugin:panel.plugin,items:[]}; groups.push(group) }
    group.items.push({id:panel.id,name:panel.title,icon:'mdi-view-dashboard-outline'})
  }
  return groups
}

export function createWidget(kind, prefix, panels) {
  if(kind==='tabs')return {...createWidget('layout',prefix,panels),title:'标签容器',tabs:true}
  if(kind==='layout')return {id:widgetId(prefix),title:'分栏容器',kind:'layout',columns:2,children:[null,null],width:12,height:160}
  const panel = panels.find(item=>item.id===kind)
  const text = kind.startsWith('text:') ? textTypes.find(item=>item.id===kind.slice(5)) : null
  const chart = chartTypes.find(item=>item.id===kind)
  if (!panel && !text && !chart) return null
  const common = {id:widgetId(prefix),title:panel?.title||text?.name||chart.name,width:6,height:360}
  if (panel) return {...common,kind:'extension',extension:panel.id,options:JSON.parse(JSON.stringify(panel.defaultOptions||{})),width:12,height:520}
  if (text) return {...common,kind:'text',content:text.id==='button'?'/workflows':text.id==='image'?'':text.name,style:text.id,width:12,height:text.id==='image'?320:100}
  return {...common,kind:'metric',chart:kind,...(['progress','gauge'].includes(kind)?{display:{}}:{}),table_id:null,query:{metrics:[{name:'指标值',op:'count'}],group_by:[]},height:kind==='metric'?160:360}
}
