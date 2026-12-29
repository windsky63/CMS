export function metricFormatter(format) {
  if(!format)return value=>value??'—'
  const number = new Intl.NumberFormat('zh-CN', {
    style:format.percent?'percent':'decimal',useGrouping:format.grouping,
    minimumFractionDigits:format.digits,maximumFractionDigits:format.digits,
  })
  return value=>value==null?'—':Number.isFinite(Number(value))?number.format(value)+format.unit:value
}

export function chartOptions(kind, rows = [], dimensions = [], metrics = [], format, display={}) {
  const formatter=metricFormatter(format)
  const color=({blue:['#2563eb','#06b6d4','#64748b','#6366f1'],warm:['#dc6736','#e6a700','#dd5075','#973976']})[display.palette]||['#699df4','#58c6b0','#f5bf68','#a293e2','#ec8f9d']
  const combo=kind==='combo'
  const axis=format?{axisLabel:{formatter}}:{}
  const labels = rows.map(row=>dimensions.length ? dimensions.map(key=>row[key]??'空值').join(' / ') : '全部')
  const tooltip={trigger:'item',renderMode:'richText',confine:true}
  const value=row=>row?.[metrics[0]?.name]
  if(['progress','gauge'].includes(kind)){
    const actual=value(rows[0]),target=display.target
    if(actual==null||!target)return {title:{text:'—',left:'center',top:'center'}}
    const tint=actual/target<(display.warning??60)/100?'#d97706':color[0]
    return {series:[{type:'gauge',max:target,startAngle:kind==='progress'?180:225,endAngle:kind==='progress'?0:-45,
      pointer:{show:kind==='gauge'},progress:{show:true,itemStyle:{color:tint}},
      detail:{fontSize:16,color:tint,formatter:()=>formatter(actual)+' / '+formatter(target)},
      data:[{value:Number(actual)}]}]}
  }
  if(kind==='scatter')return {color,tooltip,xAxis:{name:metrics[0]?.name,nameLocation:'middle',nameGap:25},
    yAxis:{name:metrics[1]?.name},series:[{type:'scatter',data:rows.map((r,i)=>({name:labels[i],value:metrics.map(m=>r[m.name]??'-')}))}]}
  if(kind==='funnel')return {color,tooltip,series:[{type:'funnel',sort:'none',data:rows.map((r,i)=>({name:labels[i],value:value(r)??'-'}))}]}
  const ratio=kind==='ratio'
  const totals=ratio?rows.map(r=>metrics.reduce((acc,m)=>acc+Number(r[m.name]??0),0)):[]
  const pie = ['pie','donut'].includes(kind), horizontal = kind === 'horizontal_bar'
  return {
    color,
    tooltip:{renderMode:'richText',trigger:pie?'item':'axis',confine:true,...(ratio?{valueFormatter:v=>Number(v).toFixed(2)+'%'}:format?{valueFormatter:formatter}:{})},
    legend:{show:display.legend!==false,type:'scroll',bottom:0},
    ...(pie ? {} : {
      grid:{left:horizontal?100:55,right:25,top:25,bottom:65,containLabel:true},
      xAxis:{show:display.axis!==false,type:horizontal?'value':'category',...(horizontal?axis:{data:labels})},
      yAxis:ratio?{type:'value',max:100,axisLabel:{formatter:'{value}%'}}:combo?[{type:'value'},{type:'value',...axis}]:{type:horizontal?'category':'value',...(horizontal?{data:labels}:axis)},
    }),
    series:pie ? [{type:'pie',radius:kind==='donut'?['40%','70%']:'70%',data:rows.map((row,index)=>({name:labels[index],value:Number(row[metrics[0]?.name]||0)}))}]
      : metrics.map((metric,index)=>({name:metric.name,...(kind==='stack'||ratio?{stack:'total'}:{}),
          ...(combo?{yAxisIndex:index===metrics.length-1?1:0,tooltip:{valueFormatter:index===metrics.length-1?formatter:String}}:{}),
          type:(combo&&index===metrics.length-1)||['line','area'].includes(kind)?'line':'bar',smooth:true,barMaxWidth:40,...(kind==='area'?{areaStyle:{opacity:0.16}}:{}),data:rows.map((row,i)=>row[metric.name]==null||ratio&&!totals[i]?null:Number(row[metric.name])*(ratio?100/totals[i]:1))})),
  }
}
