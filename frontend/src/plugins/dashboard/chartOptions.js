export function chartOptions(kind, rows = [], dimensions = [], metrics = []) {
  const labels = rows.map(row=>dimensions.length ? dimensions.map(key=>row[key]??'空值').join(' / ') : '全部')
  const pie = ['pie','donut'].includes(kind), horizontal = kind === 'horizontal_bar'
  return {
    color:['#699df4','#58c6b0','#f5bf68','#a293e2','#ec8f9d'],
    tooltip:{trigger:pie?'item':'axis',confine:true},
    legend:{type:'scroll',bottom:0},
    ...(pie ? {} : {
      grid:{left:horizontal?100:55,right:25,top:25,bottom:65,containLabel:true},
      xAxis:{type:horizontal?'value':'category',...(horizontal?{}:{data:labels})},
      yAxis:{type:horizontal?'category':'value',...(horizontal?{data:labels}:{})},
    }),
    series:pie ? [{type:'pie',radius:kind==='donut'?['40%','70%']:'70%',data:rows.map((row,index)=>({name:labels[index],value:Number(row[metrics[0]?.name]||0)}))}]
      : metrics.map(metric=>({name:metric.name,type:['line','area'].includes(kind)?'line':'bar',smooth:true,barMaxWidth:40,...(kind==='area'?{areaStyle:{opacity:0.16}}:{}),data:rows.map(row=>row[metric.name] == null ? null : Number(row[metric.name]))})),
  }
}
