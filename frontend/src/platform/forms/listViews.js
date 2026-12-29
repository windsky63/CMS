const dates=['date','datetime']
const groups=['enum','dictionary','boolean','member']
export const listViews=[
  {id:'cards',label:'卡片',icon:'mdi-card-text-outline',fields:[]},
  {id:'kanban',label:'分组看板',icon:'mdi-view-column-outline',types:groups,fields:[['group','分组字段']]},
  {id:'calendar',label:'日历',icon:'mdi-calendar-month-outline',types:dates,fields:[['start','日历日期']]},
  {id:'gantt',label:'甘特图',icon:'mdi-chart-gantt',types:dates,fields:[['start','开始日期'],['end','结束日期']]},
  {id:'timeline',label:'时间轴',icon:'mdi-timeline-outline',types:dates,fields:[['start','时间轴日期']]},
]
export function choices(view,fields){
  return fields.filter(field=>view.types?.includes(field.type))
}
export function configured(view,options,fields){
  if(!options)return false
  const keys=view.fields.map(([key])=>options[key])
  return new Set(keys).size===keys.length && keys.every(key=>choices(view,fields).some(field=>field.key===key))
}
